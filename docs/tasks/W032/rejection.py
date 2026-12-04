"""Read the public run state after two W003 admission failures.

Run from the product checkout with PYTHONPATH=.:tests/contracts.
The exit status is 1 when a required terminal rejection is missing.
"""
from collections import Counter
from dataclasses import asdict
from hashlib import sha256
import json
from pathlib import Path
import platform
from shutil import copyfile
from subprocess import check_output
from tempfile import TemporaryDirectory

from layauto_v2 import pipeline
from layauto_v2.domain.publication import (
    FinalizePipelineRequest, InputsReady, RunRequest, SealedContext, Stage2Request, Stage5Request,
)
from layauto_v2.normalization.stage2 import Stage2AssemblyError
from layauto_v2.pipeline import finalize_pipeline, prepare_inputs, publish_stage2, run_stage5
from layauto_v2.repository import PublicationRepository
from w005_cases import apply_case, copy_input, rebind
from w018_cases import COORDINATE_URI, select_projection
from w022_cases import COMPLETE


def terminal_details(repo, terminal, site):
    if terminal is None:
        return None
    closure = repo.read(terminal.closure_ref)
    record_ref = getattr(closure, 'run_record_ref', None)
    record = repo.read(record_ref) if record_ref else None
    failure_ref = getattr(record, 'failure_ref', None)
    failure = repo.read(failure_ref) if failure_ref else None
    source = getattr(failure, 'source', None)
    return {
        'disposition': terminal.deployment_disposition, 'record_status': getattr(record, 'status', None),
        'record_ref': record_ref.id if record_ref else None,
        'failure_ref': failure_ref.id if failure_ref else None, 'code': getattr(failure, 'code', None),
        'stage': getattr(failure, 'stage', None),
        'located': bool(source and source.sha256 == sha256((site / source.uri).read_bytes()).hexdigest()),
        'eco_commits': len(getattr(terminal, 'ordered_commit_ids', ())),
        'has_manifest': getattr(terminal, 'manifest_ref', None) is not None,
    }


def observe(parent, name):
    site = copy_input(parent)
    case = apply_case(site, name)
    select_projection(site)
    copyfile(COMPLETE, site / COORDINATE_URI)
    rebind(site)

    repo = PublicationRepository()
    run = 'w032-' + name
    ready = prepare_inputs(repo, RunRequest(run, run, 'read', str(site / 'site_config.yaml')))
    assert isinstance(ready, InputsReady), ready
    request = Stage2Request.from_ready(ready, idempotency_key='publish', fragment_budget=400)
    before = repo.snapshot()
    issue_row = None
    try:
        published = publish_stage2(repo, request)
    except Stage2AssemblyError as exc:
        issue, = (issue for issue in exc.result.issues if issue.code == case['expected_issue'])
        assert issue.source.sha256 == sha256((site / issue.source.uri).read_bytes()).hexdigest()
        issue_row = {'exception': type(exc).__name__, 'stage': exc.stage, 'code': issue.code,
                     'message': issue.message, 'source': asdict(issue.source)}
    else:
        if isinstance(published, SealedContext):
            close = Stage5Request.from_sealed(repo.load_attempt(run), published, idempotency_key='close')
            run_stage5(repo, close)
            finalize_pipeline(repo, FinalizePipelineRequest.from_closed(repo.load_attempt(run), idempotency_key='terminal'))

    checkpoint = repo.load_checkpoint(run)
    attempt = repo.load_attempt(run)
    terminal = repo.read_terminal(run)
    head = repo.load_head(run)
    final = terminal_details(repo, terminal, site)
    pre_context = case['phase'] == 'pre_context'
    expected_status = 'precontext_failure' if pre_context else 'sealed_no_publication'
    contract = case['future_runtime_assertions']
    matches = bool(final and attempt.phase == 'terminal' and final['record_status'] == expected_status
                   and (head is None) == pre_context and (attempt.context_ref is None) == pre_context
                   and final['code'] == case['expected_issue'] and final['located']
                   and final['disposition'] == contract['terminal']
                   and final['eco_commits'] == contract['eco_commit_count']
                   and final['has_manifest'] == contract['normal_export_manifest'])
    after = repo.snapshot()
    kinds = Counter(ref.kind for ref in after.content_refs)
    return {
        'case': name, 'contract_phase': case['phase'], 'contract_issue': case['expected_issue'],
        'contract': case['future_runtime_assertions'], 'prepare_inputs': type(ready).__name__,
        'run': run, 'component_error': issue_row, 'phase': attempt.phase, 'revision': attempt.revision,
        'lineage_head': head.id if head else None,
        'terminal': final, 'contract_matches': matches,
        'checkpoint': {'ref': checkpoint.ref.id, 'outcome': checkpoint.outcome,
                       'tool_ref': checkpoint.tool_ref.id, 'tool_status': repo.read(checkpoint.tool_ref).execution_status,
                       'parse_ref': checkpoint.parse_ref.id, 'parse_status': repo.read(checkpoint.parse_ref).result.status,
                       'readable_evidence': [repo.read(ref).evidence.kind for ref in checkpoint.evidence_refs],
                       'failure_ref': checkpoint.failure_ref.id if checkpoint.failure_ref else None,
                       'can_finalize_input_failure': checkpoint.finalize_request is not None},
        'published_content_kinds': dict(sorted(kinds.items())),
        'repository_equals_inputs_ready': before == after,
    }


if __name__ == '__main__':
    with TemporaryDirectory() as tmp:
        rows = [observe(Path(tmp) / name, name) for name in ('mapping_many_to_one', 'body_wrong_rail')]
    product_root = Path(pipeline.__file__).resolve().parents[1]
    revision = check_output(['git', '-C', str(product_root), 'rev-parse', 'HEAD'], text=True).strip()
    print(json.dumps({'source_revision': revision, 'python': platform.python_version(), 'cases': rows},
                     indent=2, ensure_ascii=False))
    raise SystemExit(0 if all(row['contract_matches'] for row in rows) else 1)
