"""Immutable run, audit and snapshot contracts for process-local publication."""
from __future__ import annotations

import re
from dataclasses import InitVar, dataclass, field
from typing import TYPE_CHECKING, Literal, TypeAlias, Union, cast

from .codec import FrozenMap, digest, freeze_map
from .evidence import EvidenceRecord, SourceFile, SourceRef
from .results import EvidenceIssue, ParseResult

if TYPE_CHECKING:
    from .artifacts import ArtifactManifest, ExportError
    from .validation_result import ValidationFailure, ValidationResult
    from .reporting_result import ReportingFailure, ReportingResult

VERSION = 'layauto-precontext/1'
STAGE5_VERSION = 'layauto-stage5/1'
STAGE6_VERSION = 'layauto-terminal/1'
ContentKind: TypeAlias = Literal['request', 'attempt', 'tool_run', 'parse', 'evidence',
                                  'stage_failure', 'checkpoint', 'run_record',
                                  'closure', 'pipeline_result', 'snapshot', 'target_intent',
                                  'initialization_event', 'state_head', 'sealed_context',
                                  'planning_audit', 'rule_audit', 'manifest', 'validation', 'reporting']
KINDS = ('request', 'attempt', 'tool_run', 'parse', 'evidence', 'stage_failure',
         'checkpoint', 'run_record', 'closure', 'pipeline_result', 'snapshot', 'target_intent',
         'initialization_event', 'state_head', 'sealed_context', 'planning_audit', 'rule_audit',
         'manifest', 'validation', 'reporting')
FailureCategory: TypeAlias = Literal['read', 'config', 'parse', 'unsupported', 'binding',
                                     'internal', 'interrupted', 'run_record_freeze', 'planning', 'constraint']


def _text(value: object, label: str) -> None:
    if type(value) is not str or not value:
        raise ValueError(f'{label} must be a nonempty string')
    value.encode('utf-8')


def _sha(value: object) -> None:
    if type(value) is not str or re.fullmatch('[0-9a-f]{64}', value) is None:
        raise ValueError('expected SHA-256 lowercase hex')


def _version(value: str) -> None:
    if value != VERSION:
        raise ValueError('unsupported pre-context schema version')


def _revision(value: object) -> None:
    if type(value) is not int or value < 0:
        raise ValueError('revision must be a nonnegative integer')


def _sequence(owner: object, name: str, cls: type[object]) -> None:
    value = getattr(owner, name)
    if not isinstance(value, (tuple, list)) or any(type(v) is not cls for v in value):
        raise ValueError(f'invalid {name}')
    object.__setattr__(owner, name, tuple(value))


@dataclass(frozen=True)
class Selection:
    uri: str
    declared_sha256: str | None = None

    def __post_init__(self) -> None:
        _text(self.uri, 'selection URI')
        if '\x00' in self.uri:
            raise ValueError('selection URI contains NUL')
        if self.declared_sha256 is not None:
            _sha(self.declared_sha256)


@dataclass(frozen=True)
class ContentRef:
    kind: ContentKind
    run_id: str
    digest: str

    def __post_init__(self) -> None:
        if self.kind not in KINDS:
            raise ValueError('unsupported content ref kind')
        _text(self.run_id, 'run id')
        _sha(self.digest)

    @property
    def id(self) -> str:
        return f'{self.kind}:{self.run_id}:{self.digest}'


TypedRef = ContentRef


def _ref(ref: ContentRef, run_id: str, kinds: tuple[str, ...]) -> None:
    if type(ref) is not ContentRef or ref.run_id != run_id or ref.kind not in kinds:
        raise ValueError('reference kind/run mismatch')


def _refs(owner: object, name: str, run_id: str,
          kinds: tuple[str, ...] = ('tool_run', 'parse', 'evidence')) -> None:
    _sequence(owner, name, ContentRef)
    values: tuple[ContentRef, ...] = getattr(owner, name)
    for ref in values:
        _ref(ref, run_id, kinds)
    if len(set(values)) != len(values):
        raise ValueError('duplicate content reference')


@dataclass(frozen=True)
class RunRequest:
    proposed_run_id: str
    lineage_id: str
    idempotency_key: str
    site_path: str
    raw_input_selections: tuple[Selection, ...] = ()
    raw_capture_selections: tuple[Selection, ...] = ()
    config_policy_selections: tuple[Selection, ...] = ()
    raw_descriptor: FrozenMap = field(default_factory=lambda: FrozenMap({}))
    expected_state_head: str | None = None
    requested_mode: str = 'dummy_fixture'
    execution_mode: str = 'whole_intent'
    schema_version: str = VERSION
    operation_kind: Literal['create_attempt'] = 'create_attempt'
    kind: Literal['request'] = field(default='request', init=False)

    def __post_init__(self) -> None:
        _version(self.schema_version)
        if self.operation_kind != 'create_attempt':
            raise ValueError('invalid create operation')
        for name in ('proposed_run_id', 'lineage_id', 'idempotency_key', 'site_path',
                     'requested_mode', 'execution_mode'):
            _text(getattr(self, name), name)
        # Absolute POSIX paths bind the request independently of a later cwd.
        if not self.site_path.startswith('/') or self.site_path.startswith('//') or '\x00' in self.site_path:
            raise ValueError('site_path must be an explicit absolute POSIX path')
        if self.expected_state_head is not None:
            _text(self.expected_state_head, 'expected state head')
        for name in ('raw_input_selections', 'raw_capture_selections', 'config_policy_selections'):
            _sequence(self, name, Selection)
        uris = [s.uri for s in self.selections]
        if len(set(uris)) != len(uris):
            raise ValueError('duplicate declared selection URI')
        object.__setattr__(self, 'raw_descriptor', freeze_map(self.raw_descriptor))

    @property
    def run_id(self) -> str:
        return self.proposed_run_id

    @property
    def selections(self) -> tuple[Selection, ...]:
        return self.raw_input_selections + self.raw_capture_selections + self.config_policy_selections

    @property
    def selection_digests(self) -> FrozenMap:
        return freeze_map({name: digest(tuple({'uri': s.uri, 'declared_sha256': s.declared_sha256}
                                             for s in getattr(self, name)))
                           for name in ('raw_input_selections', 'raw_capture_selections',
                                        'config_policy_selections')})

    @property
    def raw_descriptor_digest(self) -> str:
        return digest(self.raw_descriptor)

    @property
    def digest(self) -> str:
        from .publication_codec import record_digest
        return record_digest(self)


@dataclass(frozen=True)
class RunAttempt:
    request: RunRequest
    revision: int = 0
    phase: Literal['unsealed', 'sealed_open', 'stage5_closed', 'terminal'] = 'unsealed'
    checkpoint_ref: ContentRef | None = None
    terminal_ref: ContentRef | None = None
    schema_version: str = VERSION
    context_ref: ContentRef | None = field(default=None, kw_only=True)
    closure_ref: ContentRef | None = field(default=None, kw_only=True)
    kind: Literal['attempt'] = field(default='attempt', init=False)

    def __post_init__(self) -> None:
        if type(self.request) is not RunRequest:
            raise ValueError('attempt requires RunRequest')
        _revision(self.revision)
        stage6_terminal = self.phase == 'terminal' and self.schema_version == STAGE6_VERSION
        if self.phase in ('sealed_open', 'stage5_closed') or stage6_terminal:
            version = {'sealed_open': BASELINE_VERSION, 'stage5_closed': STAGE5_VERSION,
                       'terminal': STAGE6_VERSION}[self.phase]
            if self.schema_version != version or self.context_ref is None or self.checkpoint_ref is None:
                raise ValueError('sealed attempt requires its version, checkpoint and context')
            _ref(self.context_ref, self.run_id, ('sealed_context',))
            if self.revision < 2:
                raise ValueError('sealed attempt precedes checkpoint')
        else:
            _version(self.schema_version)
            if self.context_ref is not None:
                raise ValueError('unexpected sealed context')
        if (self.phase == 'stage5_closed' or stage6_terminal) != (self.closure_ref is not None):
            raise ValueError('Stage 5 phase/closure pointer mismatch')
        if self.closure_ref is not None:
            _ref(self.closure_ref, self.run_id, ('closure',))
            if self.revision < (4 if stage6_terminal else 3):
                raise ValueError('Stage 5 closure must follow context seal')
        if self.phase not in ('unsealed', 'sealed_open', 'stage5_closed', 'terminal'):
            raise ValueError('unsupported attempt phase')
        if self.checkpoint_ref is not None:
            _ref(self.checkpoint_ref, self.run_id, ('checkpoint',))
        if self.terminal_ref is not None:
            _ref(self.terminal_ref, self.run_id, ('pipeline_result',))
        if (self.phase == 'terminal') != (self.terminal_ref is not None):
            raise ValueError('terminal phase/pointer mismatch')
        if self.revision == 0 and (self.checkpoint_ref is not None or self.terminal_ref is not None):
            raise ValueError('revision zero must be a fresh attempt')

    @property
    def run_id(self) -> str:
        return self.request.proposed_run_id

    @property
    def ref(self) -> ContentRef:
        from .publication_codec import content_ref
        return content_ref(self)


@dataclass(frozen=True)
class ExceptionCause:
    exception_type: str
    message: str

    def __post_init__(self) -> None:
        _text(self.exception_type, 'exception type')
        if type(self.message) is not str:
            raise ValueError('exception message must be a string')
        self.message.encode('utf-8')


def safe_exception_message(exc: BaseException) -> str:
    """Format a diagnostic without allowing it to replace the original failure.

    Exception arguments can have hostile __str__ methods, including ones that
    raise interrupts. Lone surrogates are escaped, preserving their identity in
    a valid UTF-8 diagnostic rather than breaking canonical record construction.
    """
    try:
        message = str(exc)
        return str.encode(message, 'utf-8', errors='backslashreplace').decode('utf-8') or safe_exception_type(exc)
    except BaseException:
        return '<unprintable exception>'


def safe_exception_type(exc: BaseException) -> str:
    """Obtain a type label without trusting a custom exception metaclass."""
    try:
        name = type(exc).__name__
        return str.encode(name, 'utf-8', errors='backslashreplace').decode('utf-8') or 'BaseException'
    except BaseException:
        return 'BaseException'


def exception_causes(exc: BaseException) -> tuple[ExceptionCause, ...]:
    """Best-effort cause snapshot; diagnostic errors never replace the failure."""
    result: list[ExceptionCause] = []
    seen: set[int] = set()
    current: BaseException | None = exc
    while current is not None and id(current) not in seen:
        seen.add(id(current))
        result.append(ExceptionCause(safe_exception_type(current), safe_exception_message(current)))
        try:
            cause = current.__cause__
            following = cause if cause is not None else (
                None if current.__suppress_context__ else current.__context__)
            current = following if isinstance(following, BaseException) else None
        except BaseException:
            break
    return tuple(result)


@dataclass(frozen=True)
class AcquisitionEvent:
    uri: str
    path: str
    operation: Literal['read', 'probe']
    status: Literal['success', 'present', 'absent', 'error', 'interrupted']
    sha256: str | None = None
    exception_type: str | None = None
    message: str | None = None

    def __post_init__(self) -> None:
        _text(self.uri, 'acquisition URI')
        _text(self.path, 'acquisition path')
        if self.operation not in ('read', 'probe'):
            raise ValueError('invalid acquisition operation')
        if self.status in ('error', 'interrupted'):
            _text(self.exception_type, 'acquisition exception type')
            if type(self.message) is not str or self.sha256 is not None:
                raise ValueError('failed acquisition cannot claim bytes')
        elif self.operation == 'read' and self.status == 'success':
            _sha(self.sha256)
            if self.exception_type is not None or self.message is not None:
                raise ValueError('successful acquisition cannot contain an exception')
        elif self.operation == 'probe' and self.status in ('present', 'absent'):
            if any(x is not None for x in (self.sha256, self.exception_type, self.message)):
                raise ValueError('probe cannot claim bytes or an exception')
        else:
            raise ValueError('invalid acquisition operation/status combination')


@dataclass(frozen=True)
class ToolRunResult:
    run_id: str
    tool_run_id: str
    sources: tuple[SourceFile, ...]
    events: tuple[AcquisitionEvent, ...]
    execution_status: Literal['completed', 'error', 'interrupted'] = 'completed'
    tool_name: Literal['fixture-reader'] = 'fixture-reader'
    mode: Literal['dummy_fixture'] = 'dummy_fixture'
    schema_version: str = VERSION
    kind: Literal['tool_run'] = field(default='tool_run', init=False)

    def __post_init__(self) -> None:
        _version(self.schema_version)
        _text(self.run_id, 'run id')
        _text(self.tool_run_id, 'tool run id')
        if self.tool_name != 'fixture-reader' or self.mode != 'dummy_fixture':
            raise ValueError('this acquisition contract cannot claim real EDA execution')
        _sequence(self, 'sources', SourceFile)
        _sequence(self, 'events', AcquisitionEvent)
        source_pairs = {(s.uri, s.sha256) for s in self.sources}
        if len({s.uri for s in self.sources}) != len(self.sources):
            raise ValueError('duplicate acquisition source URI')
        read_pairs = {(e.uri, e.sha256) for e in self.events if e.operation == 'read' and e.status == 'success'}
        if source_pairs != read_pairs:
            raise ValueError('acquisition events and actual source bytes disagree')
        expected = ('interrupted' if any(e.status == 'interrupted' for e in self.events) else
                    'error' if any(e.status == 'error' for e in self.events) else 'completed')
        if self.execution_status != expected:
            raise ValueError('execution status does not match actual acquisition events')


@dataclass(frozen=True)
class ParseAudit:
    run_id: str
    tool_ref: ContentRef
    result: ParseResult
    schema_version: str = VERSION
    kind: Literal['parse'] = field(default='parse', init=False)

    def __post_init__(self) -> None:
        _version(self.schema_version)
        _text(self.run_id, 'run id')
        _ref(self.tool_ref, self.run_id, ('tool_run',))
        if type(self.result) is not ParseResult or self.result.tool_run_id is None:
            raise ValueError('pipeline parse must link an actual tool run')


@dataclass(frozen=True)
class EvidenceAudit:
    run_id: str
    tool_ref: ContentRef
    evidence: EvidenceRecord
    parse_ref: ContentRef | None = None
    schema_version: str = VERSION
    kind: Literal['evidence'] = field(default='evidence', init=False)

    def __post_init__(self) -> None:
        _version(self.schema_version)
        _text(self.run_id, 'run id')
        _ref(self.tool_ref, self.run_id, ('tool_run',))
        if self.parse_ref is not None:
            _ref(self.parse_ref, self.run_id, ('parse',))
        if type(self.evidence) is not EvidenceRecord:
            raise ValueError('invalid evidence audit')


@dataclass(frozen=True)
class StageFailure:
    run_id: str
    category: FailureCategory
    code: str
    message: str
    source: SourceRef | None = None
    completed: tuple[ContentRef, ...] = ()
    causes: tuple[ExceptionCause, ...] = ()
    stage: Literal['stage1', 'stage2', 'stage4', 'stage5', 'run_record_freeze'] = 'stage1'
    schema_version: str = VERSION
    kind: Literal['stage_failure'] = field(default='stage_failure', init=False)

    def __post_init__(self) -> None:
        _version(self.schema_version)
        for name in ('run_id', 'code', 'message'):
            _text(getattr(self, name), name)
        if self.category not in ('read', 'config', 'parse', 'unsupported', 'binding',
                                 'internal', 'interrupted', 'run_record_freeze', 'planning', 'constraint'):
            raise ValueError('invalid failure category')
        if ((self.category == 'planning' and self.stage != 'stage4')
                or (self.category == 'constraint' and self.stage != 'stage5')):
            raise ValueError('failure category does not match the failed stage')
        if self.stage not in ('stage1', 'stage2', 'stage4', 'stage5', 'run_record_freeze'):
            raise ValueError('invalid failure stage')
        if (self.stage == 'run_record_freeze') != (self.category == 'run_record_freeze'):
            raise ValueError('freeze failure stage/category mismatch')
        if self.source is not None and type(self.source) is not SourceRef:
            raise ValueError('invalid failure source')
        kinds = ('tool_run', 'parse', 'evidence') if self.stage in ('stage1', 'stage2') else (
            'tool_run', 'parse', 'evidence', 'planning_audit', 'rule_audit')
        _refs(self, 'completed', self.run_id, kinds)
        _sequence(self, 'causes', ExceptionCause)
        if self.category in ('internal', 'interrupted', 'run_record_freeze') and not self.causes:
            raise ValueError('unexpected failure must preserve exception causes')


@dataclass(frozen=True)
class FinalizeFailureRequest:
    run_id: str
    expected_revision: int
    idempotency_key: str
    failure_ref: ContentRef
    completed: tuple[ContentRef, ...]
    schema_version: str = VERSION
    operation_kind: Literal['finalize_precontext_failure'] = 'finalize_precontext_failure'

    def __post_init__(self) -> None:
        _version(self.schema_version)
        _text(self.run_id, 'run id')
        _text(self.idempotency_key, 'idempotency key')
        _revision(self.expected_revision)
        if self.operation_kind != 'finalize_precontext_failure':
            raise ValueError('invalid finalize operation')
        _ref(self.failure_ref, self.run_id, ('stage_failure',))
        _refs(self, 'completed', self.run_id)


@dataclass(frozen=True)
class InputCheckpoint:
    run_id: str
    revision: int
    tool_ref: ContentRef
    parse_ref: ContentRef | None
    evidence_refs: tuple[ContentRef, ...]
    outcome: Literal['inputs_ready', 'failure']
    failure_ref: ContentRef | None = None
    ready_value: FrozenMap | None = None
    finalize_request: FinalizeFailureRequest | None = None
    schema_version: str = VERSION
    kind: Literal['checkpoint'] = field(default='checkpoint', init=False)

    def __post_init__(self) -> None:
        _version(self.schema_version)
        _text(self.run_id, 'run id')
        _revision(self.revision)
        if self.revision < 1:
            raise ValueError('checkpoint must follow attempt creation')
        _ref(self.tool_ref, self.run_id, ('tool_run',))
        if self.parse_ref is not None:
            _ref(self.parse_ref, self.run_id, ('parse',))
        _refs(self, 'evidence_refs', self.run_id, ('evidence',))
        if self.outcome == 'inputs_ready':
            if self.parse_ref is None or self.ready_value is None or self.failure_ref is not None or self.finalize_request is not None:
                raise ValueError('invalid inputs-ready checkpoint')
            object.__setattr__(self, 'ready_value', freeze_map(self.ready_value))
        elif self.outcome == 'failure':
            if self.ready_value is not None or self.failure_ref is None or type(self.finalize_request) is not FinalizeFailureRequest:
                raise ValueError('invalid failure checkpoint')
            _ref(self.failure_ref, self.run_id, ('stage_failure',))
            if (self.finalize_request.run_id != self.run_id or self.finalize_request.failure_ref != self.failure_ref
                    or self.finalize_request.expected_revision != self.revision
                    or self.finalize_request.completed != self.completed):
                raise ValueError('checkpoint/finalize request mismatch')
        else:
            raise ValueError('invalid checkpoint discriminator')

    @property
    def completed(self) -> tuple[ContentRef, ...]:
        return (self.tool_ref,) + (() if self.parse_ref is None else (self.parse_ref,)) + self.evidence_refs

    @property
    def ref(self) -> ContentRef:
        from .publication_codec import content_ref
        return content_ref(self)


@dataclass(frozen=True)
class RunRecord:
    run_id: str
    failure_ref: ContentRef
    completed: tuple[ContentRef, ...]
    status: Literal['precontext_failure'] = 'precontext_failure'
    schema_version: str = VERSION
    kind: Literal['run_record'] = field(default='run_record', init=False)

    def __post_init__(self) -> None:
        _version(self.schema_version)
        _text(self.run_id, 'run id')
        if self.status != 'precontext_failure':
            raise ValueError('unsupported RunRecord variant')
        _ref(self.failure_ref, self.run_id, ('stage_failure',))
        _refs(self, 'completed', self.run_id)


@dataclass(frozen=True)
class WithRunRecordClosure:
    run_id: str
    run_record_ref: ContentRef
    failure_ref: ContentRef
    completed: tuple[ContentRef, ...]
    closure_kind: Literal['with_run_record'] = 'with_run_record'
    schema_version: str = VERSION
    kind: Literal['closure'] = field(default='closure', init=False)

    def __post_init__(self) -> None:
        _version(self.schema_version)
        _text(self.run_id, 'run id')
        if self.closure_kind != 'with_run_record':
            raise ValueError('invalid closure discriminator')
        _ref(self.run_record_ref, self.run_id, ('run_record',))
        _ref(self.failure_ref, self.run_id, ('stage_failure',))
        _refs(self, 'completed', self.run_id)


@dataclass(frozen=True)
class RunRecordFreezeFailureClosure:
    run_id: str
    failure_ref: ContentRef
    freeze_failure_ref: ContentRef
    completed: tuple[ContentRef, ...]
    closure_kind: Literal['run_record_freeze_failure'] = 'run_record_freeze_failure'
    schema_version: str = VERSION
    kind: Literal['closure'] = field(default='closure', init=False)

    def __post_init__(self) -> None:
        _version(self.schema_version)
        _text(self.run_id, 'run id')
        if self.closure_kind != 'run_record_freeze_failure':
            raise ValueError('invalid freeze closure discriminator')
        _ref(self.failure_ref, self.run_id, ('stage_failure',))
        _ref(self.freeze_failure_ref, self.run_id, ('stage_failure',))
        _refs(self, 'completed', self.run_id)
        if self.failure_ref == self.freeze_failure_ref:
            raise ValueError('freeze failure must retain the separate original failure')


@dataclass(frozen=True)
class PipelineResult:
    run_id: str
    closure_ref: ContentRef
    lifecycle_status: Literal['terminal'] = 'terminal'
    deployment_disposition: Literal['reject', 'requires_review'] = 'reject'
    schema_version: str = VERSION
    kind: Literal['pipeline_result'] = field(default='pipeline_result', init=False)

    def __post_init__(self) -> None:
        _version(self.schema_version)
        _text(self.run_id, 'run id')
        _ref(self.closure_ref, self.run_id, ('closure',))
        if self.lifecycle_status != 'terminal' or self.deployment_disposition != 'reject':
            raise ValueError('pre-context publication can only terminalize as reject')

    @property
    def ref(self) -> ContentRef:
        from .publication_codec import content_ref
        return content_ref(self)


@dataclass(frozen=True)
class InputsReady:
    run_id: str
    attempt: RunAttempt
    checkpoint_ref: ContentRef
    tool_ref: ContentRef
    parse_ref: ContentRef
    evidence_refs: tuple[ContentRef, ...]
    value: FrozenMap
    status: Literal['inputs_ready'] = 'inputs_ready'
    schema_version: str = VERSION

    def __post_init__(self) -> None:
        _version(self.schema_version)
        _text(self.run_id, 'run id')
        if type(self.attempt) is not RunAttempt or self.attempt.run_id != self.run_id or self.attempt.phase != 'unsealed':
            raise ValueError('inputs-ready requires the same unsealed attempt')
        if self.status != 'inputs_ready':
            raise ValueError('invalid handoff discriminator')
        _ref(self.checkpoint_ref, self.run_id, ('checkpoint',))
        if self.attempt.checkpoint_ref != self.checkpoint_ref:
            raise ValueError('handoff checkpoint differs from attempt')
        _ref(self.tool_ref, self.run_id, ('tool_run',))
        _ref(self.parse_ref, self.run_id, ('parse',))
        _refs(self, 'evidence_refs', self.run_id, ('evidence',))
        object.__setattr__(self, 'value', freeze_map(self.value))


@dataclass(frozen=True)
class PublicationUnavailable:
    run_id: str
    operation: str
    message: str
    causes: tuple[ExceptionCause, ...] = ()
    attempt: RunAttempt | None = None
    completed: tuple[ContentRef, ...] = ()
    pending_tool: ToolRunResult | None = None
    pending_parse: ParseResult | None = None
    pending_evidence: tuple[EvidenceRecord, ...] = ()
    pending_failure: StageFailure | None = None
    pending_sources: tuple[SourceFile, ...] = ()
    pending_events: tuple[AcquisitionEvent, ...] = ()
    status: Literal['publication_unavailable'] = 'publication_unavailable'
    schema_version: str = VERSION

    def __post_init__(self) -> None:
        _version(self.schema_version)
        for name in ('run_id', 'operation', 'message'):
            _text(getattr(self, name), name)
        if self.status != 'publication_unavailable':
            raise ValueError('invalid publication diagnostic discriminator')
        if self.attempt is not None and (type(self.attempt) is not RunAttempt or self.attempt.run_id != self.run_id):
            raise ValueError('diagnostic attempt/run mismatch')
        _sequence(self, 'causes', ExceptionCause)
        _refs(self, 'completed', self.run_id)
        if self.pending_tool is not None and (type(self.pending_tool) is not ToolRunResult or self.pending_tool.run_id != self.run_id):
            raise ValueError('pending acquisition/run mismatch')
        if self.pending_parse is not None and type(self.pending_parse) is not ParseResult:
            raise ValueError('invalid pending parse')
        _sequence(self, 'pending_evidence', EvidenceRecord)
        # These are best-effort facts, not a ToolRunResult. In particular, a
        # malformed/duplicate acquisition sequence can still be diagnosed when
        # the stronger ToolRunResult invariants prevent its construction.
        _sequence(self, 'pending_sources', SourceFile)
        _sequence(self, 'pending_events', AcquisitionEvent)
        if self.pending_failure is not None and (type(self.pending_failure) is not StageFailure or self.pending_failure.run_id != self.run_id):
            raise ValueError('pending failure/run mismatch')


BASELINE_VERSION = 'layauto-baseline/1'
SNAPSHOT_VERSION = 'layauto-baseline-snapshot/2'


@dataclass(frozen=True, slots=True)
class Stage2Request:
    """A deterministic publication recipe that the caller can retain across response loss."""
    run_id: str
    lineage_id: str
    expected_revision: int
    expected_state_head: str | None
    checkpoint_ref: ContentRef
    idempotency_key: str
    fragment_budget: int
    schema_version: str = BASELINE_VERSION

    def __post_init__(self) -> None:
        _text(self.run_id, 'run id')
        _text(self.lineage_id, 'lineage')
        _text(self.idempotency_key, 'idempotency key')
        _revision(self.expected_revision)
        _revision(self.fragment_budget)
        _ref(self.checkpoint_ref, self.run_id, ('checkpoint',))
        if self.expected_state_head is not None:
            _text(self.expected_state_head, 'expected state head')
        if self.schema_version != BASELINE_VERSION:
            raise ValueError('unsupported Stage 2 publication recipe')

    @classmethod
    def from_ready(cls, ready: InputsReady, *, idempotency_key: str, fragment_budget: int) -> Stage2Request:
        attempt = ready.attempt
        return cls(ready.run_id, attempt.request.lineage_id, attempt.revision,
                   attempt.request.expected_state_head, ready.checkpoint_ref, idempotency_key, fragment_budget)

    @property
    def operation(self) -> str:
        return 'initialize' if self.expected_state_head is None else 'seal_context'


EXTERNAL_BODY_ISSUES_VERSION = 1
EXTERNAL_BODY_CHECKS = frozenset((
    'external_tap_unique_match',
    'external_tap_enclosure',
    'external_object_type',
    'external_boundary_continuation',
    'external_continuation_unique_match',
    'external_association_tap_match',
    'external_rail_claim',
))
EXTERNAL_CHECK_CODES: dict[str, str] = {
    'external_tap_unique_match': 'BodyUniqueMatchFailure',
    'external_tap_enclosure': 'BodyTapEnclosureFailure',
    'external_object_type': 'BodyTypeMismatch',
    'external_boundary_continuation': 'BodyContinuationMismatch',
    'external_continuation_unique_match': 'BodyUniqueMatchFailure',
    'external_association_tap_match': 'BodyUniqueMatchFailure',
    'external_rail_claim': 'BodyTargetRailMismatch',
}
EXTERNAL_ISSUE_FIELDS = frozenset((
    'ordinal', 'check', 'category', 'code', 'message', 'source',
    'object_ids', 'device_ids', 'association_indices', 'tap_id',
    'path_objects', 'cause_ordinals',
))
_BASE_CHECK_KEYS = frozenset(('comparator', 'frame_rule', 'lifecycle_operator'))
_SOURCE_REF_KEYS = frozenset(('uri', 'sha256', 'field', 'line', 'column', 'byte_offset', 'record_index'))


class SnapshotDiagnosticError(ValueError):
    """Raised when frozen external body diagnostics fail structural or capture completeness checks."""


def _validate_external_issue_source(source: object) -> SourceRef:
    if type(source) is not FrozenMap or set(source) != _SOURCE_REF_KEYS:
        raise SnapshotDiagnosticError('external body issue requires a complete SourceRef map')
    uri, sha256, field_ptr = source['uri'], source['sha256'], source['field']
    if type(uri) is not str or not uri:
        raise SnapshotDiagnosticError('external body issue source requires native URI')
    if type(sha256) is not str or re.fullmatch('[0-9a-f]{64}', sha256) is None:
        raise SnapshotDiagnosticError('external body issue source requires captured SHA-256')
    if type(field_ptr) is not str or not field_ptr.startswith('/'):
        raise SnapshotDiagnosticError('external body issue source requires a JSON pointer field')
    positions: list[int | None] = []
    for pos_key in ('line', 'column', 'byte_offset', 'record_index'):
        pos_val = source[pos_key]
        if pos_val is not None and (type(pos_val) is not int or pos_val < 0):
            raise SnapshotDiagnosticError(f'invalid external body issue source {pos_key}')
        positions.append(pos_val)
    return SourceRef(uri, sha256, field_ptr, positions[0], positions[1], positions[2], positions[3])


def validate_external_body_issues_structure(checks: object, *, require_base_keys: bool = False) -> tuple[FrozenMap, ...]:
    """Validate optional version-1 checks.external_body_issues without inferring capture completeness."""
    if type(checks) is not FrozenMap:
        raise SnapshotDiagnosticError('snapshot checks requires a FrozenMap')
    keys = set(checks)
    if require_base_keys and keys not in (_BASE_CHECK_KEYS, _BASE_CHECK_KEYS | {'external_body_issues'}):
        raise SnapshotDiagnosticError('snapshot checks has missing or unexpected keys')
    if 'external_body_issues' not in checks:
        return ()
    block = checks['external_body_issues']
    if type(block) is not FrozenMap or set(block) != {'schema_version', 'items'}:
        raise SnapshotDiagnosticError('checks.external_body_issues has invalid container fields')
    if type(block['schema_version']) is not int or block['schema_version'] != EXTERNAL_BODY_ISSUES_VERSION:
        raise SnapshotDiagnosticError('unsupported checks.external_body_issues schema_version')
    items = block['items']
    if type(items) is not tuple or not items:
        raise SnapshotDiagnosticError('checks.external_body_issues requires a nonempty tuple of items')
    n = len(items)
    entries: list[FrozenMap] = []
    for idx, entry in enumerate(items):
        if type(entry) is not FrozenMap or set(entry) != EXTERNAL_ISSUE_FIELDS:
            raise SnapshotDiagnosticError('external body issue entry has missing or unknown fields')
        if type(entry['ordinal']) is not int or entry['ordinal'] != idx:
            raise SnapshotDiagnosticError('external body issue ordinals must be contiguous evaluation indices')
        check = entry['check']
        if type(check) is not str or check not in EXTERNAL_BODY_CHECKS:
            raise SnapshotDiagnosticError('unknown external body issue check category')
        if type(entry['category']) is not str or entry['category'] != 'binding':
            raise SnapshotDiagnosticError('external body issue category must be binding')
        if type(entry['code']) is not str or entry['code'] != EXTERNAL_CHECK_CODES[check]:
            raise SnapshotDiagnosticError('external body issue code disagrees with its producer check')
        if type(entry['message']) is not str or not entry['message']:
            raise SnapshotDiagnosticError('external body issue message must be nonempty text')
        _validate_external_issue_source(entry['source'])
        object_ids = entry['object_ids']
        if (type(object_ids) is not tuple or not object_ids
                or any(type(obj) is not str or not obj for obj in object_ids)
                or len(set(object_ids)) != len(object_ids)):
            raise SnapshotDiagnosticError('external body issue requires unique nonempty object_ids')
        device_ids = entry['device_ids']
        if (type(device_ids) is not tuple
                or any(type(dev) is not str or not dev for dev in device_ids)
                or len(set(device_ids)) != len(device_ids)):
            raise SnapshotDiagnosticError('external body issue device_ids must be unique strings')
        assoc_indices = entry['association_indices']
        if (type(assoc_indices) is not tuple
                or any(type(i) is not int or i < 0 for i in assoc_indices)
                or len(set(assoc_indices)) != len(assoc_indices)
                or len(assoc_indices) != len(device_ids)):
            raise SnapshotDiagnosticError('external body issue association_indices must align with device_ids')
        tap_id = entry['tap_id']
        if tap_id is not None and (type(tap_id) is not str or not tap_id):
            raise SnapshotDiagnosticError('external body issue tap_id must be None or nonempty string')
        path_objects = entry['path_objects']
        if path_objects is not None and (
                type(path_objects) is not tuple or len(path_objects) != 5
                or any(type(obj) is not str or not obj for obj in path_objects)):
            raise SnapshotDiagnosticError('external body issue path_objects must be None or five path object IDs')
        if check in ('external_tap_unique_match', 'external_tap_enclosure'):
            if tap_id is None or object_ids[0] != tap_id or path_objects is not None:
                raise SnapshotDiagnosticError('external tap issue must identify its tap object')
        else:
            if len(device_ids) != 1 or path_objects is None or tap_id is None:
                raise SnapshotDiagnosticError('association-scoped external issue requires one device and path_objects')
        causes = entry['cause_ordinals']
        if (type(causes) is not tuple
                or any(type(c) is not int or c < 0 or c >= n or c == idx for c in causes)
                or len(set(causes)) != len(causes)):
            raise SnapshotDiagnosticError('external body issue cause_ordinals must reference distinct in-range entries')
        entries.append(entry)

    # Verify causal links point to related objects/associations in this capture and form a DAG.
    visit_state = [0] * n

    def visit(node: int) -> None:
        visit_state[node] = 1
        current = entries[node]
        current_assocs = set(cast(tuple[int, ...], current['association_indices']))
        for target in cast(tuple[int, ...], current['cause_ordinals']):
            if visit_state[target] == 1:
                raise SnapshotDiagnosticError('external body issue cause_ordinals contain a cycle')
            cause_entry = entries[target]
            related = (
                (current['tap_id'] is not None and current['tap_id'] == cause_entry['tap_id'])
                or bool(current_assocs & set(cast(tuple[int, ...], cause_entry['association_indices'])))
            )
            if not related:
                raise SnapshotDiagnosticError('external body issue cause_ordinals must reference related capture objects')
            if visit_state[target] == 0:
                visit(target)
        visit_state[node] = 2

    for index in range(n):
        if visit_state[index] == 0:
            visit(index)
    return tuple(entries)


def order_external_body_issues(items: tuple[FrozenMap, ...],
                               selected_ordinals: tuple[int, ...] | None = None) -> tuple[FrozenMap, ...]:
    """Place direct causes before derived consequences while preserving unrelated evaluation order."""
    import heapq

    if not items:
        return ()
    selected = set(range(len(items))) if selected_ordinals is None else set(selected_ordinals)
    if not selected:
        return ()
    dependents: dict[int, list[int]] = {idx: [] for idx in selected}
    in_degree: dict[int, int] = {}
    for idx in selected:
        raw_causes = items[idx]['cause_ordinals']
        if type(raw_causes) is not tuple or any(type(c) is not int for c in raw_causes):
            raise SnapshotDiagnosticError('external body issue cause_ordinals must be an integer tuple')
        causes = [c for c in cast(tuple[int, ...], raw_causes) if c in selected]
        in_degree[idx] = len(causes)
        for cause in causes:
            dependents[cause].append(idx)
    ready = [idx for idx, deg in in_degree.items() if deg == 0]
    heapq.heapify(ready)
    ordered: list[FrozenMap] = []
    while ready:
        current = heapq.heappop(ready)
        ordered.append(items[current])
        for dep in dependents[current]:
            in_degree[dep] -= 1
            if in_degree[dep] == 0:
                heapq.heappush(ready, dep)
    if len(ordered) != len(selected):
        raise SnapshotDiagnosticError('external body issue cause_ordinals contain a cycle')
    return tuple(ordered)


@dataclass(frozen=True, slots=True)
class BaselineSnapshot:
    run_id: str
    checkpoint_ref: ContentRef
    binding: FrozenMap
    state: FrozenMap
    version: int = 0
    schema_version: str = SNAPSHOT_VERSION
    kind: Literal['snapshot'] = field(default='snapshot', init=False)

    def __post_init__(self) -> None:
        _ref(self.checkpoint_ref, self.run_id, ('checkpoint',))
        if (self.schema_version not in (BASELINE_VERSION, SNAPSHOT_VERSION)
                or type(self.version) is not int or self.version != 0):
            raise ValueError('unsupported initial snapshot version')
        if type(self.binding) is not FrozenMap or set(self.binding) != {
                'sources', 'normalized_caches', 'evidence', 'value_digest', 'capability'}:
            raise ValueError('invalid snapshot binding')
        if type(self.state) is not FrozenMap or set(self.state) != {
                'current', 'semantic_assurance', 'geometry', 'coordinates', 'layers', 'occupancy',
                'connectivity', 'annotation', 'terminals', 'channels', 'body', 'body_sources', 'checks'}:
            raise ValueError('incomplete baseline state')
        if type(self.state['checks']) is FrozenMap and 'external_body_issues' in self.state['checks']:
            validate_external_body_issues_structure(self.state['checks'])


@dataclass(frozen=True, slots=True)
class BaselineTarget:
    run_id: str
    checkpoint_ref: ContentRef
    circuit: FrozenMap
    differences: tuple[FrozenMap, ...]
    schema_version: str = BASELINE_VERSION
    kind: Literal['target_intent'] = field(default='target_intent', init=False)

    def __post_init__(self) -> None:
        _ref(self.checkpoint_ref, self.run_id, ('checkpoint',))
        if self.schema_version != BASELINE_VERSION or type(self.circuit) is not FrozenMap:
            raise ValueError('invalid baseline target')
        _sequence(self, 'differences', FrozenMap)


@dataclass(frozen=True, slots=True)
class InitializationEvent:
    run_id: str
    lineage_id: str
    checkpoint_ref: ContentRef
    snapshot_ref: ContentRef
    schema_version: str = BASELINE_VERSION
    kind: Literal['initialization_event'] = field(default='initialization_event', init=False)

    def __post_init__(self) -> None:
        _text(self.lineage_id, 'lineage')
        _ref(self.snapshot_ref, self.run_id, ('snapshot',))
        _ref(self.checkpoint_ref, self.run_id, ('checkpoint',))
        if self.schema_version != BASELINE_VERSION:
            raise ValueError('unsupported initialization event')


@dataclass(frozen=True, slots=True)
class StateHead:
    run_id: str
    lineage_id: str
    snapshot_ref: ContentRef
    event_ref: ContentRef
    target_ref: ContentRef
    version: int = 0
    eco_commits: tuple[ContentRef, ...] = ()
    schema_version: str = BASELINE_VERSION
    kind: Literal['state_head'] = field(default='state_head', init=False)

    def __post_init__(self) -> None:
        _text(self.lineage_id, 'lineage')
        _ref(self.snapshot_ref, self.run_id, ('snapshot',))
        _ref(self.event_ref, self.run_id, ('initialization_event',))
        _ref(self.target_ref, self.run_id, ('target_intent',))
        if (self.schema_version != BASELINE_VERSION or type(self.version) is not int
                or self.version != 0 or type(self.eco_commits) is not tuple or self.eco_commits):
            raise ValueError('a baseline head requires version zero and an empty ECO chain')


@dataclass(frozen=True, slots=True)
class SealedContext:
    run_id: str
    checkpoint_ref: ContentRef
    head_ref: ContentRef
    target_ref: ContentRef
    binding_digest: str
    schema_version: str = BASELINE_VERSION
    kind: Literal['sealed_context'] = field(default='sealed_context', init=False)

    def __post_init__(self) -> None:
        _ref(self.checkpoint_ref, self.run_id, ('checkpoint',))
        if type(self.head_ref) is not ContentRef or self.head_ref.kind != 'state_head':
            raise ValueError('sealed context requires a state head')
        _ref(self.target_ref, self.head_ref.run_id, ('target_intent',))
        _sha(self.binding_digest)
        if self.schema_version != BASELINE_VERSION:
            raise ValueError('unsupported sealed context')


# Only the initialization transaction issues prepared material. It is never decoded
# from an external wire or retained as a second state owner.
_PREPARED = object()


@dataclass(frozen=True, slots=True)
class PreparedBaseline:
    _issuer: InitVar[object]
    repository_scope: object
    request: Stage2Request
    snapshot: BaselineSnapshot
    target: BaselineTarget

    def __post_init__(self, _issuer: object) -> None:
        if _issuer is not _PREPARED:
            raise ValueError('baseline requires a checked initialization transaction')
        if (self.request.operation != 'initialize' or self.snapshot.checkpoint_ref != self.request.checkpoint_ref
                or self.target.checkpoint_ref != self.request.checkpoint_ref):
            raise ValueError('prepared baseline mixes checkpoint references')

    @classmethod
    def _checked(cls, scope: object, request: Stage2Request, snapshot: BaselineSnapshot,
                 target: BaselineTarget) -> PreparedBaseline:
        return cls(_PREPARED, scope, request, snapshot, target)


@dataclass(frozen=True, slots=True)
class Stage5Request:
    run_id: str
    lineage_id: str
    expected_revision: int
    context_ref: ContentRef
    expected_head_ref: ContentRef
    idempotency_key: str
    schema_version: str = STAGE5_VERSION

    def __post_init__(self) -> None:
        for name in ('run_id', 'lineage_id', 'idempotency_key'):
            _text(getattr(self, name), name)
        _revision(self.expected_revision)
        _ref(self.context_ref, self.run_id, ('sealed_context',))
        if type(self.expected_head_ref) is not ContentRef or self.expected_head_ref.kind != 'state_head':
            raise ValueError('Stage 5 requires the observed head')
        if self.schema_version != STAGE5_VERSION:
            raise ValueError('unsupported Stage 5 request')

    @classmethod
    def from_sealed(cls, attempt: RunAttempt, context: SealedContext, *, idempotency_key: str) -> Stage5Request:
        from .publication_codec import content_ref
        if (attempt.phase != 'sealed_open' or attempt.context_ref is None
                or content_ref(context) != attempt.context_ref or context.checkpoint_ref != attempt.checkpoint_ref):
            raise ValueError('request requires the context sealed by this attempt')
        return cls(attempt.run_id, attempt.request.lineage_id, attempt.revision,
                   attempt.context_ref, context.head_ref, idempotency_key)

    @property
    def operation(self) -> str:
        return 'close_stage5'


@dataclass(frozen=True, slots=True)
class AuditBinding:
    """The checking run can reuse an older run's head, target and snapshot."""
    context_ref: ContentRef
    target_ref: ContentRef
    head_ref: ContentRef
    snapshot_ref: ContentRef

    def __post_init__(self) -> None:
        if type(self.context_ref) is not ContentRef or self.context_ref.kind != 'sealed_context':
            raise ValueError('expected the checking context')
        if type(self.head_ref) is not ContentRef or self.head_ref.kind != 'state_head':
            raise ValueError('expected the observed head')
        _ref(self.target_ref, self.head_ref.run_id, ('target_intent',))
        _ref(self.snapshot_ref, self.head_ref.run_id, ('snapshot',))

    @property
    def run_id(self) -> str:
        return self.context_ref.run_id


@dataclass(frozen=True, slots=True)
class AuditIssue:
    code: str
    message: str
    sources: tuple[SourceRef, ...]
    causes: tuple[ExceptionCause, ...] = ()

    def __post_init__(self) -> None:
        _text(self.code, 'issue code')
        _text(self.message, 'issue message')
        _sequence(self, 'sources', SourceRef)
        _sequence(self, 'causes', ExceptionCause)
        if not self.sources:
            raise ValueError('a planning or rule issue requires a source')


@dataclass(frozen=True, slots=True)
class PlanningAudit:
    binding: AuditBinding
    observations: tuple[FrozenMap, ...]
    issues: tuple[AuditIssue, ...]
    schema_version: str = STAGE5_VERSION
    kind: Literal['planning_audit'] = field(default='planning_audit', init=False)

    def __post_init__(self) -> None:
        if self.schema_version != STAGE5_VERSION or type(self.binding) is not AuditBinding:
            raise ValueError('invalid planning audit binding/version')
        _sequence(self, 'observations', FrozenMap)
        _sequence(self, 'issues', AuditIssue)
        if not self.observations and not self.issues:
            raise ValueError('a planning audit requires evidence or a diagnosed failure')

    @property
    def run_id(self) -> str:
        return self.binding.run_id


@dataclass(frozen=True, slots=True)
class RuleAudit:
    binding: AuditBinding
    checks: tuple[FrozenMap, ...]
    issues: tuple[AuditIssue, ...]
    schema_version: str = STAGE5_VERSION
    kind: Literal['rule_audit'] = field(default='rule_audit', init=False)

    def __post_init__(self) -> None:
        if self.schema_version != STAGE5_VERSION or type(self.binding) is not AuditBinding:
            raise ValueError('invalid rule audit binding/version')
        _sequence(self, 'checks', FrozenMap)
        _sequence(self, 'issues', AuditIssue)
        for row in self.checks:
            _text(row.get('id'), 'rule id')
            if row.get('status') not in ('pass', 'violation', 'pending', 'indeterminate', 'error'):
                raise ValueError('invalid rule check status')
        if not self.issues and (not self.checks or any(row.get('status') != 'pass' for row in self.checks)):
            raise ValueError('unproven rule checks require a diagnosed failure')

    @property
    def run_id(self) -> str:
        return self.binding.run_id


@dataclass(frozen=True, slots=True)
class PreparedStage5:
    """A checked process-local receipt, issued only by the Stage 4/5 pipeline."""
    _issuer: InitVar[object]
    repository_scope: object
    request: Stage5Request
    planning: PlanningAudit
    rules: RuleAudit | None

    def __post_init__(self, _issuer: object) -> None:
        if _issuer is not _PREPARED:
            raise ValueError('Stage 5 requires a checked decision from the pipeline')
        if (type(self.request) is not Stage5Request or type(self.planning) is not PlanningAudit
                or self.request.context_ref != self.planning.binding.context_ref
                or self.request.expected_head_ref != self.planning.binding.head_ref):
            raise ValueError('planning audit and request must address the same sealed version')
        if (self.rules is None) != bool(self.planning.issues):
            raise ValueError('Stage 5 rule audit requires successful planning')
        if self.rules is not None and (type(self.rules) is not RuleAudit or self.rules.binding != self.planning.binding):
            raise ValueError('rule audit must refer to the planning version')

    @classmethod
    def _checked(cls, scope: object, request: Stage5Request, planning: PlanningAudit,
                 rules: RuleAudit | None) -> PreparedStage5:
        return cls(_PREPARED, scope, request, planning, rules)


@dataclass(frozen=True, slots=True)
class Stage5RunRecord:
    run_id: str
    binding: AuditBinding
    planning_ref: ContentRef
    rule_ref: ContentRef | None
    failure_ref: ContentRef | None
    status: Literal['no_change', 'sealed_no_publication']
    head_status_at_finalization: Literal['current', 'superseded']
    ordered_commit_ids: tuple[ContentRef, ...] = ()
    schema_version: str = STAGE5_VERSION
    kind: Literal['run_record'] = field(default='run_record', init=False)

    def __post_init__(self) -> None:
        if (self.schema_version != STAGE5_VERSION or type(self.binding) is not AuditBinding
                or self.run_id != self.binding.run_id):
            raise ValueError('Stage 5 RunRecord requires its checking run and version')
        if type(self.ordered_commit_ids) is not tuple or self.ordered_commit_ids:
            raise ValueError('whole-intent close without publication requires an empty ECO chain')
        _ref(self.planning_ref, self.run_id, ('planning_audit',))
        if self.rule_ref is not None:
            _ref(self.rule_ref, self.run_id, ('rule_audit',))
        if self.failure_ref is not None:
            _ref(self.failure_ref, self.run_id, ('stage_failure',))
        if self.head_status_at_finalization not in ('current', 'superseded'):
            raise ValueError('invalid observation of the live head')
        if self.status == 'no_change':
            if self.failure_ref is not None or self.rule_ref is None or self.head_status_at_finalization != 'current':
                raise ValueError('no_change requires rule evidence on the current head')
        elif self.status != 'sealed_no_publication' or self.failure_ref is None:
            raise ValueError('a failed Stage 4/5 run requires its StageFailure')

    @property
    def final_snapshot_ref(self) -> ContentRef:
        return self.binding.snapshot_ref


@dataclass(frozen=True, slots=True)
class Stage5RecordClosure:
    run_id: str
    run_record_ref: ContentRef
    closure_kind: Literal['with_run_record'] = 'with_run_record'
    schema_version: str = STAGE5_VERSION
    kind: Literal['closure'] = field(default='closure', init=False)

    def __post_init__(self) -> None:
        if self.schema_version != STAGE5_VERSION or self.closure_kind != 'with_run_record':
            raise ValueError('invalid Stage 5 record closure')
        _ref(self.run_record_ref, self.run_id, ('run_record',))


@dataclass(frozen=True, slots=True)
class Stage5FreezeFailureClosure:
    run_id: str
    freeze_failure_ref: ContentRef
    completed: tuple[ContentRef, ...]
    original_failure_ref: ContentRef | None
    closure_kind: Literal['run_record_freeze_failure'] = 'run_record_freeze_failure'
    schema_version: str = STAGE5_VERSION
    kind: Literal['closure'] = field(default='closure', init=False)

    def __post_init__(self) -> None:
        if self.schema_version != STAGE5_VERSION or self.closure_kind != 'run_record_freeze_failure':
            raise ValueError('invalid Stage 5 freeze-failure closure')
        _ref(self.freeze_failure_ref, self.run_id, ('stage_failure',))
        _refs(self, 'completed', self.run_id, ('planning_audit', 'rule_audit'))
        if tuple(ref.kind for ref in self.completed) not in (('planning_audit',), ('planning_audit', 'rule_audit')):
            raise ValueError('freeze failure must retain the completed Stage 4/5 audits')
        if self.original_failure_ref is not None:
            _ref(self.original_failure_ref, self.run_id, ('stage_failure',))
            if self.original_failure_ref == self.freeze_failure_ref:
                raise ValueError('freeze failure must retain the separate original failure')


@dataclass(frozen=True, slots=True)
class CoreExportFailure:
    """Observed W028 failure on a closed run, frozen before terminal publication."""
    run_id: str
    closure_ref: ContentRef
    run_record_ref: ContentRef
    final_snapshot_ref: ContentRef
    code: str
    location: str
    reason: str
    stage: Literal['6.export'] = field(default='6.export', init=False)
    category: Literal['export'] = field(default='export', init=False)
    kind: Literal['stage_failure'] = field(default='stage_failure', init=False)

    def __post_init__(self) -> None:
        _ref(self.closure_ref, self.run_id, ('closure',))
        _ref(self.run_record_ref, self.run_id, ('run_record',))
        if self.final_snapshot_ref.kind != 'snapshot':
            raise ValueError('export failure requires the closed snapshot')
        if not all(type(v) is str and v for v in (self.code, self.location, self.reason)):
            raise ValueError('export failure requires its code, location and reason')


@dataclass(frozen=True, slots=True)
class FinalizePipelineRequest:
    """An exact, replayable request. Stage 6 inputs retain their original wire bytes."""
    run_id: str
    lineage_id: str
    expected_revision: int
    closure_ref: ContentRef
    idempotency_key: str
    manifest_bytes: bytes | None = None
    validation_bytes: bytes | None = None
    reporting_bytes: bytes | None = None
    export_failure: CoreExportFailure | None = None

    def __post_init__(self) -> None:
        for name in ('run_id', 'lineage_id', 'idempotency_key'):
            _text(getattr(self, name), name)
        _revision(self.expected_revision)
        _ref(self.closure_ref, self.run_id, ('closure',))
        receipts = (self.manifest_bytes, self.validation_bytes, self.reporting_bytes)
        if any(raw is not None for raw in receipts) and (
                not all(type(raw) is bytes for raw in receipts) or self.export_failure is not None):
            raise ValueError('finalization requires all three frozen receipts or an earlier failure')
        if self.export_failure is not None and type(self.export_failure) is not CoreExportFailure:
            raise ValueError('expected a frozen core export failure')

    @classmethod
    def from_closed(cls, attempt: RunAttempt, *, idempotency_key: str, manifest: ArtifactManifest | None = None,
                    validation: ValidationResult | None = None, reporting: ReportingResult | None = None,
                    export_error: ExportError | None = None) -> FinalizePipelineRequest:
        if attempt.phase != 'stage5_closed' or attempt.closure_ref is None:
            raise ValueError('finalization request requires a Stage 5 closed attempt')
        failure = None
        if export_error is not None:
            if (export_error.closure_ref is None or export_error.run_record_ref is None
                    or export_error.final_snapshot_ref is None or export_error.stage_failure_ref is not None):
                raise ValueError('core export failure must identify the closed record and snapshot')
            failure = CoreExportFailure(export_error.run_record_ref.run_id, export_error.closure_ref,
                                        export_error.run_record_ref, export_error.final_snapshot_ref,
                                        export_error.code, export_error.location, export_error.reason)
        return cls(attempt.run_id, attempt.request.lineage_id, attempt.revision, attempt.closure_ref, idempotency_key,
                   manifest.to_bytes() if manifest is not None else None,
                   validation.to_bytes() if validation is not None else None,
                   reporting.to_bytes() if reporting is not None else None, failure)

    @property
    def digest(self) -> str:
        from .publication_codec import record_digest
        return record_digest(self)


@dataclass(frozen=True, kw_only=True)
class Stage6PipelineResult(PipelineResult):
    """The run pointer and immutable receipts selected by one terminal switch."""
    lineage_id: str
    head_status_at_finalization: Literal['current', 'superseded']
    final_snapshot_ref: ContentRef
    run_record_ref: ContentRef | None
    manifest_ref: ContentRef | None = None
    validation_ref: ContentRef | None = None
    reporting_ref: ContentRef | None = None
    failure_refs: tuple[ContentRef, ...] = ()
    policy_ref: SourceRef | None = None
    ordered_commit_ids: tuple[ContentRef, ...] = ()
    durability_profile: Literal['process_local'] = 'process_local'
    schema_version: str = STAGE6_VERSION

    def __post_init__(self) -> None:
        _text(self.run_id, 'run id')
        _text(self.lineage_id, 'lineage id')
        _ref(self.closure_ref, self.run_id, ('closure',))
        if (self.schema_version != STAGE6_VERSION or self.lifecycle_status != 'terminal'
                or self.durability_profile != 'process_local' or self.ordered_commit_ids != ()
                or self.head_status_at_finalization not in ('current', 'superseded')
                or self.final_snapshot_ref.kind != 'snapshot'):
            raise ValueError('invalid Stage 6 terminal identity')
        if self.run_record_ref is not None:
            _ref(self.run_record_ref, self.run_id, ('run_record',))
        _refs(self, 'failure_refs', self.run_id, ('stage_failure',))
        expected = 'reject' if self.failure_refs else 'requires_review'
        if self.deployment_disposition != expected:
            raise ValueError('terminal disposition differs from the frozen failures')
        receipts = (self.manifest_ref, self.validation_ref, self.reporting_ref)
        if any(ref is not None for ref in receipts) or not self.failure_refs:
            if self.run_record_ref is None or type(self.policy_ref) is not SourceRef or not self.policy_ref.sha256:
                raise ValueError('Stage 6 receipts require the closed RunRecord and validation policy')
            for ref, kind in zip(receipts, ('manifest', 'validation', 'reporting'), strict=True):
                if ref is None:
                    raise ValueError(f'missing terminal {kind} receipt')
                _ref(ref, self.run_id, (kind,))


Stage5Closure: TypeAlias = WithRunRecordClosure | RunRecordFreezeFailureClosure | Stage5RecordClosure | Stage5FreezeFailureClosure
Content: TypeAlias = Union[RunRequest | RunAttempt | ToolRunResult | ParseAudit | EvidenceAudit | StageFailure | InputCheckpoint | RunRecord | Stage5Closure | PipelineResult | BaselineSnapshot | BaselineTarget | InitializationEvent | StateHead | SealedContext | PlanningAudit | RuleAudit | Stage5RunRecord | CoreExportFailure,
                           'ArtifactManifest', 'ValidationResult', 'ReportingResult', 'ValidationFailure', 'ReportingFailure']
WireRecord: TypeAlias = Content | Selection | ContentRef | ExceptionCause | AcquisitionEvent | FinalizeFailureRequest | InputsReady | PublicationUnavailable | SourceFile | SourceRef | EvidenceRecord | EvidenceIssue | ParseResult | Stage2Request | Stage5Request | AuditBinding | AuditIssue | FinalizePipelineRequest
