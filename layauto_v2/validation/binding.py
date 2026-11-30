"""Bind a W028 disk commit marker to the checking run's immutable Stage 5 closure."""
from __future__ import annotations

import os
import stat
from contextlib import ExitStack
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path

from layauto_v2.closed_run import ClosedRunInputs, open_closed_run
from layauto_v2.domain.artifacts import OBJECT_NAME, PATH_TOKEN, ArtifactManifest, ExportError
from layauto_v2.domain.geometry import mapping, sequence, text
from layauto_v2.domain.publication import ContentRef
from layauto_v2.repository import PublicationRepository


class ValidationPrerequisiteError(Exception):
    """No eligible closed run or complete, matching published manifest was available."""

    def __init__(self, code: str, location: str, reason: str, *, closure_ref: ContentRef | None = None,
                 run_record_ref: ContentRef | None = None, final_snapshot_ref: ContentRef | None = None,
                 stage_failure_ref: ContentRef | None = None) -> None:
        self.code = code
        self.location = location
        self.reason = reason
        self.closure_ref = closure_ref
        self.run_record_ref = run_record_ref
        self.final_snapshot_ref = final_snapshot_ref
        self.stage_failure_ref = stage_failure_ref
        super().__init__(f'{code} at {location}: {reason}')


@dataclass(frozen=True, slots=True)
class ValidationInputs(ClosedRunInputs):
    manifest: ArtifactManifest
    manifest_sha256: str


def read_published(site_parent: Path, uri: str) -> bytes:
    """Follow a W028 relative URI using read-only handles anchored below the captured site."""
    parts = uri.split('/')
    if not all(PATH_TOKEN.fullmatch(p) for p in parts[:-1]) or not OBJECT_NAME.fullmatch(parts[-1]):
        raise ValueError(f'invalid published URI: {uri!r}')
    flags = os.O_DIRECTORY | os.O_NOFOLLOW | os.O_RDONLY
    with ExitStack() as stack:
        directory = os.open(site_parent, flags)
        stack.callback(os.close, directory)
        for part in parts[:-1]:
            directory = os.open(part, flags, dir_fd=directory)
            stack.callback(os.close, directory)
        fd = os.open(parts[-1], os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory)
        stack.callback(os.close, fd)
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise OSError(f'expected a regular file at {uri}')
        with os.fdopen(fd, 'rb', closefd=False) as stream:
            return stream.read()


def _read_manifest(closed: ClosedRunInputs, uri: str) -> tuple[ArtifactManifest, str]:
    try:
        policy = mapping(mapping(closed.inputs['policies'])['export_policy'])
        root = text(policy['output_directory'])
        required = tuple(mapping(value) for value in sequence(policy['required_artifacts']))
        names = {text(row['kind']): text(row['name']) for row in required}
        if len(required) != 3 or names.keys() != {'gds', 'cdl', 'json'} or len(set(names.values())) != 3:
            raise ValueError('expected three distinct required core artifacts')
    except (KeyError, ValueError) as exc:
        raise ValidationPrerequisiteError('InvalidExportPolicy', '/policies/export_policy', str(exc)) from exc
    parts = uri.split('/')
    if (len(parts) != 5 or parts[0] != root or parts[4] != 'manifest.json'
            or not all(PATH_TOKEN.fullmatch(p) for p in parts[:-1])):
        raise ValidationPrerequisiteError('InvalidManifestURI', uri, 'expected a versioned W028 manifest path')
    if parts[1:3] != [closed.record.run_id, closed.record.final_snapshot_ref.digest]:
        raise ValidationPrerequisiteError('ManifestBindingMismatch', uri, 'URI selects a different run or snapshot')
    try:
        raw = read_published(closed.site_parent, uri)
    except OSError as exc:
        raise ValidationPrerequisiteError('ManifestUnavailable', uri, str(exc)) from exc
    try:
        manifest = ArtifactManifest.from_bytes(raw)
    except (ValueError, RecursionError) as exc:
        raise ValidationPrerequisiteError('InvalidManifest', uri, str(exc)) from exc

    expected = {'uri': uri, 'run_id': closed.record.run_id, 'run_record_ref': closed.record_ref,
                'final_snapshot_ref': closed.record.final_snapshot_ref,
                'ordered_commit_ids': closed.record.ordered_commit_ids}
    for field, expected_value in expected.items():
        if getattr(manifest, field) != expected_value:
            raise ValidationPrerequisiteError('ManifestBindingMismatch', uri + '#/' + field,
                                              f'expected {expected_value}, found {getattr(manifest, field)}')

    directory = uri.rpartition('/')[0]
    for index, obj in enumerate(manifest.objects):
        expected_uri = f'{directory}/{names[obj.type]}'
        if obj.uri != expected_uri:
            raise ValidationPrerequisiteError('ManifestPolicyMismatch', f'{uri}#/objects/{index}/uri',
                                              f'expected {expected_uri}, found {obj.uri}')
    return manifest, sha256(raw).hexdigest()


def open_validation(repository: PublicationRepository, run_id: str, manifest_uri: str) -> ValidationInputs:
    try:
        closed = open_closed_run(repository, run_id)
    except ExportError as exc:
        codes = {'RunNotExportable': 'RunNotValidatable', 'ExportReferenceFailure': 'ValidationReferenceFailure',
                 'ExportBindingMismatch': 'ValidationBindingMismatch', 'InvalidExportFact': 'InvalidValidationInput'}
        raise ValidationPrerequisiteError(
            codes.get(exc.code, exc.code), exc.location, exc.reason, closure_ref=exc.closure_ref,
            run_record_ref=exc.run_record_ref, final_snapshot_ref=exc.final_snapshot_ref,
            stage_failure_ref=exc.stage_failure_ref,
        ) from exc
    try:
        manifest, marker_digest = _read_manifest(closed, manifest_uri)
    except ValidationPrerequisiteError as exc:
        exc.closure_ref = closed.closure_ref
        exc.run_record_ref = closed.record_ref
        exc.final_snapshot_ref = closed.record.final_snapshot_ref
        raise
    return ValidationInputs(closed.site_parent, closed.snapshot, closed.record, closed.closure_ref,
                            closed.record_ref, closed.checkpoint_ref, closed.checkpoint, closed.inputs, manifest, marker_digest)
