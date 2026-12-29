"""W035 Stage 5 rule attribution, V2-01 real failed-snapshot full object-path proofs, C15 + wrong-rail coexistence, and false-success guard."""
from __future__ import annotations

from collections import Counter
from dataclasses import replace
from shutil import copyfile, copytree, rmtree
from unittest.mock import patch

import pytest

from docs.tasks.W022.review_probe import read_rectangles
from docs.tasks.W027.example import stage_sample
from docs.tasks.W035.check_body import BODY, CONTACT_ENCLOSURE, TERMINAL_GRAPH, rule_evidence
from layauto_v2 import constraints, pipeline
from layauto_v2.constraints.result import RuleCheck, RuleIssue, RuleReport
from layauto_v2.domain.artifacts import ExportError
from layauto_v2.domain.publication import (
    FinalizePipelineRequest,
    PublicationUnavailable,
    SealedContext,
    Stage5Request,
)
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
    base_normal = stage_sample(tmp_path / 'base-normal', 'normal')

    # 1. Real body_wrong_rail failed snapshot: V2-01 object-path verification, reuse, replay, export guard, and false-success guard.
    wr_site = copytree(base_normal, tmp_path / 'wr-init')
    copyfile(FIXTURE / 'failures/body_wrong_rail/body/context.json', wr_site / 'body/context.json')
    rebind(wr_site)
    wr_body_sha = sha(wr_site / 'body/context.json')

    # Keep an identical independent directory for byte-level V2-01 verification while deleting the captured input dir.
    wr_verify_site = copytree(wr_site, tmp_path / 'wr-verify')
    wr_reuse_site = copytree(wr_site, tmp_path / 'wr-reuse')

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

    # CR4 (a): Conflicting same-key different-content idempotency requests on body_wrong_rail across Stage 2, 5, and 6.
    with pytest.raises(RepositoryConflict) as wr_idem_s2:
        pipeline.publish_stage2(repo, replace(wr_reuse_s2, fragment_budget=401))
    assert wr_idem_s2.value.code == 'IdempotencyConflict'
    with pytest.raises(RepositoryConflict) as wr_idem_s5:
        pipeline.run_stage5(repo, replace(wr_reuse_s5, expected_revision=wr_reuse_s5.expected_revision + 1))
    assert wr_idem_s5.value.code == 'IdempotencyConflict'
    with pytest.raises(RepositoryConflict) as wr_idem_s6:
        pipeline.finalize_pipeline(repo, replace(wr_reuse_fin, expected_revision=wr_reuse_fin.expected_revision + 1))
    assert wr_idem_s6.value.code == 'IdempotencyConflict'
    assert repo.snapshot() == settled

    # CR4 (b): Switch fault injection (.before_switch rollback + retry, and .after_switch lost-response replay)
    # on body_wrong_rail across Stage 2, Stage 5, and Stage 6.
    _, wr_fault_s2 = capture(
        repo, wr_verify_site, 'wr-fault', lineage='wr-lineage', head=wr_ctx.head_ref.id, budget=400
    )
    before_wr_fault_s2 = repo.snapshot()
    with monkeypatch.context() as mp:
        def _fail_s2_before(point: str) -> None:
            if point.endswith('.before_switch'):
                raise OSError('simulated wr stage2 before_switch failure')

        mp.setattr(repo, '_fault_injector', _fail_s2_before)
        with pytest.raises(OSError, match='simulated wr stage2 before_switch failure'):
            pipeline.publish_stage2(repo, wr_fault_s2)
    assert repo.snapshot() == before_wr_fault_s2 and repo.load_attempt('wr-fault').context_ref is None

    with monkeypatch.context() as mp:
        def _fail_s2_after(point: str) -> None:
            if point.endswith('.after_switch'):
                raise OSError('simulated wr stage2 after_switch response loss')

        mp.setattr(repo, '_fault_injector', _fail_s2_after)
        with pytest.raises(OSError, match='simulated wr stage2 after_switch response loss'):
            pipeline.publish_stage2(repo, wr_fault_s2)
    wr_fault_ctx = pipeline.publish_stage2(repo, wr_fault_s2)
    assert isinstance(wr_fault_ctx, SealedContext) and wr_fault_ctx.head_ref == wr_ctx.head_ref

    wr_fault_s5 = Stage5Request.from_sealed(repo.load_attempt('wr-fault'), wr_fault_ctx, idempotency_key='wr-fault-close')
    before_wr_fault_s5 = repo.snapshot()
    with monkeypatch.context() as mp:
        def _fail_s5_before(point: str) -> None:
            if point.endswith('.before_switch'):
                raise OSError('simulated wr stage5 before_switch failure')

        mp.setattr(repo, '_fault_injector', _fail_s5_before)
        with pytest.raises(OSError, match='simulated wr stage5 before_switch failure'):
            pipeline.run_stage5(repo, wr_fault_s5)
    assert repo.snapshot() == before_wr_fault_s5 and repo.load_attempt('wr-fault').phase == 'sealed_open'

    with monkeypatch.context() as mp:
        def _fail_s5_after(point: str) -> None:
            if point.endswith('.after_switch'):
                raise OSError('simulated wr stage5 after_switch response loss')

        mp.setattr(repo, '_fault_injector', _fail_s5_after)
        with pytest.raises(OSError, match='simulated wr stage5 after_switch response loss'):
            pipeline.run_stage5(repo, wr_fault_s5)
    wr_fault_closure = pipeline.run_stage5(repo, wr_fault_s5)
    wr_fault_rec = repo.read(wr_fault_closure.run_record_ref)
    assert wr_fault_rec.status == 'sealed_no_publication'
    assert repo.read(wr_fault_rec.failure_ref).code == 'BodyTargetRailMismatch'

    wr_fault_fin = FinalizePipelineRequest.from_closed(repo.load_attempt('wr-fault'), idempotency_key='wr-fault-fin')
    before_wr_fault_s6 = repo.snapshot()
    with monkeypatch.context() as mp:
        def _fail_s6_before(point: str) -> None:
            if point.endswith('.before_switch'):
                raise OSError('simulated wr stage6 before_switch failure')

        mp.setattr(repo, '_fault_injector', _fail_s6_before)
        s6_unavail = pipeline.finalize_pipeline(repo, wr_fault_fin)
    assert isinstance(s6_unavail, PublicationUnavailable)
    assert s6_unavail.operation == 'finalize_pipeline'
    assert 'simulated wr stage6 before_switch failure' in s6_unavail.message
    assert repo.snapshot() == before_wr_fault_s6 and repo.read_terminal('wr-fault') is None

    with monkeypatch.context() as mp:
        def _fail_s6_after(point: str) -> None:
            if point.endswith('.after_switch'):
                raise OSError('simulated wr stage6 after_switch response loss')

        mp.setattr(repo, '_fault_injector', _fail_s6_after)
        wr_fault_recovered = pipeline.finalize_pipeline(repo, wr_fault_fin)
    settled_fault_s6 = repo.snapshot()
    wr_fault_term = pipeline.finalize_pipeline(repo, wr_fault_fin)
    assert wr_fault_recovered == wr_fault_term
    assert wr_fault_term.deployment_disposition == 'reject' and wr_fault_term.manifest_ref is None
    assert repo.snapshot() == settled_fault_s6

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
    clean_site = copytree(base_normal, tmp_path / 'wr-rebound-clean')
    _, clean_reb_s2 = capture(repo, clean_site, 'wr-rebound', lineage='wr-lineage', head=wr_ctx.head_ref.id, budget=400)
    before_reb = repo.snapshot()
    with pytest.raises(RepositoryConflict) as reb_exc:
        pipeline.publish_stage2(repo, clean_reb_s2)
    assert reb_exc.value.code == 'BindingConflict' and repo.snapshot() == before_reb

    # R2-02 (b) & (c): Wrong physical object sources on T04.body (keeping file SHA-256s, measurements, and violation status unchanged).
    from layauto_v2.domain.source_location import ref_from_location

    real_check_rules = constraints.check_rules

    # R2-02 (b): T04 TN.ext source replaced with TP.ext's real /shapes/{idx} source.
    _, r2_tp_s2 = capture(
        repo, wr_verify_site, 'wr-r2-tp-src', lineage='wr-lineage', head=wr_ctx.head_ref.id, budget=400
    )
    r2_tp_ctx = pipeline.publish_stage2(repo, r2_tp_s2)
    assert isinstance(r2_tp_ctx, SealedContext)
    r2_tp_s5 = Stage5Request.from_sealed(
        repo.load_attempt('wr-r2-tp-src'), r2_tp_ctx, idempotency_key='r2-tp-close'
    )
    with monkeypatch.context() as mp:
        def _tp_ext_source_on_t04(view):
            orig = real_check_rules(view)
            body_ev = view.snapshot.state['body']['binding']['body_evidence']
            ext_origin = ref_from_location(body_ev['sources'][0])
            tp_idx = next(i for i, s in enumerate(body_ev['payload']['shapes']) if s['id'] == 'TP.ext')
            tp_src = replace(ext_origin, field=f'/shapes/{tp_idx}')
            new_checks = []
            for chk in orig.checks:
                if chk.rule.id != BODY:
                    new_checks.append(chk)
                    continue
                new_obs = []
                for obs in chk.observations:
                    if obs.kind == 'body_to_rail' and obs.status == 'violation':
                        assert obs.sources[4].uri == tp_src.uri and obs.sources[4].sha256 == tp_src.sha256
                        assert obs.sources[4].field != tp_src.field
                        srcs = list(obs.sources)
                        srcs[4] = tp_src
                        new_obs.append(replace(obs, sources=tuple(srcs)))
                    else:
                        new_obs.append(obs)
                new_checks.append(replace(chk, observations=tuple(new_obs)))
            return replace(orig, checks=tuple(new_checks))

        mp.setattr(constraints, 'check_rules', _tp_ext_source_on_t04)
        r2_tp_closure = pipeline.run_stage5(repo, r2_tp_s5)

    r2_tp_rec = repo.read(r2_tp_closure.run_record_ref)
    assert r2_tp_rec.status == 'sealed_no_publication' and r2_tp_rec.rule_ref is not None
    r2_tp_audit = repo.read(r2_tp_rec.rule_ref)
    assert [i.code for i in r2_tp_audit.issues] == [
        'RuleViolation',
        'BodyTargetRailMismatch',
        'InconsistentExternalBodyAudit',
    ]
    assert r2_tp_audit.issues[-1].sources[0].field == '/checks/external_body_issues'

    # R2-02 (c): T04 local GDS record offset 176 replaced with real GDS record at offset 240.
    _, r2_gds_s2 = capture(
        repo, wr_verify_site, 'wr-r2-gds-240', lineage='wr-lineage', head=wr_ctx.head_ref.id, budget=400
    )
    r2_gds_ctx = pipeline.publish_stage2(repo, r2_gds_s2)
    assert isinstance(r2_gds_ctx, SealedContext)
    r2_gds_s5 = Stage5Request.from_sealed(
        repo.load_attempt('wr-r2-gds-240'), r2_gds_ctx, idempotency_key='r2-gds-close'
    )
    with monkeypatch.context() as mp:
        def _gds_offset_240_on_t04(view):
            orig = real_check_rules(view)
            rec_240_src = next(
                ref_from_location(r['source'])
                for r in view.snapshot.state['geometry']['records'].values()
                if r['source']['byte_offset'] == 240
            )
            new_checks = []
            for chk in orig.checks:
                if chk.rule.id != BODY:
                    new_checks.append(chk)
                    continue
                new_obs = []
                for obs in chk.observations:
                    if obs.kind == 'body_to_rail' and obs.status == 'violation':
                        assert obs.sources[1].byte_offset == 176
                        assert obs.sources[1].uri == rec_240_src.uri
                        assert obs.sources[1].sha256 == rec_240_src.sha256
                        srcs = list(obs.sources)
                        srcs[1] = rec_240_src
                        new_obs.append(replace(obs, sources=tuple(srcs)))
                    else:
                        new_obs.append(obs)
                new_checks.append(replace(chk, observations=tuple(new_obs)))
            return replace(orig, checks=tuple(new_checks))

        mp.setattr(constraints, 'check_rules', _gds_offset_240_on_t04)
        r2_gds_closure = pipeline.run_stage5(repo, r2_gds_s5)

    r2_gds_rec = repo.read(r2_gds_closure.run_record_ref)
    assert r2_gds_rec.status == 'sealed_no_publication' and r2_gds_rec.rule_ref is not None
    r2_gds_audit = repo.read(r2_gds_rec.rule_ref)
    assert [i.code for i in r2_gds_audit.issues] == [
        'RuleViolation',
        'BodyTargetRailMismatch',
        'InconsistentExternalBodyAudit',
    ]
    assert r2_gds_audit.issues[-1].sources[0].field == '/checks/external_body_issues'


def test_v2_01_stage5_enclosure_objects_cr3_and_r2_02_btap_source(tmp_path, monkeypatch):
    """Real body_enclosure failed snapshot: V2-01 object-path proof, CR3 cleared measurements, and R2-02(a) BTAP_N -> BTAP_P source swap."""
    from layauto_v2.domain.codec import FrozenMap
    from layauto_v2.domain.source_location import ref_from_location

    repo = PublicationRepository()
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

    # CR3: Clearing actual margins_nm and threshold_nm on T05's violating observation must append InconsistentExternalBodyAudit.
    _, enc_cr3_s2 = capture(
        repo, enc_site, 'enc-cr3-cleared', lineage='enc-lineage', head=enc_ctx.head_ref.id, budget=400
    )
    enc_cr3_ctx = pipeline.publish_stage2(repo, enc_cr3_s2)
    assert isinstance(enc_cr3_ctx, SealedContext)
    enc_cr3_s5 = Stage5Request.from_sealed(repo.load_attempt('enc-cr3-cleared'), enc_cr3_ctx, idempotency_key='cr3-close')
    real_check_rules = constraints.check_rules

    with monkeypatch.context() as mp:
        def _cleared_t05_measurements(view):
            orig = real_check_rules(view)
            new_checks = []
            for chk in orig.checks:
                if chk.rule.id != CONTACT_ENCLOSURE:
                    new_checks.append(chk)
                    continue
                new_obs = tuple(
                    replace(
                        obs,
                        facts=FrozenMap({**dict(obs.facts), 'margins_nm': None, 'threshold_nm': None}),
                    ) if obs.kind == 'external_enclosure' and obs.status == 'violation'
                    else obs
                    for obs in chk.observations
                )
                new_checks.append(replace(chk, observations=new_obs))
            return replace(orig, checks=tuple(new_checks))

        mp.setattr(constraints, 'check_rules', _cleared_t05_measurements)
        enc_cr3_closure = pipeline.run_stage5(repo, enc_cr3_s5)

    enc_cr3_rec = repo.read(enc_cr3_closure.run_record_ref)
    assert enc_cr3_rec.status == 'sealed_no_publication' and enc_cr3_rec.rule_ref is not None
    enc_cr3_audit = repo.read(enc_cr3_rec.rule_ref)
    assert [i.code for i in enc_cr3_audit.issues] == [
        'RuleViolation',
        'BodyTapEnclosureFailure',
        'InconsistentExternalBodyAudit',
    ]
    assert enc_cr3_audit.issues[-1].sources[0].field == '/checks/external_body_issues'
    with pytest.raises(ExportError) as enc_cr3_exp:
        pipeline.export_core_artifacts(repo, 'enc-cr3-cleared', 'cr3-no-export')
    assert enc_cr3_exp.value.code == 'RunNotExportable'

    # R2-02 (a): T05 BTAP_N electrical_connects source replaced with BTAP_P's real electrical_connects source.
    _, r2_t05_s2 = capture(
        repo, enc_site, 'enc-r2-btap-p-src', lineage='enc-lineage', head=enc_ctx.head_ref.id, budget=400
    )
    r2_t05_ctx = pipeline.publish_stage2(repo, r2_t05_s2)
    assert isinstance(r2_t05_ctx, SealedContext)
    r2_t05_s5 = Stage5Request.from_sealed(
        repo.load_attempt('enc-r2-btap-p-src'), r2_t05_ctx, idempotency_key='r2-t05-close'
    )
    with monkeypatch.context() as mp:
        def _btap_p_source_on_t05(view):
            orig = real_check_rules(view)
            btap_p_pol = ref_from_location(view.snapshot.state['layers']['BTAP_P']['policy']['source'])
            btap_p_pair_src = replace(btap_p_pol, field=f'{btap_p_pol.field}/electrical_connects')
            new_checks = []
            for chk in orig.checks:
                if chk.rule.id != CONTACT_ENCLOSURE:
                    new_checks.append(chk)
                    continue
                new_obs = []
                for obs in chk.observations:
                    if obs.kind == 'external_enclosure' and obs.facts.get('connector_layer') == 'BTAP_N':
                        assert obs.sources[2].uri == btap_p_pair_src.uri
                        assert obs.sources[2].sha256 == btap_p_pair_src.sha256
                        assert obs.sources[2].field != btap_p_pair_src.field
                        srcs = list(obs.sources)
                        srcs[2] = btap_p_pair_src
                        new_obs.append(replace(obs, sources=tuple(srcs)))
                    else:
                        new_obs.append(obs)
                new_checks.append(replace(chk, observations=tuple(new_obs)))
            return replace(orig, checks=tuple(new_checks))

        mp.setattr(constraints, 'check_rules', _btap_p_source_on_t05)
        r2_t05_closure = pipeline.run_stage5(repo, r2_t05_s5)

    r2_t05_rec = repo.read(r2_t05_closure.run_record_ref)
    assert r2_t05_rec.status == 'sealed_no_publication' and r2_t05_rec.rule_ref is not None
    r2_t05_audit = repo.read(r2_t05_rec.rule_ref)
    assert [i.code for i in r2_t05_audit.issues] == [
        'RuleViolation',
        'InconsistentRuleResult',
        'InconsistentRuleResult',
        'BodyTapEnclosureFailure',
        'InconsistentExternalBodyAudit',
    ]
    assert r2_t05_audit.issues[-1].sources[0].field == '/checks/external_body_issues'
    with pytest.raises(ExportError) as r2_t05_exp:
        pipeline.export_core_artifacts(repo, 'enc-r2-btap-p-src', 'r2-t05-no-export')
    assert r2_t05_exp.value.code == 'RunNotExportable'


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
