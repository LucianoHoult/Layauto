"""Publish each required report independently under its validation's digest."""
from __future__ import annotations

import errno
import os
import stat
from hashlib import sha256
from pathlib import Path
from typing import Final

from layauto_v2.export.store import output_directory, publish_bytes
from layauto_v2.validation.binding import ValidationInputs
from layauto_v2.validation.result import ValidationResult

from .result import FailedReport, PublishedReport, ReportFile, ReportingResult, ReportRole

_ROLES: Final[tuple[ReportRole, ReportRole]] = ('human_report', 'machine_report')


def _reuse_report(fd: int, name: str, payload: bytes) -> tuple[int, str]:
    """A retry may reuse an immutable final file after reading its exact contents."""
    flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
    existing = os.open(name, flags, dir_fd=fd)
    try:
        info = os.fstat(existing)
        if not stat.S_ISREG(info.st_mode) or info.st_mode & 0o222 or info.st_size != len(payload):
            raise FileExistsError(errno.EEXIST, 'final path occupied by a different or mutable object', name)
        with os.fdopen(existing, 'rb', closefd=False) as reader:
            actual = reader.read(len(payload) + 1)
    finally:
        os.close(existing)
    if actual != payload:
        raise FileExistsError(errno.EEXIST, 'final path contains different bytes', name)
    return len(actual), sha256(actual).hexdigest()


def _publish_report(site: Path, directory: Path, role: ReportRole, name: str, payload: bytes) -> ReportFile:
    uri = (directory / name).as_posix()
    try:
        with output_directory(site, directory) as fd:
            try:
                size, digest = publish_bytes(fd, name, payload)
            except FileExistsError:
                size, digest = _reuse_report(fd, name, payload)
            return PublishedReport(role, uri, size, digest)
    except OSError as exc:
        return FailedReport(role, uri, exc.strerror or str(exc), exc.errno)


def publish_reports(ctx: ValidationInputs, validation: ValidationResult, validation_sha256: str,
                    report_attempt_id: str, names: tuple[str, str], payloads: tuple[bytes, bytes]) -> ReportingResult:
    directory = Path(ctx.manifest.uri).parent / 'reports' / validation_sha256 / report_attempt_id
    reports = tuple(_publish_report(ctx.site_parent, directory, role, name, data)
                    for role, name, data in zip(_ROLES, names, payloads, strict=True))
    return ReportingResult(validation.run_id, validation.run_record_ref, validation.final_snapshot_ref,
                           validation.ordered_commit_ids, validation.manifest_ref, validation.policy_ref,
                           validation_sha256, validation.aggregate_disposition, validation.stage_failure,
                           report_attempt_id, reports)
