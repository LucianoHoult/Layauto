"""Run two Stage 6 releases and audit the frozen bytes from their terminal pointers."""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from docs.tasks.W028.example import stage_normal
from layauto_v2 import pipeline
from layauto_v2.domain.publication import FinalizePipelineRequest, Stage5Request
from layauto_v2.export.json import encode_layout
from layauto_v2.repository import PublicationRepository
from w023_cases import capture


def fixture_layout_with_extra_key(*args):
    doc = json.loads(encode_layout(*args))
    doc['linkage']['head_ref']['pm~/' + chr(0xdfff)] = 'test diagnostic'
    return json.dumps(doc, ensure_ascii=True, separators=(',', ':')).encode('ascii')


def inspect(repo, site, run, failing):
    blob = pipeline.export_core_artifacts(repo, run, 'stage6')
    check = pipeline.validate_core_artifacts(repo, run, blob.uri)
    if failing:
        assert check.stage_failure is not None
        location, = (p for p in check.stage_failure.localized_refs if chr(0xdfff) in p)
        assert 'pm~0~1' in location
        target = (site / blob.uri).parent / 'reports' / sha256(check.to_bytes()).hexdigest() / 'checked' / 'report.json'
        target.mkdir(parents=True)
        reports = pipeline.report_failure(repo, run, blob.uri, check, check.stage_failure, 'checked')
    else:
        reports = pipeline.report_success(repo, run, blob.uri, check, 'checked')
    request = FinalizePipelineRequest.from_closed(repo.load_attempt(run), idempotency_key='terminal',
                                                  manifest=blob, validation=check, reporting=reports)
    before = repo.snapshot()
    reply = pipeline.finalize_pipeline(repo, request)
    result = repo.read_terminal(run, require_current=True)
    assert result == reply and result.ref == repo.load_attempt(run).terminal_ref
    assert result.ordered_commit_ids == () and repo.read(result.final_snapshot_ref).version == 0
    assert repo.read(result.closure_ref).run_record_ref == result.run_record_ref
    assert repo.read(result.run_record_ref).status == 'no_change'
    assert repo.read(result.manifest_ref).to_bytes() == (site / blob.uri).read_bytes() == blob.to_bytes()
    for item in blob.objects:
        data = (site / item.uri).read_bytes()
        assert (len(data), sha256(data).hexdigest()) == (item.size_bytes, item.actual_byte_sha256)
    assert repo.read(result.validation_ref).to_bytes() == check.to_bytes()
    assert result.validation_ref.digest == reports.validation_sha256
    assert repo.read(result.reporting_ref).to_bytes() == reports.to_bytes()
    capture_ref = repo.load_checkpoint(run).tool_ref
    raw_policy, = (s.data for s in repo.read(capture_ref).sources if s.uri == result.policy_ref.uri)
    assert capture_ref.run_id == run and sha256(raw_policy).hexdigest() == result.policy_ref.sha256
    assert json.loads(raw_policy)['production_acceptance'] is False
    for item in reports.reports:
        if item.status == 'written':
            data = (site / item.uri).read_bytes()
            assert (len(data), sha256(data).hexdigest()) == (item.size_bytes, item.actual_byte_sha256)
            if item.role == 'machine_report':
                assert json.loads(data)['validation'] == json.loads(check.to_bytes())
    causes = [repo.read(ref) for ref in result.failure_refs]
    assert causes == ([check.stage_failure, reports.stage_failure] if failing else [])
    assert reports.execution_status == ('error' if failing else 'pass')
    assert result.deployment_disposition == ('reject' if failing else 'requires_review')
    counts = Counter(row.execution_status for row in check.checks)
    assert counts == ({'pass': 5, 'fail': 1, 'deferred': 5} if failing else {'pass': 6, 'deferred': 5})
    after = repo.snapshot()
    assert after.generation == before.generation + 1 and after.heads == before.heads
    assert pipeline.finalize_pipeline(repo, request) == result and repo.snapshot() == after
    return {'run': run, 'terminal': result.ref.id, 'snapshot': result.final_snapshot_ref.id,
            'capture': capture_ref.id, 'policy_sha256': result.policy_ref.sha256, 'checks': dict(counts),
            'reports': [r.status for r in reports.reports], 'causes': [c.code for c in causes],
            'location': location if failing else None, 'disposition': result.deployment_disposition,
            'replay_equal': True, 'head_unchanged': True}


def run(parent):
    site = stage_normal(parent)
    repo = PublicationRepository()
    lineage = 'stage6-integration'
    rows = []
    for run_id, failing in (('pm-stage6-owner', False), ('pm-stage6-reader', True)):
        head = repo.load_head(lineage)
        _, req = capture(repo, site, run_id, lineage=lineage, head=head.id if head else None, budget=400)
        context = pipeline.publish_stage2(repo, req)
        pipeline.run_stage5(repo, Stage5Request.from_sealed(repo.load_attempt(run_id), context, idempotency_key='close'))
        if failing:
            with patch('layauto_v2.export.core.encode_layout', side_effect=fixture_layout_with_extra_key):
                row = inspect(repo, site, run_id, True)
        else:
            row = inspect(repo, site, run_id, False)
        rows.append(row)
    assert rows[0]['snapshot'] == rows[1]['snapshot'] and rows[0]['capture'] != rows[1]['capture']
    return rows


if __name__ == '__main__':
    with TemporaryDirectory() as directory:
        print(json.dumps(run(Path(directory)), indent=2, ensure_ascii=True))
