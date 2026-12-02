"""Bind both report formats to the same closed run and previously completed checks."""
from __future__ import annotations

from hashlib import sha256

from layauto_v2.domain.artifacts import OBJECT_NAME, PATH_TOKEN, ExportError
from layauto_v2.domain.evidence import SourceRef
from layauto_v2.domain.geometry import mapping, sequence, text
from layauto_v2.repository import PublicationRepository
from layauto_v2.validation.binding import ValidationInputs, ValidationPrerequisiteError, open_validation
from layauto_v2.validation.profile import load_profile
from layauto_v2.validation.result import ValidationFailure, ValidationResult

from .facts import build_reports
from .result import ReportingPrerequisiteError, ReportingResult
from .store import publish_reports


def _report_names(ctx: ValidationInputs) -> tuple[str, str]:
    location = '/config/outputs/reports'
    try:
        outputs = mapping(mapping(ctx.inputs['config'])['outputs'])
        names = tuple(text(name) for name in sequence(outputs['reports']))
        if len(names) != 2 or not all(OBJECT_NAME.fullmatch(name) for name in names):
            raise ValueError('expected two report filenames in the output directory')
        human, = (name for name in names if name.lower().endswith('.md'))
        machine, = (name for name in names if name.lower().endswith('.json'))
    except (KeyError, ValueError) as exc:
        raise ReportingPrerequisiteError('InvalidReportNames', location,
                                        f'expected one Markdown and one JSON report: {exc}',
                                        run_record_ref=ctx.record_ref) from exc
    return human, machine


def _bound_record(ctx: ValidationInputs, policy_ref: SourceRef, validation: ValidationResult,
                  failure: ValidationFailure | None) -> None:
    manifest = SourceRef(ctx.manifest.uri, ctx.manifest_sha256)
    bindings = (
        ('run_id', ctx.record.run_id, validation.run_id),
        ('run_record_ref', ctx.record_ref, validation.run_record_ref),
        ('final_snapshot_ref', ctx.record.final_snapshot_ref, validation.final_snapshot_ref),
        ('ordered_commit_ids', ctx.record.ordered_commit_ids, validation.ordered_commit_ids),
        ('manifest_ref/uri', manifest.uri, validation.manifest_ref.uri),
        ('manifest_ref/sha256', manifest.sha256, validation.manifest_ref.sha256),
        ('manifest_ref', manifest, validation.manifest_ref),
        ('policy_ref', policy_ref, validation.policy_ref),
        ('stage_failure', failure, validation.stage_failure),
    )
    for field, expected, actual in bindings:
        if expected != actual:
            raise ReportingPrerequisiteError('ReportBindingMismatch', f'/validation/{field}',
                                            f'expected {expected!r}, found {actual!r}',
                                            run_record_ref=ctx.record_ref)


def write_reports(repository: PublicationRepository, run_id: str, manifest_uri: str,
                  validation: ValidationResult, stage_failure: ValidationFailure | None,
                  report_attempt_id: str) -> ReportingResult:
    if not isinstance(report_attempt_id, str) or not PATH_TOKEN.fullmatch(report_attempt_id):
        raise ReportingPrerequisiteError('InvalidReportAttempt', '/report_attempt_id', 'expected an ASCII path token')
    try:
        ctx = open_validation(repository, run_id, manifest_uri)
        profile = load_profile(ctx)
    except ValidationPrerequisiteError as exc:
        raise ReportingPrerequisiteError(exc.code, exc.location, exc.reason,
                                        run_record_ref=exc.run_record_ref) from exc

    # Take one canonical snapshot at the boundary. Both views and the receipt
    # use this identity, including the actual runtimes recorded by W029.
    raw = validation.to_bytes()
    frozen = ValidationResult.from_bytes(raw)
    _bound_record(ctx, profile.source, frozen, stage_failure)
    names = _report_names(ctx)
    checksum = sha256(raw).hexdigest()
    try:
        payloads = build_reports(repository, ctx, frozen, raw, checksum)
    except ExportError as exc:
        raise ReportingPrerequisiteError(exc.code, exc.location, exc.reason,
                                        run_record_ref=ctx.record_ref) from exc
    return publish_reports(ctx, frozen, checksum, report_attempt_id, names, payloads)
