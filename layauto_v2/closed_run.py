"""Read the checking run's frozen Stage 6 inputs without following a live head."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import TypeVar

from layauto_v2.domain.artifacts import ExportError
from layauto_v2.domain.codec import FrozenMap, digest
from layauto_v2.domain.publication import (
    BaselineSnapshot, ContentRef, InputCheckpoint, SealedContext, Stage5FreezeFailureClosure,
    Stage5RecordClosure, Stage5RunRecord, StateHead, ToolRunResult,
)
from layauto_v2.repository import PublicationRepository, RepositoryConflict


@dataclass(frozen=True, slots=True)
class ClosedRunInputs:
    site_parent: Path
    snapshot: BaselineSnapshot
    record: Stage5RunRecord
    closure_ref: ContentRef
    record_ref: ContentRef
    checkpoint_ref: ContentRef
    checkpoint: InputCheckpoint
    inputs: FrozenMap


_Record = TypeVar('_Record')


def read_closed_ref(repository: PublicationRepository, ref: ContentRef, expected: type[_Record]) -> _Record:
    try:
        value = repository.read(ref)
    except RepositoryConflict as exc:
        raise ExportError('ExportReferenceFailure', ref.id, str(exc)) from exc
    if not isinstance(value, expected):
        raise ExportError('ExportReferenceFailure', ref.id, f'expected {expected.__name__}')
    return value


def open_closed_run(repository: PublicationRepository, run_id: str) -> ClosedRunInputs:
    try:
        attempt = repository.load_attempt(run_id)
    except RepositoryConflict as exc:
        raise ExportError('ExportReferenceFailure', run_id, str(exc)) from exc
    if attempt.phase != 'stage5_closed' or attempt.closure_ref is None:
        raise ExportError('RunNotClosed', run_id, f'expected stage5_closed, found {attempt.phase}')
    try:
        closure = repository.read(attempt.closure_ref)
    except RepositoryConflict as exc:
        failure = ExportError('ExportReferenceFailure', attempt.closure_ref.id, str(exc))
        failure.closure_ref = attempt.closure_ref
        raise failure from exc
    if isinstance(closure, Stage5FreezeFailureClosure):
        failure = ExportError('MissingRunRecord', closure.freeze_failure_ref.id, 'Stage 5 could not freeze the RunRecord')
        failure.closure_ref = attempt.closure_ref
        failure.stage_failure_ref = closure.freeze_failure_ref
        raise failure
    if not isinstance(closure, Stage5RecordClosure):
        raise ExportError('RunNotExportable', attempt.closure_ref.id, 'expected a Stage 5 record closure')
    try:
        record = read_closed_ref(repository, closure.run_record_ref, Stage5RunRecord)
    except ExportError as exc:
        exc.closure_ref = attempt.closure_ref
        exc.run_record_ref = closure.run_record_ref
        raise
    binding = record.binding
    try:
        if record.status != 'no_change' or record.ordered_commit_ids:
            raise ExportError('RunNotExportable', closure.run_record_ref.id, record.status)
        context = read_closed_ref(repository, binding.context_ref, SealedContext)
        head = read_closed_ref(repository, binding.head_ref, StateHead)
        if (attempt.context_ref != binding.context_ref or attempt.checkpoint_ref != context.checkpoint_ref
                or binding.head_ref != context.head_ref or binding.target_ref != context.target_ref
                or head.lineage_id != attempt.request.lineage_id or head.target_ref != binding.target_ref
                or head.snapshot_ref != record.final_snapshot_ref or head.eco_commits != record.ordered_commit_ids):
            raise ExportError('ExportBindingMismatch', binding.head_ref.id, 'inconsistent frozen closure and head')
        snapshot = read_closed_ref(repository, record.final_snapshot_ref, BaselineSnapshot)
        checkpoint = read_closed_ref(repository, context.checkpoint_ref, InputCheckpoint)
        inputs = checkpoint.ready_value
        if (checkpoint.outcome != 'inputs_ready' or inputs is None or digest(snapshot.binding) != context.binding_digest
                or digest(inputs) != snapshot.binding['value_digest']):
            raise ExportError('ExportBindingMismatch', context.checkpoint_ref.id, 'checkpoint differs from snapshot binding')
        # The reader resolved the site once at capture. Its first acquisition
        # records that absolute path, even if the original request used a symlink.
        tool = read_closed_ref(repository, checkpoint.tool_ref, ToolRunResult)
        if not tool.events or tool.events[0].operation != 'read' or tool.events[0].status != 'success':
            raise ExportError('InvalidExportFact', checkpoint.tool_ref.id + '/events/0', 'missing captured site path')
        site = Path(tool.events[0].path)
        if not site.is_absolute():
            raise ExportError('InvalidExportFact', checkpoint.tool_ref.id + '/events/0/path', 'expected an absolute site path')
        return ClosedRunInputs(site.parent, snapshot, record, attempt.closure_ref, closure.run_record_ref,
                               context.checkpoint_ref, checkpoint, inputs)
    except ExportError as exc:
        exc.closure_ref = attempt.closure_ref
        exc.run_record_ref = closure.run_record_ref
        exc.final_snapshot_ref = record.final_snapshot_ref
        exc.stage_failure_ref = record.failure_ref
        raise
