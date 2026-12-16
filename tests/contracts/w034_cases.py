"""Check the complete allowed repository delta for a refused Stage 2 input."""
from collections import Counter

import pytest

from layauto_v2.domain.artifacts import ExportError
from layauto_v2.domain.publication import PipelineResult, RunRecord, StageFailure
from layauto_v2.pipeline import export_core_artifacts, prepare_inputs, publish_stage2
from layauto_v2.repository import RepositoryConflict


def rejected(repo, request):
    run = request.run_id
    before = repo.snapshot()
    attempt = repo.load_attempt(run)
    checkpoint = repo.load_checkpoint(run)
    result = publish_stage2(repo, request)
    after = repo.snapshot()
    assert type(result) is PipelineResult and result == repo.read_terminal(run)
    assert result.deployment_disposition == 'reject'
    assert repo.read_ready(run) is None and repo.load_checkpoint(run) == checkpoint
    assert checkpoint.outcome == 'inputs_ready' and checkpoint.failure_ref is None
    assert checkpoint.ref == request.checkpoint_ref
    current = repo.load_attempt(run)
    assert current.phase == 'terminal' and current.revision == attempt.revision + 1
    assert current.checkpoint_ref == checkpoint.ref and current.terminal_ref == result.ref
    assert current.context_ref is current.closure_ref is None
    assert before.heads == after.heads and repo.load_head(request.lineage_id) is None
    assert after.generation == before.generation + 1
    assert after.idempotency_count == before.idempotency_count + 1
    assert set(before.content_refs) <= set(after.content_refs)
    added = set(after.content_refs) - set(before.content_refs)
    assert Counter(ref.kind for ref in added) == {
        'attempt': 1, 'stage_failure': 1, 'run_record': 1, 'closure': 1, 'pipeline_result': 1}
    closure = repo.read(result.closure_ref)
    record = repo.read(closure.run_record_ref)
    assert isinstance(record, RunRecord) and record.status == 'precontext_failure'
    assert record.failure_ref == closure.failure_ref
    failure = repo.read(record.failure_ref)
    assert isinstance(failure, StageFailure) and failure.stage == 'stage2'
    assert failure.run_id == record.run_id == result.run_id == run
    assert failure.completed == record.completed == closure.completed == checkpoint.completed
    tool = repo.read(checkpoint.tool_ref)
    parse = repo.read(checkpoint.parse_ref)
    assert tool.execution_status == 'completed' and parse.result.status == 'success'
    assert parse.result.sources == tool.sources
    assert tuple(repo.read(ref).evidence for ref in checkpoint.evidence_refs) == parse.result.completed
    assert failure.source.sha256 == {s.uri: s.sha256 for s in tool.sources}[failure.source.uri]
    assert prepare_inputs(repo, attempt.request) == publish_stage2(repo, request) == result
    assert repo.replay_stage2(request) == result
    with pytest.raises(RepositoryConflict) as conflict:
        repo.read_terminal(run, require_current=True)
    assert conflict.value.code == 'HeadConflict'
    with pytest.raises(ExportError) as export:
        export_core_artifacts(repo, run, 'forbidden')
    assert export.value.code == 'RunNotClosed'
    assert repo.snapshot() == after
    return failure
