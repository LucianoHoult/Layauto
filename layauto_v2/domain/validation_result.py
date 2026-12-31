"""Immutable observations from Stage 6. No repository publication or terminal state."""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, fields, is_dataclass
import json
from typing import Literal, TypeAlias

from layauto_v2.domain.codec import FrozenMap, freeze_map
from layauto_v2.domain.evidence import SourceRef
from layauto_v2.domain.publication import ContentRef

Status: TypeAlias = Literal['pass', 'fail', 'error', 'deferred', 'skipped']
Coverage: TypeAlias = Literal['complete', 'degraded', 'none']
CORE_LOCAL_CHECKS = ('geometry_readback', 'cdl_semantics', 'json_components', 'audit_readiness')
RULE_CHECK_IDS = ('all_mandatory_toy_rules', 'all_mandatory_rules')
LOCAL_CHECKS = ('geometry_readback', 'cdl_semantics', 'json_components', 'fixture_oracle',
                'audit_readiness', 'all_mandatory_toy_rules')
ALL_LOCAL_CHECKS = CORE_LOCAL_CHECKS + RULE_CHECK_IDS + ('fixture_oracle',)
EXTERNAL_CHECKS = ('calibre_drc', 'calibre_lvs', 'production_downstream_open_syntax',
                   'virtuoso_dry_run', 'virtuoso_readback')

Disposition: TypeAlias = Literal['accept', 'requires_review', 'reject']


class CheckProblem(Exception):
    """An expected, located mismatch or inability to finish one check."""

    def __init__(self, status: Literal['fail', 'error'], location: str, reason: str, *,
                 evidence_refs: tuple[str, ...] = (), details: Mapping[str, object] | None = None,
                 coverage: Coverage = 'degraded') -> None:
        super().__init__(reason)
        self.status = status
        self.location = location
        self.reason = reason
        self.evidence_refs = evidence_refs
        self.details = freeze_map(details or {})
        self.coverage = coverage


@dataclass(frozen=True, slots=True)
class CheckResult:
    check_id: str
    execution_status: Status
    coverage: Coverage
    finding_severity: Literal['info', 'warning', 'error']
    policy_disposition: Disposition
    reason: str
    evidence_refs: tuple[str, ...]
    localized_refs: tuple[str, ...]
    runtime_ms: int | None
    return_code: int | None
    details: FrozenMap

    def __post_init__(self) -> None:
        if (self.execution_status not in ('pass', 'fail', 'error', 'deferred', 'skipped')
                or self.coverage not in ('complete', 'degraded', 'none')
                or self.finding_severity not in ('info', 'warning', 'error')
                or self.policy_disposition not in ('accept', 'requires_review', 'reject')):
            raise ValueError('unknown check status, coverage, severity or disposition')
        if not (isinstance(self.check_id, str) and self.check_id and isinstance(self.reason, str) and self.reason):
            raise ValueError('check needs a name and reason')
        if not self.evidence_refs:
            raise ValueError('check needs evidence')
        for refs in (self.evidence_refs, self.localized_refs):
            if type(refs) is not tuple or not all(isinstance(ref, str) and ref for ref in refs):
                raise ValueError('invalid check references')
        if self.return_code is not None or type(self.details) is not FrozenMap:
            raise ValueError('expected in-process check evidence')
        if self.execution_status in ('deferred', 'skipped'):
            if self.runtime_ms is not None or self.coverage != 'none':
                raise ValueError('an unexecuted check has no time or coverage')
        elif type(self.runtime_ms) is not int or self.runtime_ms < 0:
            raise ValueError('local checks record a nonnegative elapsed time')
        if self.execution_status in ('fail', 'error') and (not self.localized_refs or self.policy_disposition != 'reject'):
            raise ValueError('a failed required check must locate and reject the finding')


@dataclass(frozen=True, slots=True)
class ValidationFailure:
    """StageFailure for a published set with one or more required check failures."""

    run_id: str
    code: str
    reason: str
    completed_refs: tuple[str, ...]
    localized_refs: tuple[str, ...]
    stage: str = '6.validation'
    category: str = 'validation'
    kind: str = 'stage_failure'


def failure_code(rows: tuple[CheckResult, ...]) -> str:
    if any(row.execution_status == 'fail' for row in rows):
        return 'SELF_CONSISTENCY_VIOLATION'
    return 'REQUIRED_READER_ERROR'


def _json_fields(value: object) -> object:
    if isinstance(value, FrozenMap):
        return dict(value.items())
    if is_dataclass(value) and not isinstance(value, type):
        return {field.name: getattr(value, field.name) for field in fields(value)}
    raise TypeError(f'unsupported validation result value {type(value).__name__}')


@dataclass(frozen=True, slots=True)
class ValidationResult:
    run_id: str
    run_record_ref: ContentRef
    final_snapshot_ref: ContentRef
    ordered_commit_ids: tuple[ContentRef, ...]
    manifest_ref: SourceRef
    policy_ref: SourceRef
    checks: tuple[CheckResult, ...]
    aggregate_disposition: Disposition
    stage_failure: ValidationFailure | None
    schema_version: str = 'layauto-validation/1'

    @property
    def kind(self) -> Literal['validation']:
        return 'validation'

    def __post_init__(self) -> None:
        if (self.schema_version != 'layauto-validation/1' or self.run_record_ref.kind != 'run_record'
                or self.run_record_ref.run_id != self.run_id or self.final_snapshot_ref.kind != 'snapshot'
                or self.ordered_commit_ids != () or not self.policy_ref.sha256 or not self.manifest_ref.sha256):
            raise ValueError('invalid validation version or closed-run references')
        parts = self.manifest_ref.uri.split('/')
        if (len(parts) != 5 or parts[1:3] != [self.run_id, self.final_snapshot_ref.digest]
                or parts[-1] != 'manifest.json'):
            raise ValueError('manifest does not address this run and snapshot')
        ids = {row.check_id for row in self.checks}
        rule_ids = ids & set(RULE_CHECK_IDS)
        expected_base = set(CORE_LOCAL_CHECKS) | set(EXTERNAL_CHECKS)
        if (len(ids) != len(self.checks) or len(rule_ids) != 1
                or not expected_base <= ids
                or not (ids - expected_base - rule_ids) <= {'fixture_oracle'}):
            raise ValueError('check identities differ from the supported validation policy')
        for row in self.checks:
            if row.check_id in ALL_LOCAL_CHECKS:
                if row.execution_status not in ('pass', 'fail', 'error'):
                    raise ValueError('required local check lacks an execution outcome')
                if row.execution_status == 'pass' and (row.coverage, row.finding_severity, row.policy_disposition) != (
                        'complete', 'info', 'accept'):
                    raise ValueError('inconsistent passing check')
                if row.execution_status != 'pass' and row.finding_severity != 'error':
                    raise ValueError('required finding must carry error severity')
            elif (row.execution_status, row.finding_severity, row.policy_disposition) != (
                    'deferred', 'warning', 'requires_review'):
                raise ValueError('unsupported external check execution')
        rejected = tuple(row for row in self.checks if row.policy_disposition == 'reject')
        expected = 'reject' if rejected else 'requires_review'
        if self.aggregate_disposition != expected or bool(rejected) != (self.stage_failure is not None):
            raise ValueError('validation aggregate differs from its checks')
        failure = self.stage_failure
        if failure is not None:
            locations = tuple(loc for row in rejected for loc in row.localized_refs)
            if (failure.run_id != self.run_id or failure.stage != '6.validation' or failure.category != 'validation'
                    or failure.kind != 'stage_failure' or failure.localized_refs != locations
                    or failure.completed_refs != (self.run_record_ref.id, self.final_snapshot_ref.id,
                                                  f'{self.manifest_ref.uri}@sha256:{self.manifest_ref.sha256}')
                    or failure.code != failure_code(rejected)
                    or not isinstance(failure.reason, str) or not failure.reason):
                raise ValueError('failure does not describe this run and its rejected checks')

    def to_bytes(self) -> bytes:
        """Encode the check record and its frozen dependencies for downstream readers."""
        return json.dumps(self, default=_json_fields, sort_keys=True, ensure_ascii=True,
                          separators=(',', ':'), allow_nan=False).encode('utf-8')

    @classmethod
    def from_bytes(cls, data: bytes) -> ValidationResult:
        """Restore the typed record and reject missing, conflicting or ambiguous evidence."""
        try:
            wire = json.loads(data)
            checks = tuple(CheckResult(**{
                **row, 'evidence_refs': tuple(row['evidence_refs']), 'localized_refs': tuple(row['localized_refs']),
                'details': freeze_map(row['details']),
            }) for row in wire['checks'])
            failure = wire['stage_failure']
            if failure is not None:
                failure = ValidationFailure(**{
                    **failure, 'completed_refs': tuple(failure['completed_refs']),
                    'localized_refs': tuple(failure['localized_refs']),
                })
            result = cls(**{
                **wire, 'run_record_ref': ContentRef(**wire['run_record_ref']),
                'final_snapshot_ref': ContentRef(**wire['final_snapshot_ref']),
                'ordered_commit_ids': tuple(ContentRef(**ref) for ref in wire['ordered_commit_ids']),
                'manifest_ref': SourceRef(**wire['manifest_ref']), 'policy_ref': SourceRef(**wire['policy_ref']),
                'checks': checks, 'stage_failure': failure,
            })
            if result.to_bytes() != data:
                raise ValueError('noncanonical validation result')
            return result
        except (TypeError, KeyError, AttributeError, RecursionError) as exc:
            raise ValueError('malformed validation result') from exc
