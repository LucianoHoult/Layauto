"""Local immutable-create publication. The manifest link is the completion marker."""
from __future__ import annotations

import os
from collections.abc import Iterator
from contextlib import ExitStack, contextmanager, suppress
from hashlib import sha256
from pathlib import Path
from uuid import uuid4

from layauto_v2.domain.artifacts import ArtifactManifest, ArtifactObject, ArtifactType, ExportError
from layauto_v2.domain.publication import ContentRef, Stage5RunRecord


@contextmanager
def output_directory(site_parent: Path, relative: Path) -> Iterator[int]:
    """Open or create a trusted relative output path below the captured site."""
    # Walk below the captured site with anchored descriptors. An existing
    # symlink in the policy namespace cannot redirect a later file operation.
    flags = os.O_DIRECTORY | os.O_NOFOLLOW | os.O_RDONLY
    with ExitStack() as handles:
        fd = os.open(site_parent, flags)
        handles.callback(os.close, fd)
        for component in relative.parts:
            with suppress(FileExistsError):
                os.mkdir(component, mode=0o755, dir_fd=fd)
            fd = os.open(component, flags, dir_fd=fd)
            handles.callback(os.close, fd)
        yield fd


def publish_bytes(fd: int, name: str, payload: bytes) -> tuple[int, str]:
    """Publish fully written bytes via an exclusive link and return size and SHA-256."""
    temporary = '.stage-' + uuid4().hex
    handle = os.open(temporary, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600, dir_fd=fd)
    try:
        with os.fdopen(handle, 'wb') as writer:
            if writer.write(payload) != len(payload):
                raise OSError('short write')
            os.fchmod(writer.fileno(), 0o444)
        with os.fdopen(os.open(temporary, os.O_RDONLY | os.O_NOFOLLOW, dir_fd=fd), 'rb') as reader:
            actual = reader.read()
        if actual != payload:
            raise OSError('written bytes differ from the serialized artifact')
        result = len(actual), sha256(actual).hexdigest()
        os.link(temporary, name, src_dir_fd=fd, dst_dir_fd=fd, follow_symlinks=False)
        return result
    finally:
        # The final link may already be visible. Cleanup of an orphan staging
        # name cannot revoke a published manifest or turn it into a failed one.
        with suppress(OSError):
            os.unlink(temporary, dir_fd=fd)


def publish_set(site_parent: Path, directory: Path, export_attempt_id: str,
                record: Stage5RunRecord, record_ref: ContentRef,
                artifacts: tuple[tuple[ArtifactType, str, bytes], ...]) -> ArtifactManifest:
    objects = []
    location = directory.as_posix()
    try:
        with output_directory(site_parent, directory) as fd:
            for name in ('manifest.json', *(name for _, name, _ in artifacts)):
                location = (directory / name).as_posix()
                try:
                    os.stat(name, dir_fd=fd, follow_symlinks=False)
                except FileNotFoundError:
                    continue
                raise ExportError('FinalObjectExists', location, 'immutable final path is occupied')
            for kind, name, data in artifacts:
                location = (directory / name).as_posix()
                size, checksum = publish_bytes(fd, name, data)
                objects.append(ArtifactObject(kind, location, size, checksum))
            location = (directory / 'manifest.json').as_posix()
            manifest = ArtifactManifest(record.run_id, record.final_snapshot_ref, record.ordered_commit_ids,
                                        tuple(objects), location, record_ref, export_attempt_id)
            publish_bytes(fd, 'manifest.json', manifest.to_bytes())
            return manifest
    except FileExistsError as exc:
        raise ExportError('FinalObjectExists', location, str(exc)) from exc
    except OSError as exc:
        raise ExportError('ArtifactWriteFailure', location, str(exc)) from exc
