"""Independently exercise the terminal reader, crossed passing checks and a re-entrant writer."""
from collections import Counter
from dataclasses import replace
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from time import sleep
from unittest.mock import patch

from docs.tasks.W028.example import stage_normal
from layauto_v2 import pipeline
from layauto_v2.domain.publication import FinalizePipelineRequest, Stage5Request
from layauto_v2.repository import PublicationRepository, RepositoryConflict
from layauto_v2.validation import self_consistency
from w023_cases import capture


def run(parent):
    run_id = 'review-reader'
    lineage = 'review-lineage'
    site = stage_normal(parent)
    hook = None

    def inject(point):
        if point == 'finalize_pipeline.before_switch' and hook is not None:
            hook()

    repo = PublicationRepository(fault_injector=inject)
    _, create = capture(repo, site, 'review-owner', lineage=lineage, budget=400)
    origin = pipeline.publish_stage2(repo, create)
    _, reuse = capture(repo, site, run_id, head=origin.head_ref.id, lineage=lineage, budget=400)
    context = pipeline.publish_stage2(repo, reuse)
    close = Stage5Request.from_sealed(repo.load_attempt(run_id), context, idempotency_key='close')
    pipeline.run_stage5(repo, close)
    attempt = repo.load_attempt(run_id)
    marker = pipeline.export_core_artifacts(repo, run_id, 'files')
    assert marker.final_snapshot_ref.run_id == 'review-owner'

    first = pipeline.validate_core_artifacts(repo, run_id, marker.uri)
    first_report = pipeline.report_success(repo, run_id, marker.uri, first, 'reports')
    original_reader = self_consistency.geometry_readback
    first_ms = next(row.runtime_ms for row in first.checks if row.check_id == 'geometry_readback')

    def slower_reader(*args):
        sleep((first_ms + 50) / 1000)
        return original_reader(*args)

    # Both are genuine reads of identical bytes. Only the second reader's elapsed time is prolonged.
    with patch.object(self_consistency, 'geometry_readback', slower_reader):
        second = pipeline.validate_core_artifacts(repo, run_id, marker.uri)
    second_report = pipeline.report_success(repo, run_id, marker.uri, second, 'reports')
    assert first.manifest_ref == second.manifest_ref
    assert first.aggregate_disposition == second.aggregate_disposition == 'requires_review'
    assert first_report.validation_sha256 != second_report.validation_sha256
    assert [row.execution_status for row in first.checks] == [row.execution_status for row in second.checks]

    loser = FinalizePipelineRequest.from_closed(attempt, idempotency_key='outer', manifest=marker,
                                                 validation=first, reporting=first_report)
    winner = FinalizePipelineRequest.from_closed(attempt, idempotency_key='inner', manifest=marker,
                                                  validation=second, reporting=second_report)
    crossed = replace(loser, reporting_bytes=winner.reporting_bytes)
    before = repo.snapshot()
    try:
        repo.finalize_pipeline(crossed)
    except RepositoryConflict as exc:
        assert exc.code == 'BindingConflict' and 'validation_sha256' in str(exc)
        mismatch = str(exc)
    else:
        raise AssertionError('accepted receipts from different successful checks')
    assert repo.snapshot() == before and repo.read_terminal(run_id) is None

    # Both writers have fully frozen inputs. Remove the entire input/output tree from its captured path.
    held = parent / 'moved'
    site.rename(held)
    observed = []

    def competing_writer():
        nonlocal hook
        hook = None
        assert repo.snapshot() == before and repo.read_terminal(run_id) is None
        observed.append('stage5_closed')
        repo.finalize_pipeline(winner)
        assert repo.read_terminal(run_id).validation_ref.digest == second_report.validation_sha256
        observed.append('terminal')

    hook = competing_writer
    try:
        repo.finalize_pipeline(loser)
    except RepositoryConflict as exc:
        assert exc.code == 'RootConflict'
        stale_write = exc.code
    else:
        raise AssertionError('stale writer replaced the winning root')

    result = repo.read_terminal(run_id, require_current=True)
    assert result.ref == repo.load_attempt(run_id).terminal_ref
    assert repo.read_terminal(run_id) == result
    assert repo.finalize_pipeline(winner).ref == result.ref
    assert repo.replay_terminal(loser) is None
    closure = repo.read(result.closure_ref)
    record = repo.read(closure.run_record_ref)
    layout = repo.read(result.final_snapshot_ref)
    manifest = repo.read(result.manifest_ref)
    validation = repo.read(result.validation_ref)
    reporting = repo.read(result.reporting_ref)
    assert (record.final_snapshot_ref, record.ordered_commit_ids, layout.version) == (marker.final_snapshot_ref, (), 0)
    assert manifest.to_bytes() == marker.to_bytes() == (held / manifest.uri).read_bytes()
    assert validation.to_bytes() == second.to_bytes() and reporting.to_bytes() == second_report.to_bytes()
    for row in reporting.reports:
        raw = (held / row.uri).read_bytes()
        assert (len(raw), sha256(raw).hexdigest()) == (row.size_bytes, row.actual_byte_sha256)
        if row.role == 'machine_report':
            assert json.loads(raw)['validation'] == json.loads(validation.to_bytes())
    after = repo.snapshot()
    assert after.generation == before.generation + 1 and after.heads == before.heads
    assert after.idempotency_count == before.idempotency_count + 1
    assert len([ref for ref in after.content_refs if ref.kind == 'pipeline_result']) == 1
    return {
        'checking_run': run_id, 'snapshot_created_by': marker.final_snapshot_ref.run_id,
        'manifest': result.manifest_ref.id, 'validation_sha256': [first_report.validation_sha256,
                                                                 second_report.validation_sha256],
        'crossed_conflict': mismatch, 'interleaved_observations': observed, 'outer_write': stale_write,
        'terminal_pointer': result.ref.id, 'lifecycle': result.lifecycle_status, 'disposition': result.deployment_disposition,
        'head_at_finalization': result.head_status_at_finalization,
        'validated_checks': dict(Counter(row.execution_status for row in validation.checks)),
        'report_sha256': {row.role: row.actual_byte_sha256 for row in reporting.reports},
        'generation_delta': after.generation - before.generation, 'phase_after_replay': repo.load_attempt(run_id).phase,
    }


if __name__ == '__main__':
    with TemporaryDirectory() as temp:
        print(json.dumps(run(Path(temp)), indent=2))
