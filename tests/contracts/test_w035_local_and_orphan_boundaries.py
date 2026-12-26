"""W035 R1/R2/R3 contract tests: absent M1 observation control, orphan tap Stage 5 routing, and local active early rejection."""
from __future__ import annotations

from unittest.mock import patch

import pytest

from docs.tasks.W027.example import stage_sample
from layauto_v2 import constraints, pipeline
from layauto_v2.domain.artifacts import ExportError
from layauto_v2.domain.policy import CONTACT_ENCLOSURE
from layauto_v2.domain.publication import FinalizePipelineRequest, SealedContext, Stage5Request
from layauto_v2.repository import PublicationRepository
from w005_cases import sha, without_cache
from w010_cases import append_records
from w013_cases import rewrite_net_response
from w014_cases import change_body
from w023_cases import capture
from w034_cases import rejected


def test_absent_m1_observation_seals_v0_and_fails_at_stage4_missing_extraction_fact(tmp_path):
    site = stage_sample(tmp_path, 'normal')
    without_cache(site)
    rewrite_net_response(site, 'n_lo', [('toy_li', (28, 30, 34, 55))])

    repo = PublicationRepository()
    _, request = capture(repo, site, 'r1-absent', lineage='r1-absent', budget=400)
    sealed = pipeline.publish_stage2(repo, request)
    assert isinstance(sealed, SealedContext)
    head = repo.read(sealed.head_ref)
    assert head.version == 0 and head.eco_commits == ()
    snapshot = repo.read(head.snapshot_ref)
    assert 'external_body_issues' not in snapshot.state['checks']

    close = Stage5Request.from_sealed(repo.load_attempt('r1-absent'), sealed, idempotency_key='close')
    with patch.object(constraints, 'check_rules', wraps=constraints.check_rules) as checker:
        closure = pipeline.run_stage5(repo, close)
    assert checker.call_count == 0
    record = repo.read(closure.run_record_ref)
    assert record.status == 'sealed_no_publication' and record.rule_ref is None
    failure = repo.read(record.failure_ref)
    assert failure.stage == 'stage4' and failure.code == 'MissingExtractionFact'

    before_export = repo.snapshot()
    with pytest.raises(ExportError) as exc:
        pipeline.export_core_artifacts(repo, 'r1-absent', 'refused')
    assert exc.value.code == 'RunNotExportable' and repo.snapshot() == before_export

    terminal = pipeline.finalize_pipeline(
        repo, FinalizePipelineRequest.from_closed(repo.load_attempt('r1-absent'), idempotency_key='finish')
    )
    assert terminal.deployment_disposition == 'reject' and terminal.manifest_ref is None


def test_unreferenced_orphan_tap_seals_v0_and_retains_t05_indeterminate_plus_shapes6_issue(tmp_path):
    site = stage_sample(tmp_path, 'normal')
    change_body(
        site,
        lambda doc: doc['shapes'].append({'id': 'orphan', 'layer': 'BTAP_N', 'bbox': [-18, 92, -16, 94]}),
    )

    repo = PublicationRepository()
    _, request = capture(repo, site, 'r3-orphan', lineage='r3-orphan', budget=400)
    sealed = pipeline.publish_stage2(repo, request)
    assert isinstance(sealed, SealedContext)
    head = repo.read(sealed.head_ref)
    snapshot = repo.read(head.snapshot_ref)
    ext_block = snapshot.state['checks']['external_body_issues']
    assert ext_block['schema_version'] == 1 and len(ext_block['items']) == 1
    assert ext_block['items'][0]['source']['field'] == '/shapes/6'
    assert ext_block['items'][0]['device_ids'] == ()

    close = Stage5Request.from_sealed(repo.load_attempt('r3-orphan'), sealed, idempotency_key='close')
    with patch.object(constraints, 'check_rules', wraps=constraints.check_rules) as checker:
        closure = pipeline.run_stage5(repo, close)
    assert checker.call_count == 1
    record = repo.read(closure.run_record_ref)
    assert record.status == 'sealed_no_publication' and record.rule_ref is not None
    planning = repo.read(record.planning_ref)
    assert planning.issues == ()

    rule_audit = repo.read(record.rule_ref)
    t05, = (row for row in rule_audit.checks if row['id'] == CONTACT_ENCLOSURE)
    assert t05['status'] == 'indeterminate'
    assert t05['issue']['code'] == 'UnconfirmedConnectorMatch'
    assert t05['issue']['source']['field'] == '/shapes/6'
    assert [issue.code for issue in rule_audit.issues[:2]] == [
        'BodyUniqueMatchFailure',
        'UnconfirmedConnectorMatch',
    ]
    assert rule_audit.issues[0].sources[0].field == '/shapes/6'
    assert rule_audit.issues[0].sources[0].sha256 == sha(site / 'body/context.json')

    failure = repo.read(record.failure_ref)
    assert failure.stage == 'stage5' and failure.code == 'BodyUniqueMatchFailure'
    assert failure.source.field == '/shapes/6'

    with pytest.raises(ExportError) as exc:
        pipeline.export_core_artifacts(repo, 'r3-orphan', 'refused')
    assert exc.value.code == 'RunNotExportable'

    terminal = pipeline.finalize_pipeline(
        repo, FinalizePipelineRequest.from_closed(repo.load_attempt('r3-orphan'), idempotency_key='finish')
    )
    assert terminal.deployment_disposition == 'reject' and terminal.manifest_ref is None


def test_duplicate_local_body_breaking_unique_active_enclosure_early_rejects_before_sealing(tmp_path):
    site = stage_sample(tmp_path, 'normal')
    # Add a second distinct enclosing local BODY_N around MN0's active without duplicating /local_bindings/0's exact bbox.
    append_records(site, [('BODY_N', (0, 0, 118, 90))])

    repo = PublicationRepository()
    _, request = capture(repo, site, 'r2-local-body', lineage='r2-local-body', budget=400)
    failure = rejected(repo, request)
    assert failure.message.startswith('terminal_relations:')
    assert failure.code == 'BodyUniqueMatchFailure'
    assert (failure.source.uri, failure.source.field) == ('body/context.json', '/associations/0/local_body')
    assert failure.source.sha256 == sha(site / 'body/context.json')


def test_absent_m1_observation_with_external_enclosure_keeps_missing_extraction_fact_primary(tmp_path):
    from shutil import copyfile
    from w005_cases import FIXTURE, rebind

    site = stage_sample(tmp_path, 'normal')
    copyfile(FIXTURE / 'failures/body_enclosure/body/context.json', site / 'body/context.json')
    without_cache(site)
    rewrite_net_response(site, 'n_lo', [('toy_li', (28, 30, 34, 55))])
    rebind(site)

    repo = PublicationRepository()
    _, request = capture(repo, site, 'cr2-absent-enclosure', lineage='cr2-absent-enclosure', budget=400)
    sealed = pipeline.publish_stage2(repo, request)
    assert isinstance(sealed, SealedContext)
    head = repo.read(sealed.head_ref)
    snapshot = repo.read(head.snapshot_ref)
    ext_items = snapshot.state['checks']['external_body_issues']['items']
    assert len(ext_items) == 1 and ext_items[0]['code'] == 'BodyTapEnclosureFailure'

    close = Stage5Request.from_sealed(repo.load_attempt('cr2-absent-enclosure'), sealed, idempotency_key='close')
    with patch.object(constraints, 'check_rules', wraps=constraints.check_rules) as checker:
        closure = pipeline.run_stage5(repo, close)
    assert checker.call_count == 0
    record = repo.read(closure.run_record_ref)
    assert record.status == 'sealed_no_publication' and record.rule_ref is None
    planning = repo.read(record.planning_ref)
    assert [issue.code for issue in planning.issues] == ['MissingExtractionFact']
    failure = repo.read(record.failure_ref)
    assert failure.stage == 'stage4' and failure.code == 'MissingExtractionFact'

    with pytest.raises(ExportError) as exc:
        pipeline.export_core_artifacts(repo, 'cr2-absent-enclosure', 'refused')
    assert exc.value.code == 'RunNotExportable'

    terminal = pipeline.finalize_pipeline(
        repo, FinalizePipelineRequest.from_closed(repo.load_attempt('cr2-absent-enclosure'), idempotency_key='finish')
    )
    assert terminal.deployment_disposition == 'reject' and terminal.manifest_ref is None

