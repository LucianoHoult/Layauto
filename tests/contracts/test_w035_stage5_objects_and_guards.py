"""W035 Stage 5 rule attribution, V2-01 real failed-snapshot full object-path proofs, C15 + wrong-rail coexistence, and false-success guard."""
from __future__ import annotations

from collections import Counter
from dataclasses import replace
from shutil import copyfile, rmtree
from unittest.mock import patch

import pytest

from docs.tasks.W022.review_probe import read_rectangles
from docs.tasks.W027.example import stage_sample
from docs.tasks.W035.check_body import BODY, CONTACT_ENCLOSURE, TERMINAL_GRAPH, rule_evidence
from layauto_v2 import constraints, pipeline
from layauto_v2.constraints.result import RuleCheck, RuleIssue, RuleReport
from layauto_v2.domain.artifacts import ExportError
from layauto_v2.domain.publication import FinalizePipelineRequest, SealedContext, Stage5Request
from layauto_v2.repository import PublicationRepository, RepositoryConflict
from w005_cases import FIXTURE, rebind, sha
from w023_cases import capture


def _assert_v2_01_real_failed_snapshot_objects_and_negative_controls(checks, required_rule: str, site, state) -> None:
    """Verify full T04 6-object path and T08 4-object node/component on a real failed snapshot, plus negative swaps."""
    assert rule_evidence(checks, required_rule, site, state)
    for rule_id, kind, wrong in (
        (BODY, 'body_to_rail', ('MN0', 'BN', 'BP.ext', 'TP.ext', 'MP.ext', 'MP')),
        (TERMINAL_GRAPH, 'terminal_relation', ('MN0', 'B', 'other_node', 'other_component')),
    ):
        changed = [dict(row) for row in checks]
        row, = (r for r in changed if r['id'] == rule_id)
        row['observations'] = [dict(o) for o in row['observations']]
        target, = (
            o for o in row['observations']
            if o['kind'] == kind and o['object_ids'][0] == 'MN0' and (rule_id == BODY or o['object_ids'][1] == 'B')
        )
        expected = target['object_ids']
        target['object_ids'] = wrong
        assert not rule_evidence(changed, required_rule, site, state)
        # Partial wrong-object swap preserving valid local record IDs (T04) or valid body node (T08).
        target['object_ids'] = (
            (*expected[:2], *wrong[2:-1], expected[-1])
            if rule_id == BODY
            else (*expected[:3], wrong[-1])
        )
        assert not rule_evidence(changed, required_rule, site, state)


def test_v2_01_stage5_wrong_rail_reuse_false_success_guard_and_enclosure_objects(tmp_path, monkeypatch):
    repo = PublicationRepository()

    # 1. Real body_wrong_rail failed snapshot: V2-01 object-path verification, reuse, replay, export guard, and false-success guard.
    wr_site = stage_sample(tmp_path / 'wr-init', 'normal')
    copyfile(FIXTURE / 'failures/body_wrong_rail/body/context.json', wr_site / 'body/context.json')
    rebind(wr_site)
    wr_body_sha = sha(wr_site / 'body/context.json')

    # Keep an identical independent directory for byte-level V2-01 verification while deleting the captured input dir.
    wr_verify_site = stage_sample(tmp_path / 'wr-verify', 'normal')
    copyfile(wr_site / 'body/context.json', wr_verify_site / 'body/context.json')
    rebind(wr_verify_site)

    wr_reuse_site = stage_sample(tmp_path / 'wr-reuse', 'normal')
    copyfile(wr_site / 'body/context.json', wr_reuse_site / 'body/context.json')
    rebind(wr_reuse_site)

    _, wr_s2 = capture(repo, wr_site, 'wr-init', lineage='wr-lineage', budget=400)
    rmtree(wr_site)
    wr_ctx = pipeline.publish_stage2(repo, wr_s2)
    assert isinstance(wr_ctx, SealedContext)
    wr_head = repo.read(wr_ctx.head_ref)
    wr_snap = repo.read(wr_head.snapshot_ref)

    wr_s5 = Stage5Request.from_sealed(repo.load_attempt('wr-init'), wr_ctx, idempotency_key='wr-close-1')
    with patch.object(constraints, 'check_rules', wraps=constraints.check_rules) as checker:
        wr_closure = pipeline.run_stage5(repo, wr_s5)
    assert checker.call_count == 1
    assert checker.call_args_list[0].args[0].version.snapshot_ref == wr_head.snapshot_ref

    wr_rec = repo.read(wr_closure.run_record_ref)
    assert wr_rec.status == 'sealed_no_publication' and wr_rec.rule_ref is not None
    wr_audit = repo.read(wr_rec.rule_ref)
    assert [i.code for i in wr_audit.issues] == ['BodyTargetRailMismatch', 'RuleViolation']
    assert wr_audit.issues[0].sources[0].field == '/associations/0/expected_semantic_rail'
    wr_fail = repo.read(wr_rec.failure_ref)
    assert (wr_fail.stage, wr_fail.code, wr_fail.source.field, wr_fail.source.sha256) == (
        'stage5', 'BodyTargetRailMismatch', '/associations/0/expected_semantic_rail', wr_body_sha,
    )

    _assert_v2_01_real_failed_snapshot_objects_and_negative_controls(
        wr_audit.checks, BODY, wr_verify_site, wr_snap.state
    )

    before_exp = repo.snapshot()
    with pytest.raises(ExportError) as wr_exp_err:
        pipeline.export_core_artifacts(repo, 'wr-init', 'wr-no-export')
    assert wr_exp_err.value.code == 'RunNotExportable' and repo.snapshot() == before_exp

    wr_fin = FinalizePipelineRequest.from_closed(repo.load_attempt('wr-init'), idempotency_key='wr-fin-1')
    wr_term = pipeline.finalize_pipeline(repo, wr_fin)
    assert wr_term.deployment_disposition == 'reject' and wr_term.manifest_ref is None

    # Cross-run reuse on body_wrong_rail (Stage 5) with disk inputs deleted after capture:
    _, wr_reuse_s2 = capture(repo, wr_reuse_site, 'wr-reuse', lineage='wr-lineage', head=wr_ctx.head_ref.id, budget=400)
    rmtree(wr_reuse_site)
    before_reuse = repo.snapshot()
    wr_reuse_ctx = pipeline.publish_stage2(repo, wr_reuse_s2)
    assert isinstance(wr_reuse_ctx, SealedContext) and wr_reuse_ctx.head_ref == wr_ctx.head_ref
    assert Counter(ref.kind for ref in set(repo.snapshot().content_refs) - set(before_reuse.content_refs)) == Counter({
        'attempt': 1, 'sealed_context': 1,
    })

    wr_reuse_s5 = Stage5Request.from_sealed(repo.load_attempt('wr-reuse'), wr_reuse_ctx, idempotency_key='wr-close-2')
    wr_reuse_closure = pipeline.run_stage5(repo, wr_reuse_s5)
    wr_reuse_rec = repo.read(wr_reuse_closure.run_record_ref)
    assert wr_reuse_rec.status == 'sealed_no_publication'
    assert repo.read(wr_reuse_rec.failure_ref).code == 'BodyTargetRailMismatch'
    with pytest.raises(ExportError) as wr_reuse_exp:
        pipeline.export_core_artifacts(repo, 'wr-reuse', 'wr-reuse-no-export')
    assert wr_reuse_exp.value.code == 'RunNotExportable'
    wr_reuse_fin = FinalizePipelineRequest.from_closed(repo.load_attempt('wr-reuse'), idempotency_key='wr-fin-2')
    wr_reuse_term = pipeline.finalize_pipeline(repo, wr_reuse_fin)
    assert wr_reuse_term.deployment_disposition == 'reject'

    settled = repo.snapshot()
    assert pipeline.publish_stage2(repo, wr_reuse_s2) == wr_reuse_ctx
    assert pipeline.run_stage5(repo, wr_reuse_s5) == wr_reuse_closure
    assert pipeline.finalize_pipeline(repo, wr_reuse_fin) == wr_reuse_term
    assert repo.snapshot() == settled

    # R5 prepare_stage5 false-success guard: (a) injected same-version all-pass report, (b) missing evidence + independent exception.
    _, guard_pass_s2 = capture(repo, wr_verify_site, 'wr-guard-pass', lineage='wr-lineage', head=wr_ctx.head_ref.id, budget=400)
    guard_pass_ctx = pipeline.publish_stage2(repo, guard_pass_s2)
    assert isinstance(guard_pass_ctx, SealedContext)
    guard_pass_s5 = Stage5Request.from_sealed(repo.load_attempt('wr-guard-pass'), guard_pass_ctx, idempotency_key='gp-close')

    with monkeypatch.context() as mp:
        def _forged_all_pass(view):
            return RuleReport(
                view.version,
                view.catalog,
                tuple(RuleCheck(rule, 'pass') for rule in view.catalog.rules),
            )

        mp.setattr(constraints, 'check_rules', _forged_all_pass)
        gp_closure = pipeline.run_stage5(repo, guard_pass_s5)

    gp_rec = repo.read(gp_closure.run_record_ref)
    assert gp_rec.status == 'sealed_no_publication'
    gp_audit = repo.read(gp_rec.rule_ref)
    assert all(row['status'] == 'pass' for row in gp_audit.checks)
    assert [i.code for i in gp_audit.issues] == ['BodyTargetRailMismatch', 'InconsistentExternalBodyAudit']
    with pytest.raises(ExportError) as gp_exp:
        pipeline.export_core_artifacts(repo, 'wr-guard-pass', 'gp-no-export')
    assert gp_exp.value.code == 'RunNotExportable'

    _, guard_err_s2 = capture(repo, wr_verify_site, 'wr-guard-err', lineage='wr-lineage', head=wr_ctx.head_ref.id, budget=400)
    guard_err_ctx = pipeline.publish_stage2(repo, guard_err_s2)
    assert isinstance(guard_err_ctx, SealedContext)
    guard_err_s5 = Stage5Request.from_sealed(repo.load_attempt('wr-guard-err'), guard_err_ctx, idempotency_key='ge-close')

    with monkeypatch.context() as mp:
        def _forged_missing_evidence_with_error(view):
            t04_rule = next(r for r in view.catalog.rules if r.id == BODY)
            err = RuleIssue('PredicateExecutionError', 'injected T04 fault', t04_rule.source)
            return RuleReport(
                view.version,
                view.catalog,
                tuple(
                    RuleCheck(
                        rule,
                        'indeterminate' if rule.id == BODY else 'pass',
                        issue=err if rule.id == BODY else None,
                        policy_action='indeterminate_then_reject' if rule.id == BODY else None,
                    )
                    for rule in view.catalog.rules
                ),
            )

        mp.setattr(constraints, 'check_rules', _forged_missing_evidence_with_error)
        ge_closure = pipeline.run_stage5(repo, guard_err_s5)

    ge_rec = repo.read(ge_closure.run_record_ref)
    assert ge_rec.status == 'sealed_no_publication'
    ge_audit = repo.read(ge_rec.rule_ref)
    assert [i.code for i in ge_audit.issues] == [
        'PredicateExecutionError',
        'BodyTargetRailMismatch',
        'InconsistentExternalBodyAudit',
    ]

    # Rebind body to normal on wr-lineage old head -> BindingConflict.
    clean_site = stage_sample(tmp_path / 'wr-rebound-clean', 'normal')
    _, clean_reb_s2 = capture(repo, clean_site, 'wr-rebound', lineage='wr-lineage', head=wr_ctx.head_ref.id, budget=400)
    before_reb = repo.snapshot()
    with pytest.raises(RepositoryConflict) as reb_exc:
        pipeline.publish_stage2(repo, clean_reb_s2)
    assert reb_exc.value.code == 'BindingConflict' and repo.snapshot() == before_reb

    # 2. Real body_enclosure failed snapshot: V2-01 independent full object-path & node/component proof + negative controls.
    enc_site = stage_sample(tmp_path / 'enc-init', 'normal')
    copyfile(FIXTURE / 'failures/body_enclosure/body/context.json', enc_site / 'body/context.json')
    rebind(enc_site)
    _, enc_s2 = capture(repo, enc_site, 'enc-init', lineage='enc-lineage', budget=400)
    enc_ctx = pipeline.publish_stage2(repo, enc_s2)
    assert isinstance(enc_ctx, SealedContext)
    enc_head = repo.read(enc_ctx.head_ref)
    enc_snap = repo.read(enc_head.snapshot_ref)

    enc_s5 = Stage5Request.from_sealed(repo.load_attempt('enc-init'), enc_ctx, idempotency_key='enc-close')
    with patch.object(constraints, 'check_rules', wraps=constraints.check_rules) as enc_checker:
        enc_closure = pipeline.run_stage5(repo, enc_s5)
    assert enc_checker.call_count == 1
    enc_rec = repo.read(enc_closure.run_record_ref)
    assert enc_rec.status == 'sealed_no_publication' and enc_rec.rule_ref is not None
    enc_audit = repo.read(enc_rec.rule_ref)
    assert [i.code for i in enc_audit.issues] == ['BodyTapEnclosureFailure', 'RuleViolation']
    _assert_v2_01_real_failed_snapshot_objects_and_negative_controls(
        enc_audit.checks, CONTACT_ENCLOSURE, enc_site, enc_snap.state
    )


def test_c15_combined_with_wrong_rail_seals_v0_and_retains_both_t04_and_t05_violations(tmp_path):
    site = stage_sample(tmp_path / 'c15-wr', 'c15')
    copyfile(FIXTURE / 'failures/body_wrong_rail/body/context.json', site / 'body/context.json')
    rebind(site)
    stream = read_rectangles(site / 'source.gds')
    assert stream[1648][2][0] - stream[2096][2][0] <= 3  # VIA0 at 2096 vs LI at 1648 (-3 nm margin)

    repo = PublicationRepository()
    _, s2 = capture(repo, site, 'c15-wr', lineage='c15-wr', budget=400)
    sealed = pipeline.publish_stage2(repo, s2)
    assert isinstance(sealed, SealedContext)

    s5 = Stage5Request.from_sealed(repo.load_attempt('c15-wr'), sealed, idempotency_key='close')
    with patch.object(constraints, 'check_rules', wraps=constraints.check_rules) as checker:
        closure = pipeline.run_stage5(repo, s5)
    assert checker.call_count == 1
    rec = repo.read(closure.run_record_ref)
    assert rec.status == 'sealed_no_publication' and rec.rule_ref is not None
    audit = repo.read(rec.rule_ref)
    violated = {row['id']: row for row in audit.checks if row['status'] != 'pass'}
    assert set(violated) == {BODY, CONTACT_ENCLOSURE}

    t04_obs, = (o for o in violated[BODY]['observations'] if o['kind'] == 'body_to_rail' and o['status'] == 'violation')
    assert t04_obs['facts']['claim'] == 'VDD' and t04_obs['facts']['observed_nets'] == ('VSS',)

    t05_obs, = (o for o in violated[CONTACT_ENCLOSURE]['observations'] if o['status'] == 'violation')
    assert t05_obs['kind'] == 'local_enclosure'
    assert (t05_obs['sources'][0]['byte_offset'], t05_obs['sources'][1]['byte_offset']) == (2096, 1648)
    assert min(t05_obs['facts']['margins_nm']) == -3 and t05_obs['facts']['threshold_nm'] == 1

    assert [i.code for i in audit.issues] == [
        'BodyTargetRailMismatch',
        'RuleViolation',
        'RuleViolation',
    ]
    with pytest.raises(ExportError) as exp_err:
        pipeline.export_core_artifacts(repo, 'c15-wr', 'no-export')
    assert exp_err.value.code == 'RunNotExportable'
