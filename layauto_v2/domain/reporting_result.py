"""Immutable receipts for required Stage 6 reports on a closed no-change run."""
from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass, field
from typing import Literal, TypeAlias

from layauto_v2.domain.artifacts import OBJECT_NAME, PATH_TOKEN
from layauto_v2.domain.evidence import SourceRef
from layauto_v2.domain.publication import ContentRef
from .validation_result import Disposition, ValidationFailure

ReportRole: TypeAlias = Literal['human_report', 'machine_report']
_SHA256 = re.compile(r'[0-9a-f]{64}')


@dataclass(frozen=True, slots=True)
class PublishedReport:
    role: ReportRole
    uri: str
    size_bytes: int
    actual_byte_sha256: str
    status: Literal['written'] = field(default='written', init=False)
    required: Literal[True] = field(default=True, init=False)

    def __post_init__(self) -> None:
        if type(self.size_bytes) is not int or self.size_bytes < 0 or not _SHA256.fullmatch(self.actual_byte_sha256):
            raise ValueError('published report requires its actual byte count and SHA-256')


@dataclass(frozen=True, slots=True)
class FailedReport:
    role: ReportRole
    uri: str
    reason: str
    errno: int | None
    status: Literal['failed'] = field(default='failed', init=False)
    required: Literal[True] = field(default=True, init=False)

    def __post_init__(self) -> None:
        if not isinstance(self.reason, str) or not self.reason or (self.errno is not None and type(self.errno) is not int):
            raise ValueError('failed report requires an observed write error')


ReportFile: TypeAlias = PublishedReport | FailedReport


@dataclass(frozen=True, slots=True)
class ReportingFailure:
    run_id: str
    reason: str
    completed_refs: tuple[str, ...]
    localized_refs: tuple[str, ...]
    code: str = field(default='REQUIRED_REPORT_WRITE_FAILED', init=False)
    stage: str = field(default='6.reporting', init=False)
    category: str = field(default='reporting', init=False)
    kind: str = field(default='stage_failure', init=False)


@dataclass(frozen=True, slots=True)
class ReportingResult:
    """execution_status describes report I/O. disposition carries the policy outcome so far."""

    run_id: str
    run_record_ref: ContentRef
    final_snapshot_ref: ContentRef
    ordered_commit_ids: tuple[ContentRef, ...]
    manifest_ref: SourceRef
    policy_ref: SourceRef
    validation_sha256: str
    validation_disposition: Disposition
    validation_failure: ValidationFailure | None
    report_attempt_id: str
    reports: tuple[ReportFile, ...]
    execution_status: Literal['pass', 'error'] = field(init=False)
    disposition: Disposition = field(init=False)
    stage_failure: ReportingFailure | None = field(init=False)
    schema_version: str = field(default='layauto-reporting/1', init=False)

    @property
    def kind(self) -> Literal['reporting']:
        return 'reporting'

    def __post_init__(self) -> None:
        if (self.run_record_ref.kind != 'run_record' or self.run_record_ref.run_id != self.run_id
                or self.final_snapshot_ref.kind != 'snapshot' or self.ordered_commit_ids != ()
                or not _SHA256.fullmatch(self.validation_sha256) or not PATH_TOKEN.fullmatch(self.report_attempt_id)
                or not self.manifest_ref.sha256 or not self.policy_ref.sha256):
            raise ValueError('invalid reporting result references')
        parts = self.manifest_ref.uri.split('/')
        if (len(parts) != 5 or not all(PATH_TOKEN.fullmatch(part) for part in parts[:-1])
                or parts[1:3] != [self.run_id, self.final_snapshot_ref.digest] or parts[-1] != 'manifest.json'):
            raise ValueError('manifest URI does not select this run and snapshot')
        completed = (self.run_record_ref.id, self.final_snapshot_ref.id,
                     f'{self.manifest_ref.uri}@sha256:{self.manifest_ref.sha256}')
        previous = self.validation_failure
        if self.validation_disposition not in ('requires_review', 'reject') or (
                self.validation_disposition == 'reject') != (previous is not None):
            raise ValueError('validation disposition does not match validation failure')
        if previous is not None and (
                previous.run_id != self.run_id or previous.completed_refs != completed
                or (previous.kind, previous.stage, previous.category) != ('stage_failure', '6.validation', 'validation')
                or previous.code not in ('SELF_CONSISTENCY_VIOLATION', 'REQUIRED_READER_ERROR')
                or not isinstance(previous.reason, str) or not previous.reason or type(previous.localized_refs) is not tuple
                or not previous.localized_refs or not all(isinstance(ref, str) and ref for ref in previous.localized_refs)):
            raise ValueError('invalid upstream validation failure')

        if (type(self.reports) is not tuple or not all(isinstance(row, (PublishedReport, FailedReport)) for row in self.reports)
                or tuple(row.role for row in self.reports) != ('human_report', 'machine_report')
                or len({row.uri for row in self.reports}) != 2):
            raise ValueError('expected outcomes for two distinct required reports')
        prefix = parts[:-1] + ['reports', self.validation_sha256, self.report_attempt_id]
        for row in self.reports:
            path = row.uri.split('/')
            if path[:-1] != prefix or not OBJECT_NAME.fullmatch(path[-1]):
                raise ValueError('report URI does not select this validation and reporting attempt')

        failed = [row for row in self.reports if isinstance(row, FailedReport)]
        failure = None
        if failed:
            written = tuple(f'{row.uri}@sha256:{row.actual_byte_sha256}' for row in self.reports
                            if isinstance(row, PublishedReport))
            failure = ReportingFailure(self.run_id, '; '.join(f'{row.role}: {row.reason}' for row in failed),
                                       (*completed, f'ValidationResult@sha256:{self.validation_sha256}', *written),
                                       tuple(row.uri for row in failed))
        object.__setattr__(self, 'stage_failure', failure)
        object.__setattr__(self, 'execution_status', 'error' if failure else 'pass')
        object.__setattr__(self, 'disposition', 'reject' if failure else self.validation_disposition)

    def to_bytes(self) -> bytes:
        return json.dumps(asdict(self), sort_keys=True, ensure_ascii=False, separators=(',', ':'),
                          allow_nan=False).encode('utf-8', errors='backslashreplace')

    @classmethod
    def from_bytes(cls, data: bytes) -> ReportingResult:
        """Decode the immutable observations and check all derived fields against them."""
        try:
            wire = json.loads(data)
            rows: list[ReportFile] = []
            for row in wire['reports']:
                status = row['status']
                if status == 'written':
                    rows.append(PublishedReport(row['role'], row['uri'], row['size_bytes'], row['actual_byte_sha256']))
                elif status == 'failed':
                    rows.append(FailedReport(row['role'], row['uri'], row['reason'], row['errno']))
                else:
                    raise ValueError('unknown report status')
            previous = wire['validation_failure']
            if previous is not None:
                previous = ValidationFailure(**{**previous, 'localized_refs': tuple(previous['localized_refs']),
                                                'completed_refs': tuple(previous['completed_refs'])})
            result = cls(wire['run_id'], ContentRef(**wire['run_record_ref']), ContentRef(**wire['final_snapshot_ref']),
                         tuple(ContentRef(**ref) for ref in wire['ordered_commit_ids']), SourceRef(**wire['manifest_ref']),
                         SourceRef(**wire['policy_ref']), wire['validation_sha256'], wire['validation_disposition'],
                         previous, wire['report_attempt_id'], tuple(rows))
            if result.to_bytes() != data:
                raise ValueError('noncanonical or inconsistent reporting result')
            return result
        except (AttributeError, KeyError, TypeError, RecursionError) as exc:
            raise ValueError('malformed reporting result') from exc


class ReportingPrerequisiteError(Exception):
    """A located mismatch before reporting can publish either required file."""

    def __init__(self, code: str, location: str, reason: str, *, run_record_ref: ContentRef | None = None) -> None:
        self.code = code
        self.location = location
        self.reason = reason
        self.run_record_ref = run_record_ref
        super().__init__(f'{code} at {location}: {reason}')
