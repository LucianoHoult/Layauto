"""Authenticate already completed Stage 6 receipts against a frozen run and policy."""
from __future__ import annotations

from hashlib import sha256

from .artifacts import ArtifactManifest
from .codec import FrozenMap
from .evidence import SourceRef
from .geometry import mapping, sequence, text
from .publication import BaselineSnapshot, ContentRef, FinalizePipelineRequest, Stage5RunRecord
from .reporting_result import ReportingResult
from .validation_profile import FrozenPolicyError, frozen_policy_ref as frozen_policy_ref, read_profile
from .validation_result import ValidationResult


class TerminalBindingError(ValueError):
    """A located conflict between the supplied receipts and the selected records."""


def _equal(location: str, expected: object, actual: object) -> None:
    if expected != actual:
        raise TerminalBindingError(f'{location}: expected {expected!r}, found {actual!r}')


def bind_stage6(request: FinalizePipelineRequest, record_ref: ContentRef, record: Stage5RunRecord,
                inputs: FrozenMap, snapshot: BaselineSnapshot) -> tuple[ArtifactManifest, ValidationResult, ReportingResult]:
    """Decode once from the request. No filesystem or mutable producer state is involved."""
    if request.manifest_bytes is None or request.validation_bytes is None or request.reporting_bytes is None:
        raise TerminalBindingError('/receipts: expected manifest, validation and reporting')
    try:
        manifest = ArtifactManifest.from_bytes(request.manifest_bytes)
    except (ValueError, RecursionError) as exc:
        raise TerminalBindingError(f'/manifest: {exc}') from exc
    try:
        validation = ValidationResult.from_bytes(request.validation_bytes)
    except (ValueError, RecursionError) as exc:
        raise TerminalBindingError(f'/validation: {exc}') from exc
    try:
        reporting = ReportingResult.from_bytes(request.reporting_bytes)
    except (ValueError, RecursionError) as exc:
        raise TerminalBindingError(f'/reporting: {exc}') from exc

    for label, receipt in (('manifest', manifest), ('validation', validation), ('reporting', reporting)):
        _equal(f'/{label}/run_id', request.run_id, receipt.run_id)
        _equal(f'/{label}/run_record_ref', record_ref, receipt.run_record_ref)
        _equal(f'/{label}/final_snapshot_ref', record.final_snapshot_ref, receipt.final_snapshot_ref)
        _equal(f'/{label}/ordered_commit_ids', record.ordered_commit_ids, receipt.ordered_commit_ids)
    try:
        profile = read_profile(inputs, snapshot)
    except FrozenPolicyError as exc:
        raise TerminalBindingError(f'{exc.location}: {exc}') from exc
    marker = SourceRef(manifest.uri, sha256(request.manifest_bytes).hexdigest())
    for label, linked in (('validation', validation), ('reporting', reporting)):
        _equal(f'/{label}/manifest_ref', marker, linked.manifest_ref)
        _equal(f'/{label}/policy_ref', profile.source, linked.policy_ref)
    _equal('/reporting/validation_sha256', sha256(request.validation_bytes).hexdigest(), reporting.validation_sha256)
    _equal('/reporting/validation_disposition', validation.aggregate_disposition, reporting.validation_disposition)
    _equal('/reporting/validation_failure', validation.stage_failure, reporting.validation_failure)

    export = mapping(mapping(inputs['policies'])['export_policy'])
    _equal('/manifest/uri', export['output_directory'], manifest.uri.split('/')[0])
    declarations = tuple(mapping(row) for row in sequence(export['required_artifacts']))
    _equal('/manifest/objects', sorted((text(row['kind']), text(row['name'])) for row in declarations),
           sorted((obj.type, obj.uri.rsplit('/', 1)[1]) for obj in manifest.objects))
    outputs = mapping(mapping(inputs['config'])['outputs'])
    names = tuple(text(name) for name in sequence(outputs['reports']))
    _equal('/reporting/reports', sorted(names), sorted(row.uri.rsplit('/', 1)[1] for row in reporting.reports))
    for row in reporting.reports:
        extension = '.md' if row.role == 'human_report' else '.json'
        if not row.uri.lower().endswith(extension):
            raise TerminalBindingError(f'/reporting/reports/{row.role}: expected the selected {extension} report')

    # W029 checks derive their aggregate; W030 derives its disposition from its required writes.
    # Authenticate these outcomes against the selected synthetic policy before using the latter.
    _equal('/validation/checks', profile.required + profile.deferred, tuple(row.check_id for row in validation.checks))
    policy = mapping(mapping(inputs['policies'])['validation_policy'])
    disposition = policy['normal_terminal_disposition']
    if any(check.execution_status == 'fail' for check in validation.checks):
        disposition = policy['required_violation_disposition']
    elif validation.stage_failure is not None:
        disposition = policy['required_execution_error_disposition']
    _equal('/validation/aggregate_disposition', disposition, validation.aggregate_disposition)
    if reporting.stage_failure is not None:
        disposition = policy['required_execution_error_disposition']
    _equal('/reporting/disposition', disposition, reporting.disposition)
    return manifest, validation, reporting
