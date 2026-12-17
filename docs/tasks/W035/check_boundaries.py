"""Check closure, replay and binding across two runs; test mixed early/late failures."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import platform
from shutil import copyfile
from subprocess import check_output
from tempfile import TemporaryDirectory

import yaml

from docs.tasks.W027.example import stage_sample
from layauto_v2 import pipeline
from layauto_v2.domain.artifacts import ExportError
from layauto_v2.domain.publication import FinalizePipelineRequest, SealedContext, Stage5Request
from layauto_v2.repository import PublicationRepository, RepositoryConflict
from w005_cases import FIXTURE, rebind, write_json
from w018_cases import COORDINATE_URI
from w023_cases import capture


def trigger(site, mixed=False):
    copyfile(FIXTURE / 'failures/body_wrong_rail/body/context.json', site / 'body/context.json')
    if mixed:
        coordinate = site / COORDINATE_URI
        doc = yaml.safe_load(coordinate.read_bytes())
        del doc['coordinate_projection']['layers']['BTAP_N']
        write_json(coordinate, doc)
    rebind(site)


def mixed(parent):
    repo = PublicationRepository()
    site = stage_sample(parent, 'normal')
    trigger(site, mixed=True)
    ready, request = capture(repo, site, 'mixed', budget=400)
    result = pipeline.publish_stage2(repo, request)
    assert repo.read_terminal('mixed') == result == pipeline.publish_stage2(repo, request)
    record = repo.read(repo.read(result.closure_ref).run_record_ref)
    failure = repo.read(record.failure_ref)
    assert repo.load_head(request.lineage_id) is None and repo.load_attempt('mixed').context_ref is None
    assert record.status == 'precontext_failure' and result.deployment_disposition == 'reject'
    assert repo.load_checkpoint('mixed').ref == ready.checkpoint_ref
    return dict(status=record.status, code=failure.code, field=failure.source.field,
                matches=failure.code == 'RequiredProjectionUnavailable' and
                failure.source.field == '/coordinate_projection/layers/BTAP_N' and
                failure.source.sha256 == sha256((site / COORDINATE_URI).read_bytes()).hexdigest())


def reject(repo, request, ctx):
    run = request.run_id
    head = repo.read(ctx.head_ref)
    assert head.version == 0 and head.eco_commits == ()
    close = Stage5Request.from_sealed(repo.load_attempt(run), ctx, idempotency_key='close')
    closure = pipeline.run_stage5(repo, close)
    record = repo.read(closure.run_record_ref)
    assert record.status == 'sealed_no_publication' and record.ordered_commit_ids == ()
    assert record.final_snapshot_ref == head.snapshot_ref and record.binding.context_ref == repo.load_attempt(run).context_ref
    failure = repo.read(record.failure_ref)
    before = repo.snapshot()
    try:
        pipeline.export_core_artifacts(repo, run, 'must-refuse')
    except ExportError as exc:
        assert exc.code == 'RunNotExportable'
    else:
        raise AssertionError('export from failed run')
    assert repo.snapshot() == before
    final = FinalizePipelineRequest.from_closed(repo.load_attempt(run), idempotency_key='finish')
    terminal = pipeline.finalize_pipeline(repo, final)
    assert terminal == repo.read_terminal(run, require_current=True)
    assert terminal.deployment_disposition == 'reject' and terminal.manifest_ref is None
    assert terminal.final_snapshot_ref == head.snapshot_ref and record.failure_ref in terminal.failure_refs
    done = repo.snapshot()
    assert pipeline.publish_stage2(repo, request) == ctx
    assert pipeline.run_stage5(repo, close) == closure
    assert pipeline.finalize_pipeline(repo, final) == terminal
    assert repo.snapshot() == done
    return failure


def reuse(parent, control):
    repo = PublicationRepository()
    site = stage_sample(parent, 'c14' if control else 'normal')
    if not control:
        trigger(site)
    head = None
    rows = []
    for run in ('initial', 'reuse'):
        _, req = capture(repo, site, run, head=head.id if head else None, budget=400)
        ctx = pipeline.publish_stage2(repo, req)
        if not isinstance(ctx, SealedContext):
            return dict(matches=False, phase=repo.load_attempt(run).phase, reason='no sealed context')
        if head is None:
            head = ctx.head_ref
        assert head == ctx.head_ref == repo.load_head(req.lineage_id)
        failure = reject(repo, req, ctx)
        if not control:
            assert failure.code == 'BodyTargetRailMismatch'
            assert failure.source.field == '/associations/0/expected_semantic_rail'
            assert failure.source.sha256 == sha256((site / 'body/context.json').read_bytes()).hexdigest()
        rows.append(dict(run=run, stage=failure.stage, code=failure.code))
    if control:
        trigger(site)
    else:
        copyfile(FIXTURE / 'body/context.json', site / 'body/context.json')
        rebind(site)
    _, req = capture(repo, site, 'rebound', head=head.id, budget=400)
    before = repo.snapshot()
    try:
        pipeline.publish_stage2(repo, req)
    except RepositoryConflict as exc:
        assert exc.code == 'BindingConflict'
    else:
        raise AssertionError('different body must not reuse the prior head')
    assert repo.snapshot() == before and repo.load_head(req.lineage_id) == head
    assert not (site / 'outputs').exists()
    return dict(matches=True, runs=rows, rebound='BindingConflict')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('case', choices=('mixed', 'wrong-rail', 'control'))
    case = parser.parse_args().case
    with TemporaryDirectory() as tmp:
        data = mixed(Path(tmp)) if case == 'mixed' else reuse(Path(tmp), case == 'control')
    root = Path(pipeline.__file__).resolve().parents[1]
    print(json.dumps(dict(commit=check_output(['git', '-C', str(root), 'rev-parse', 'HEAD'], text=True).strip(),
                          python=platform.python_version(), yaml=yaml.__version__, case=case, **data), indent=2))
    raise SystemExit(0 if data['matches'] else 1)
