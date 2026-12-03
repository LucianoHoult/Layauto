"""Check which capture owns the policy when one run terminalizes another run's snapshot."""
from collections import Counter
from dataclasses import replace
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from docs.tasks.W028.example import stage_normal
from layauto_v2 import pipeline
from layauto_v2.domain.publication import FinalizePipelineRequest, Stage5Request
from layauto_v2.repository import PublicationRepository, RepositoryConflict
from w005_cases import read_json, rebind, write_json
from w023_cases import capture


def select_policy(site):
    """Bind a different URI and whitespace so the standard fixture filename and digest cannot pass."""
    uri = 'review-validation.json'
    config_path = site / 'site_config.yaml'
    config = read_json(config_path)
    old = config['validation_policy_ref']
    data = (site / old).read_bytes() + b' \n'
    (site / uri).write_bytes(data)
    (site / old).unlink()
    config['validation_policy_ref'] = uri
    write_json(config_path, config)
    header_path = site / config['inputs']['query_header']
    header = read_json(header_path)
    entry, = (row for row in header['closure']['entries'] if row['uri'] == old)
    entry['uri'] = uri
    write_json(header_path, header)
    rebind(site)
    return uri, sha256(data).hexdigest()


def damage(root, ref, replacement):
    contents = dict(root.contents)
    if replacement is None:
        del contents[ref]
    else:
        contents[ref] = contents[replacement]
    return replace(root, contents=tuple(contents.items()))


def probe(parent):
    creator, checker = 'pm01-layout', 'pm01-check'
    site = stage_normal(parent)
    uri, checksum = select_policy(site)
    repo = PublicationRepository()
    _, create = capture(repo, site, creator, lineage='L', budget=400)
    original = pipeline.publish_stage2(repo, create)
    _, reuse = capture(repo, site, checker, head=original.head_ref.id, lineage='L', budget=400)
    context = pipeline.publish_stage2(repo, reuse)
    close = Stage5Request.from_sealed(repo.load_attempt(checker), context, idempotency_key='close')
    pipeline.run_stage5(repo, close)
    manifest = pipeline.export_core_artifacts(repo, checker, 'export')
    checks = pipeline.validate_core_artifacts(repo, checker, manifest.uri)
    report = pipeline.report_success(repo, checker, manifest.uri, checks, 'report')
    request = FinalizePipelineRequest.from_closed(repo.load_attempt(checker), idempotency_key='final',
                                                  manifest=manifest, validation=checks, reporting=report)
    assert checks.policy_ref == report.policy_ref and (checks.policy_ref.uri, checks.policy_ref.sha256) == (uri, checksum)
    assert manifest.final_snapshot_ref.run_id == creator and checks.run_id == checker
    baseline = repo.read(manifest.final_snapshot_ref)
    checker_ref = repo.load_checkpoint(checker).tool_ref
    creator_ref = repo.read(baseline.checkpoint_ref).tool_ref
    assert checker_ref.run_id == checker and creator_ref.run_id == creator
    assert creator_ref.digest != checker_ref.digest
    site.rename(parent / 'held')
    closed_root = repo._root
    observations = {}
    winner_ref = None

    # Substitutions use the other run's valid wire containing identical policy bytes.
    for name, root, refuse in (
        ('intact', closed_root, False),
        ('checker_missing', damage(closed_root, checker_ref, None), True),
        ('checker_substituted_by_creator', damage(closed_root, checker_ref, creator_ref), True),
        ('creator_missing', damage(closed_root, creator_ref, None), False),
        ('creator_substituted_by_checker', damage(closed_root, creator_ref, checker_ref), False),
    ):
        with patch.object(repo, '_root', root):
            before = repo.snapshot()
            if refuse:
                try:
                    pipeline.finalize_pipeline(repo, request)
                except RepositoryConflict as exc:
                    assert exc.code == 'RefConflict' and checker_ref.id in str(exc)
                    observations[name] = {
                        'conflict': exc.code, 'location': str(exc), 'phase': repo.load_attempt(checker).phase,
                        'terminal': None, 'root_unchanged': repo._root is root,
                    }
                else:
                    raise AssertionError(f'{name} unexpectedly installed a terminal record')
                assert repo._root is root and repo.snapshot() == before
                assert repo.read_terminal(checker) is None and repo.replay_terminal(request) is None
                assert observations[name]['phase'] == 'stage5_closed'
                continue

            result = pipeline.finalize_pipeline(repo, request)
            read = repo.read_terminal(checker, require_current=True)
            assert read == result and read.deployment_disposition == 'requires_review'
            if winner_ref is None:
                winner_ref = read.ref
            assert read.ref == winner_ref and read.policy_ref == checks.policy_ref
            tool = repo.read(repo.load_checkpoint(read.run_id).tool_ref)
            policy, = (s for s in tool.sources if s.uri == read.policy_ref.uri)
            assert tool.run_id == checker and sha256(policy.data).hexdigest() == checksum
            validation = repo.read(read.validation_ref)
            assert Counter(row.execution_status for row in validation.checks) == {'pass': 6, 'deferred': 5}
            assert (repo.read(read.reporting_ref).execution_status, json.loads(policy.data)['production_acceptance']) == ('pass', False)
            after = repo.snapshot()
            assert after.generation == before.generation + 1 and after.idempotency_count == before.idempotency_count + 1
            assert pipeline.finalize_pipeline(repo, request) == result and repo.snapshot() == after
            observations[name] = {
                'terminal': read.ref.id, 'disposition': read.deployment_disposition,
                'policy_from_run': tool.run_id, 'policy_bytes': len(policy.data),
                'generation_delta': after.generation - before.generation,
                'replay_entries_delta': after.idempotency_count - before.idempotency_count,
                'same_key_replayed': True,
            }

            if name == 'intact':
                missing_after = damage(repo._root, checker_ref, None)
                with patch.object(repo, '_root', missing_after):
                    assert pipeline.finalize_pipeline(repo, request).ref == winner_ref
                    assert repo.read_terminal(checker).ref == winner_ref and repo._root is missing_after
                    observations['checker_removed_after_publication'] = {'replay': winner_ref.id, 'root_unchanged': True}

    return {'snapshot': manifest.final_snapshot_ref.id, 'creator_capture': creator_ref.id, 'checking_capture': checker_ref.id,
            'policy_uri': uri, 'policy_actual_sha256': checksum, 'cases': observations}


if __name__ == '__main__':
    with TemporaryDirectory() as directory:
        print(json.dumps(probe(Path(directory)), indent=2))
