"""Explicit, closed tagged wire codec for run, audit and snapshot contracts.

Every record type has a fixed field list. User payload maps are opaque exact
values, so a payload resembling a record tag cannot be decoded as a record.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import asdict
from collections.abc import Callable
from typing import cast

from .artifacts import ArtifactManifest
from .reporting_result import ReportingFailure, ReportingResult
from .validation_result import ValidationFailure, ValidationResult
from .codec import FrozenMap, Value, canonical_bytes, decode, freeze
from .evidence import EvidenceRecord, SourceFile, SourceRef
from .results import EvidenceIssue, ParseResult
from .snapshot_coordinates import coordinates_from_wire, coordinates_to_wire
from .publication import (
    SNAPSHOT_VERSION, BaselineSnapshot, BaselineTarget, InitializationEvent, StateHead, SealedContext, Stage2Request,
    AcquisitionEvent, AuditBinding, AuditIssue, Content, ContentRef, EvidenceAudit, ExceptionCause,
    PlanningAudit, RuleAudit, Stage5FreezeFailureClosure, Stage5RecordClosure, Stage5Request,
    Stage5RunRecord, CoreExportFailure, FinalizePipelineRequest, Stage6PipelineResult, STAGE6_VERSION,
    FinalizeFailureRequest, InputCheckpoint, InputsReady, ParseAudit, PipelineResult,
    PublicationUnavailable, RunAttempt, RunRecord, RunRecordFreezeFailureClosure,
    RunRequest, Selection, StageFailure, ToolRunResult, WireRecord, WithRunRecordClosure,
)

# This is deliberately a wire-schema table, not an unrestricted dataclass codec.
_SPEC: dict[str, tuple[Callable[..., object], tuple[str, ...]]] = {
    'Stage6TerminalAttempt': (RunAttempt, ('request', 'revision', 'phase', 'checkpoint_ref', 'terminal_ref',
                                           'context_ref', 'closure_ref', 'schema_version', 'kind')),
    'Stage6PipelineResult': (Stage6PipelineResult, ('run_id', 'closure_ref', 'lifecycle_status', 'deployment_disposition',
                              'lineage_id', 'head_status_at_finalization', 'final_snapshot_ref', 'run_record_ref',
                              'manifest_ref', 'validation_ref', 'reporting_ref', 'failure_refs', 'policy_ref',
                              'ordered_commit_ids', 'durability_profile', 'schema_version', 'kind')),
    'CoreExportFailure': (CoreExportFailure, ('run_id', 'closure_ref', 'run_record_ref', 'final_snapshot_ref',
                                              'code', 'location', 'reason', 'stage', 'category', 'kind')),
    'FinalizePipelineRequest': (FinalizePipelineRequest, ('run_id', 'lineage_id', 'expected_revision', 'closure_ref',
                               'idempotency_key', 'manifest_bytes', 'validation_bytes', 'reporting_bytes',
                               'export_failure')),
    'Stage5Request': (Stage5Request, ('run_id', 'lineage_id', 'expected_revision', 'context_ref',
                                      'expected_head_ref', 'idempotency_key', 'schema_version')),
    'Stage5ClosedAttempt': (RunAttempt, ('request', 'revision', 'phase', 'checkpoint_ref', 'terminal_ref',
                                         'context_ref', 'closure_ref', 'schema_version', 'kind')),
    'AuditBinding': (AuditBinding, ('context_ref', 'target_ref', 'head_ref', 'snapshot_ref')),
    'AuditIssue': (AuditIssue, ('code', 'message', 'sources', 'causes')),
    'PlanningAudit': (PlanningAudit, ('binding', 'observations', 'issues', 'schema_version', 'kind')),
    'RuleAudit': (RuleAudit, ('binding', 'checks', 'issues', 'schema_version', 'kind')),
    'Stage5RunRecord': (Stage5RunRecord, ('run_id', 'binding', 'planning_ref', 'rule_ref', 'failure_ref',
                                          'status', 'head_status_at_finalization', 'ordered_commit_ids',
                                          'schema_version', 'kind')),
    'Stage5RecordClosure': (Stage5RecordClosure, ('run_id', 'run_record_ref', 'closure_kind', 'schema_version', 'kind')),
    'Stage5FreezeFailureClosure': (Stage5FreezeFailureClosure, ('run_id', 'freeze_failure_ref', 'completed',
                                                                'original_failure_ref', 'closure_kind',
                                                                'schema_version', 'kind')),
    'Stage2Request': (Stage2Request, ('run_id', 'lineage_id', 'expected_revision', 'expected_state_head', 'checkpoint_ref', 'idempotency_key', 'fragment_budget', 'schema_version')),
    'SealedAttempt': (RunAttempt, ('request', 'revision', 'phase', 'checkpoint_ref', 'terminal_ref', 'context_ref', 'schema_version', 'kind')),
    'BaselineSnapshot': (BaselineSnapshot, ('run_id', 'checkpoint_ref', 'binding', 'state', 'version', 'schema_version', 'kind')),
    'BaselineTarget': (BaselineTarget, ('run_id', 'checkpoint_ref', 'circuit', 'differences', 'schema_version', 'kind')),
    'InitializationEvent': (InitializationEvent, ('run_id', 'lineage_id', 'checkpoint_ref', 'snapshot_ref', 'schema_version', 'kind')),
    'StateHead': (StateHead, ('run_id', 'lineage_id', 'snapshot_ref', 'event_ref', 'target_ref', 'version', 'eco_commits', 'schema_version', 'kind')),
    'SealedContext': (SealedContext, ('run_id', 'checkpoint_ref', 'head_ref', 'target_ref', 'binding_digest', 'schema_version', 'kind')),
    'Selection': (Selection, ('uri', 'declared_sha256')),
    'ContentRef': (ContentRef, ('kind', 'run_id', 'digest')),
    'ExceptionCause': (ExceptionCause, ('exception_type', 'message')),
    'AcquisitionEvent': (AcquisitionEvent, ('uri', 'path', 'operation', 'status', 'sha256', 'exception_type', 'message')),
    'SourceRef': (SourceRef, ('uri', 'sha256', 'field', 'line', 'column', 'byte_offset', 'record_index')),
    'SourceFile': (SourceFile, ('uri', 'data', 'sha256')),
    'EvidenceIssue': (EvidenceIssue, ('category', 'code', 'message', 'source')),
    'EvidenceRecord': (EvidenceRecord, ('kind', 'payload', 'sources', 'parser_version', 'schema_version')),
    'ParseResult': (ParseResult, ('status', 'value', 'issues', 'completed', 'sources', 'tool_run_id', 'schema_version')),
    'RunRequest': (RunRequest, ('proposed_run_id', 'lineage_id', 'idempotency_key', 'site_path', 'raw_input_selections', 'raw_capture_selections', 'config_policy_selections', 'raw_descriptor', 'expected_state_head', 'requested_mode', 'execution_mode', 'schema_version', 'operation_kind', 'kind')),
    'RunAttempt': (RunAttempt, ('request', 'revision', 'phase', 'checkpoint_ref', 'terminal_ref', 'schema_version', 'kind')),
    'ToolRunResult': (ToolRunResult, ('run_id', 'tool_run_id', 'sources', 'events', 'execution_status', 'tool_name', 'mode', 'schema_version', 'kind')),
    'ParseAudit': (ParseAudit, ('run_id', 'tool_ref', 'result', 'schema_version', 'kind')),
    'EvidenceAudit': (EvidenceAudit, ('run_id', 'tool_ref', 'evidence', 'parse_ref', 'schema_version', 'kind')),
    'StageFailure': (StageFailure, ('run_id', 'category', 'code', 'message', 'source', 'completed', 'causes', 'stage', 'schema_version', 'kind')),
    'FinalizeFailureRequest': (FinalizeFailureRequest, ('run_id', 'expected_revision', 'idempotency_key', 'failure_ref', 'completed', 'schema_version', 'operation_kind')),
    'InputCheckpoint': (InputCheckpoint, ('run_id', 'revision', 'tool_ref', 'parse_ref', 'evidence_refs', 'outcome', 'failure_ref', 'ready_value', 'finalize_request', 'schema_version', 'kind')),
    'RunRecord': (RunRecord, ('run_id', 'failure_ref', 'completed', 'status', 'schema_version', 'kind')),
    'WithRunRecordClosure': (WithRunRecordClosure, ('run_id', 'run_record_ref', 'failure_ref', 'completed', 'closure_kind', 'schema_version', 'kind')),
    'RunRecordFreezeFailureClosure': (RunRecordFreezeFailureClosure, ('run_id', 'failure_ref', 'freeze_failure_ref', 'completed', 'closure_kind', 'schema_version', 'kind')),
    'PipelineResult': (PipelineResult, ('run_id', 'closure_ref', 'lifecycle_status', 'deployment_disposition', 'schema_version', 'kind')),
    'InputsReady': (InputsReady, ('run_id', 'attempt', 'checkpoint_ref', 'tool_ref', 'parse_ref', 'evidence_refs', 'value', 'status', 'schema_version')),
    'PublicationUnavailable': (PublicationUnavailable, ('run_id', 'operation', 'message', 'causes', 'attempt', 'completed', 'pending_tool', 'pending_parse', 'pending_evidence', 'pending_failure', 'pending_sources', 'pending_events', 'status', 'schema_version')),
}

# These capture/readback DTOs are reconstructed by W009's complete input wire
# chain. They validate malformed fields explicitly; their internal failures
# (for example SourceFile hashing) must keep the original exception identity.
# Unrelated pre-context terminal/failure codecs retain their historical boundary.
_CAPTURED_INPUT_RECORDS = frozenset({
    'Selection', 'ContentRef', 'AcquisitionEvent', 'SourceRef', 'SourceFile',
    'EvidenceIssue', 'EvidenceRecord', 'ParseResult', 'RunRequest', 'RunAttempt',
    'ToolRunResult', 'ParseAudit', 'EvidenceAudit', 'InputCheckpoint', 'InputsReady',
})


def _pack(value: object) -> Value:
    name = type(value).__name__
    if type(value) is RunAttempt and value.schema_version == STAGE6_VERSION:
        name = 'Stage6TerminalAttempt'
    elif type(value) is RunAttempt and value.phase == 'sealed_open':
        name = 'SealedAttempt'
    elif type(value) is RunAttempt and value.phase == 'stage5_closed':
        name = 'Stage5ClosedAttempt'
    spec = _SPEC.get(name)
    if spec is not None and type(value) is spec[0]:
        fields = {key: getattr(value, key) for key in spec[1]}
        if isinstance(value, BaselineSnapshot) and value.schema_version == SNAPSHOT_VERSION:
            fields['state'] = coordinates_to_wire(value.state)
        if type(value) is CoreExportFailure:
            # Filesystem error messages and locations may contain surrogate-escaped bytes.
            for key in ('code', 'location', 'reason'):
                fields[key] = fields[key].encode('utf-8', errors='surrogatepass')
        return FrozenMap({'record': name, 'fields': {key: _pack(item) for key, item in fields.items()}})
    if isinstance(value, FrozenMap):
        return FrozenMap({'value': value})
    if isinstance(value, tuple):
        return FrozenMap({'tuple': tuple(_pack(v) for v in value)})
    return FrozenMap({'scalar': freeze(value)})


def _unpack(value: Value) -> object:
    if not isinstance(value, FrozenMap):
        raise ValueError('expected tagged wire value')
    if set(value) == {'value'}:
        result = value['value']
        if not isinstance(result, FrozenMap):
            raise ValueError('expected an exact payload map')
        return result
    if set(value) == {'scalar'}:
        scalar = value['scalar']
        if isinstance(scalar, (FrozenMap, tuple)):
            raise ValueError('container cannot use scalar tag')
        return scalar
    if set(value) == {'tuple'}:
        items = value['tuple']
        if not isinstance(items, tuple):
            raise ValueError('expected tuple wire value')
        return tuple(_unpack(v) for v in items)
    if set(value) != {'record', 'fields'}:
        raise ValueError('invalid wire value discriminator')
    name, body = value['record'], value['fields']
    if not isinstance(name, str) or name not in _SPEC or not isinstance(body, FrozenMap):
        raise ValueError('unknown wire record')
    constructor, keys = _SPEC[name]
    if set(body) != set(keys):
        raise ValueError(f'unknown/missing {name} fields')
    decoded = {key: _unpack(body[key]) for key in keys}
    if constructor is BaselineSnapshot and decoded['schema_version'] == SNAPSHOT_VERSION:
        decoded['state'] = coordinates_from_wire(decoded['state'])
    # Derived ids/discriminators are included in wire and checked after construction.
    derived = {'sha256'} if name == 'SourceFile' else ({'kind'} if name in {
        'RunRequest', 'RunAttempt', 'ToolRunResult', 'ParseAudit', 'EvidenceAudit',
        'Stage6TerminalAttempt', 'Stage6PipelineResult', 'StageFailure', 'InputCheckpoint', 'RunRecord', 'WithRunRecordClosure',
        'RunRecordFreezeFailureClosure', 'PipelineResult', 'SealedAttempt', 'BaselineSnapshot',
        'BaselineTarget', 'InitializationEvent', 'StateHead', 'SealedContext', 'Stage5ClosedAttempt',
        'PlanningAudit', 'RuleAudit', 'Stage5RunRecord', 'Stage5RecordClosure', 'Stage5FreezeFailureClosure'} else set())
    if constructor is CoreExportFailure:
        derived = {'stage', 'category', 'kind'}
        for key in ('code', 'location', 'reason'):
            raw = decoded[key]
            if not isinstance(raw, bytes):
                raise ValueError(f'invalid core export failure {key}')
            decoded[key] = raw.decode('utf-8', errors='surrogatepass')
    if name in _CAPTURED_INPUT_RECORDS:
        record = constructor(**{key: val for key, val in decoded.items() if key not in derived})
    else:
        try:
            record = constructor(**{key: val for key, val in decoded.items() if key not in derived})
        except (TypeError, AttributeError, UnicodeError) as exc:
            raise ValueError(f'invalid {name} fields') from exc
    if _pack(record) != value:
        raise ValueError('wire discriminator, derived hash, or canonical value mismatch')
    return record


def encode_record(record: WireRecord) -> bytes:
    if isinstance(record, (ArtifactManifest, ValidationResult, ReportingResult)):
        return record.to_bytes()
    if isinstance(record, (ValidationFailure, ReportingFailure)):
        # This separate address retains the original stage diagnostic, including unencodable text.
        return json.dumps(asdict(record), ensure_ascii=True, sort_keys=True, separators=(',', ':')).encode('ascii')
    spec = _SPEC.get(type(record).__name__)
    if spec is None or type(record) is not spec[0]:
        raise ValueError('unsupported wire record type')
    return canonical_bytes({'wire_schema': 'layauto-precontext-wire/1', 'value': _pack(record)})


def decode_record(data: bytes) -> WireRecord:
    if not data.startswith(b'{"$map":'):
        # Stage 6 producers already have canonical encodings. Keep their content addresses.
        wire = json.loads(data)
        if not isinstance(wire, dict):
            raise ValueError('expected a repository record')
        schema = wire.get('schema_version')
        if schema == 'layauto-artifact-manifest/1':
            return ArtifactManifest.from_bytes(data)
        if schema == 'layauto-validation/1':
            return ValidationResult.from_bytes(data)
        if schema == 'layauto-reporting/1':
            return ReportingResult.from_bytes(data)
        try:
            if wire.get('kind') == 'stage_failure':
                run, reason = wire['run_id'], wire['reason']
                completed, localized = tuple(wire['completed_refs']), tuple(wire['localized_refs'])
                failure: ReportingFailure | ValidationFailure
                if wire.get('stage') == '6.reporting':
                    failure = ReportingFailure(run, reason, completed, localized)
                elif wire.get('stage') == '6.validation':
                    failure = ValidationFailure(run, wire['code'], reason, completed, localized)
                else:
                    raise ValueError('unknown failure stage')
                if encode_record(failure) == data:
                    return failure
        except (KeyError, TypeError) as exc:
            raise ValueError('malformed Stage 6 failure') from exc
        raise ValueError('unsupported repository record')
    value = decode(data)
    if not isinstance(value, FrozenMap) or set(value) != {'wire_schema', 'value'} or value['wire_schema'] != 'layauto-precontext-wire/1':
        raise ValueError('unsupported pre-context wire schema')
    result = cast(WireRecord, _unpack(value['value']))
    if encode_record(result) != data:
        raise ValueError('noncanonical record bytes')
    return result


def record_digest(record: WireRecord) -> str:
    return hashlib.sha256(encode_record(record)).hexdigest()


def content_ref(record: Content) -> ContentRef:
    if isinstance(record, (ValidationFailure, ReportingFailure)):
        return ContentRef('stage_failure', record.run_id, record_digest(record))
    if not isinstance(record, (ArtifactManifest, ValidationResult, ReportingResult, CoreExportFailure,
                               RunRequest, RunAttempt, ParseAudit, EvidenceAudit,
                               StageFailure, InputCheckpoint, RunRecord,
                               WithRunRecordClosure, RunRecordFreezeFailureClosure,
                               PipelineResult, ToolRunResult, BaselineSnapshot, BaselineTarget,
                               InitializationEvent, StateHead, SealedContext, PlanningAudit,
                               RuleAudit, Stage5RunRecord, Stage5RecordClosure, Stage5FreezeFailureClosure)):
        raise ValueError('record is not repository content')
    return ContentRef(record.kind, record.run_id, record_digest(record))
