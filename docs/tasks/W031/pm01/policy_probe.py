"""Read the frozen validation policy after publishing the same closed run under three storage conditions."""
import argparse
import json
from dataclasses import replace
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from docs.tasks.W027.example import publish_sample
from docs.tasks.W028.example import stage_normal
from docs.tasks.W031.example import receipts
from layauto_v2 import pipeline
from layauto_v2.domain.publication import FinalizePipelineRequest, Stage6PipelineResult
from layauto_v2.repository import RepositoryConflict


def observe(repo, request, captured_ref):
    before = repo.snapshot()
    try:
        result = pipeline.finalize_pipeline(repo, request)
    except RepositoryConflict as exc:
        assert exc.code == 'RefConflict' and captured_ref.id in str(exc)
        assert repo.snapshot() == before and repo.read_terminal(request.run_id) is None
        return {'published': False, 'conflict': exc.code, 'location': str(exc),
                'root_unchanged': True, 'phase': repo.load_attempt(request.run_id).phase}
    assert isinstance(result, Stage6PipelineResult)
    assert result == repo.read_terminal(request.run_id, require_current=True)
    validated = repo.read(result.validation_ref)
    assert result.policy_ref == validated.policy_ref == repo.read(result.reporting_ref).policy_ref
    checkpoint = repo.load_checkpoint(request.run_id)
    assert checkpoint.tool_ref == captured_ref
    after = repo.snapshot()
    assert pipeline.finalize_pipeline(repo, request) == result and repo.snapshot() == after
    observation = {
        'published': True, 'terminal': result.ref.id, 'phase': repo.load_attempt(request.run_id).phase,
        'disposition': result.deployment_disposition, 'generation_delta': after.generation - before.generation,
        'replay_entries_delta': after.idempotency_count - before.idempotency_count,
        'same_key_replayed': True, 'policy_uri': result.policy_ref.uri, 'policy_sha256': result.policy_ref.sha256,
        'policy_capture': captured_ref.id, 'closure': result.closure_ref.id,
        'validation': result.validation_ref.id, 'checks': [c.execution_status for c in validated.checks],
    }
    try:
        capture = repo.read(captured_ref)
    except RepositoryConflict as exc:
        assert exc.code == 'RefConflict' and captured_ref.id in str(exc)
        observation.update(policy_source_read='RefConflict', detail=str(exc))
    else:
        policy, = (s for s in capture.sources if s.uri == result.policy_ref.uri)
        assert sha256(policy.data).hexdigest() == result.policy_ref.sha256
        observation.update(policy_source_read='verified', production_acceptance=json.loads(policy.data)['production_acceptance'])
    return observation


def probe(parent):
    run = 'pm-w031-policy'
    site = stage_normal(parent)
    repo, close = publish_sample(site, run)
    pipeline.run_stage5(repo, close)
    checked = receipts(repo, site, 'normal', run)
    request = FinalizePipelineRequest.from_closed(repo.load_attempt(run), idempotency_key='terminal', **checked)
    checkpoint = repo.load_checkpoint(run)
    ref = checkpoint.tool_ref
    base = repo._root
    # Model a single failed storage record after W030 delivered its receipts. Each case starts at the same closure.
    raws = dict(base.contents)
    other = raws[checkpoint.ref]
    assert sha256(raws[ref]).hexdigest() == ref.digest and sha256(other).hexdigest() != ref.digest
    cases = {}
    for name in ('available', 'missing', 'wrong-bytes'):
        rows = dict(raws)
        if name == 'missing':
            del rows[ref]
        elif name == 'wrong-bytes':
            rows[ref] = other
        with patch.object(repo, '_root', replace(base, contents=tuple(rows.items()))):
            cases[name] = observe(repo, request, ref)
    return cases


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--require-fixed', action='store_true')
    args = parser.parse_args()
    with TemporaryDirectory() as directory:
        result = probe(Path(directory))
    assert result['available']['policy_source_read'] == 'verified'
    print(json.dumps(result, indent=2))
    if args.require_fixed:
        assert all(result[name]['published'] is False for name in ('missing', 'wrong-bytes'))
