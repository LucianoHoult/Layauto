"""W035 Stage 4 planning attribution, cross-run reuse/replay, snapshot tamper guards, C13/C16 preservation, and normal control."""
from __future__ import annotations

from collections import Counter
from dataclasses import replace
from shutil import copyfile, rmtree
from unittest.mock import patch

import pytest

from docs.tasks.W027.example import stage_sample
from layauto_v2 import constraints, pipeline
from layauto_v2.domain.artifacts import ExportError
from layauto_v2.domain.codec import FrozenMap
from layauto_v2.domain.publication import (
    BaselineSnapshot,
    FinalizePipelineRequest,
    InitializationEvent,
    SealedContext,
    SnapshotDiagnosticError,
    Stage5Request,
    StateHead,
)
from layauto_v2.domain.publication_codec import content_ref, decode_record, encode_record
from layauto_v2.repository import PublicationRepository, RepositoryConflict
from w005_cases import FIXTURE, rebind, sha
from w023_cases import capture


def _replace_snapshot_in_repo(repo: PublicationRepository, head_ref, new_state: FrozenMap):
    """Build a recomputed-SHA snapshot + event + head + context chain in a detached repo root for tamper testing."""
    head = repo.read(head_ref)
    old_snap = repo.read(head.snapshot_ref)
    new_snap = replace(old_snap, state=new_state)
    new_snap_ref = content_ref(new_snap)
    old_event = repo.read(head.event_ref)
    new_event = replace(old_event, snapshot_ref=new_snap_ref)
    new_event_ref = content_ref(new_event)
    new_head = replace(head, snapshot_ref=new_snap_ref, event_ref=new_event_ref)
    new_head_ref = content_ref(new_head)
    return new_snap, new_snap_ref, new_event, new_event_ref, new_head, new_head_ref


def test_normal_control_keeps_clean_snapshot_and_wrong_type_reuses_replays_and_blocks_tampering(tmp_path, monkeypatch):
    repo = PublicationRepository()

    # 1. Normal control: no external_body_issues key, no_change, empty ECO, 3 core artifacts, requires_review.
    normal_site = stage_sample(tmp_path / 'normal', 'normal')
    _, normal_s2 = capture(repo, normal_site, 'normal-run', lineage='normal-lineage', budget=400)
    normal_ctx = pipeline.publish_stage2(repo, normal_s2)
    assert isinstance(normal_ctx, SealedContext)
    normal_head = repo.read(normal_ctx.head_ref)
    normal_snap = repo.read(normal_head.snapshot_ref)
    assert 'external_body_issues' not in normal_snap.state['checks']
    assert content_ref(decode_record(encode_record(normal_snap))) == normal_head.snapshot_ref

    normal_s5 = Stage5Request.from_sealed(repo.load_attempt('normal-run'), normal_ctx, idempotency_key='close-normal')
    normal_closure = pipeline.run_stage5(repo, normal_s5)
    normal_record = repo.read(normal_closure.run_record_ref)
    assert normal_record.status == 'no_change' and normal_record.ordered_commit_ids == ()
    normal_manifest = pipeline.export_core_artifacts(repo, 'normal-run', 'exp-normal')
    assert len(normal_manifest.objects) == 3
    normal_validation = pipeline.validate_core_artifacts(repo, 'normal-run', normal_manifest.uri)
    normal_reporting = pipeline.report_success(repo, 'normal-run', normal_manifest.uri, normal_validation, 'rep-normal')
    normal_terminal = pipeline.finalize_pipeline(
        repo,
        FinalizePipelineRequest.from_closed(
            repo.load_attempt('normal-run'),
            idempotency_key='fin-normal',
            manifest=normal_manifest,
            validation=normal_validation,
            reporting=normal_reporting,
        ),
    )
    assert normal_terminal.deployment_disposition == 'requires_review'
    assert normal_terminal.ordered_commit_ids == ()
    assert normal_terminal.manifest_ref is not None

    # 2. Stage 4 wrong-type initial seal + post-capture disk deletion + wire roundtrip + causal primary attribution.
    wt_site = stage_sample(tmp_path / 'wrong-type', 'normal')
    copyfile(FIXTURE / 'failures/body_wrong_type/body/context.json', wt_site / 'body/context.json')
    rebind(wt_site)
    wt_body_sha = sha(wt_site / 'body/context.json')

    # Stage a reuse copy before deleting the initial disk site after capture.
    wt_reuse_site = stage_sample(tmp_path / 'wrong-type-reuse', 'normal')
    copyfile(wt_site / 'body/context.json', wt_reuse_site / 'body/context.json')
    rebind(wt_reuse_site)

    before_init = repo.snapshot()
    _, init_s2 = capture(repo, wt_site, 'wt-init', lineage='wt-lineage', budget=400)
    rmtree(wt_site)
    assert not wt_site.exists()

    init_ctx = pipeline.publish_stage2(repo, init_s2)
    assert isinstance(init_ctx, SealedContext)
    after_init = repo.snapshot()
    init_added = Counter(ref.kind for ref in set(after_init.content_refs) - set(before_init.content_refs))
    assert init_added['snapshot'] == 1
    assert init_added['initialization_event'] == 1
    assert init_added['state_head'] == 1
    assert init_added['sealed_context'] == 1

    wt_head = repo.read(init_ctx.head_ref)
    wt_snap = repo.read(wt_head.snapshot_ref)
    assert content_ref(decode_record(encode_record(wt_snap))) == wt_head.snapshot_ref
    with pytest.raises(TypeError):
        wt_snap.state['checks']['external_body_issues']['items'] = ()  # type: ignore[index]

    init_s5 = Stage5Request.from_sealed(repo.load_attempt('wt-init'), init_ctx, idempotency_key='wt-close-1')
    with patch.object(constraints, 'check_rules', wraps=constraints.check_rules) as checker:
        init_closure = pipeline.run_stage5(repo, init_s5)
    assert checker.call_count == 0

    init_rec = repo.read(init_closure.run_record_ref)
    assert init_rec.status == 'sealed_no_publication' and init_rec.rule_ref is None
    init_plan = repo.read(init_rec.planning_ref)
    assert [i.code for i in init_plan.issues] == [
        'BodyTypeMismatch',
        'BodyUniqueMatchFailure',
        'MissingExtractionFact',
    ]
    assert [i.sources[0].field for i in init_plan.issues[:2]] == [
        '/associations/0',
        '/shapes/4',
    ]
    init_fail = repo.read(init_rec.failure_ref)
    assert init_fail.stage == 'stage4' and init_fail.code == 'BodyTypeMismatch'
    assert (init_fail.source.uri, init_fail.source.field, init_fail.source.sha256) == (
        'body/context.json', '/associations/0', wt_body_sha,
    )

    # R6: Public export refused at stage5_closed before Stage 6 finalization; smuggled manifest conflicts.
    snap_before_export = repo.snapshot()
    with pytest.raises(ExportError) as exp_err:
        pipeline.export_core_artifacts(repo, 'wt-init', 'forbidden-wt-init')
    assert exp_err.value.code == 'RunNotExportable'
    assert repo.snapshot() == snap_before_export

    smuggled = FinalizePipelineRequest.from_closed(
        repo.load_attempt('wt-init'),
        idempotency_key='wt-smuggle',
        manifest=normal_manifest,
        validation=normal_validation,
        reporting=normal_reporting,
    )
    with pytest.raises(RepositoryConflict) as smuggle_err:
        pipeline.finalize_pipeline(repo, smuggled)
    assert smuggle_err.value.code == 'BindingConflict'
    assert repo.snapshot() == snap_before_export

    init_fin_req = FinalizePipelineRequest.from_closed(repo.load_attempt('wt-init'), idempotency_key='wt-fin-1')
    init_term = pipeline.finalize_pipeline(repo, init_fin_req)
    assert init_term.deployment_disposition == 'reject'
    assert init_term.final_snapshot_ref == wt_head.snapshot_ref
    assert init_term.ordered_commit_ids == ()
    assert init_term.manifest_ref is None and init_term.validation_ref is None and init_term.reporting_ref is None
    assert init_rec.failure_ref in init_term.failure_refs
    with pytest.raises(ExportError) as post_term_err:
        pipeline.export_core_artifacts(repo, 'wt-init', 'after-terminal')
    assert post_term_err.value.code == 'RunNotClosed'

    # 3. Cross-run reuse on body_wrong_type: adds only attempt + sealed_context relative to InputsReady.
    _, reuse_s2 = capture(repo, wt_reuse_site, 'wt-reuse', lineage='wt-lineage', head=init_ctx.head_ref.id, budget=400)
    rmtree(wt_reuse_site)
    before_reuse_s2 = repo.snapshot()

    # Fault injection before switch leaves repository untouched.
    with monkeypatch.context() as mp:
        def _boom(_point: str) -> None:
            raise OSError('simulated switch failure')

        mp.setattr(repo, '_fault_injector', _boom)
        with pytest.raises(OSError, match='simulated switch failure'):
            pipeline.publish_stage2(repo, reuse_s2)
    assert repo.snapshot() == before_reuse_s2

    reuse_ctx = pipeline.publish_stage2(repo, reuse_s2)
    assert isinstance(reuse_ctx, SealedContext) and reuse_ctx.head_ref == init_ctx.head_ref
    after_reuse_s2 = repo.snapshot()
    reuse_delta = Counter(ref.kind for ref in set(after_reuse_s2.content_refs) - set(before_reuse_s2.content_refs))
    assert reuse_delta == Counter({'attempt': 1, 'sealed_context': 1})

    reuse_s5 = Stage5Request.from_sealed(repo.load_attempt('wt-reuse'), reuse_ctx, idempotency_key='wt-close-2')
    reuse_closure = pipeline.run_stage5(repo, reuse_s5)
    reuse_rec = repo.read(reuse_closure.run_record_ref)
    assert reuse_rec.status == 'sealed_no_publication'
    assert reuse_rec.planning_ref != init_rec.planning_ref
    assert reuse_rec.failure_ref != init_rec.failure_ref
    reuse_fail = repo.read(reuse_rec.failure_ref)
    assert (reuse_fail.stage, reuse_fail.code, reuse_fail.source.field) == ('stage4', 'BodyTypeMismatch', '/associations/0')

    with pytest.raises(ExportError) as reuse_exp_err:
        pipeline.export_core_artifacts(repo, 'wt-reuse', 'forbidden-wt-reuse')
    assert reuse_exp_err.value.code == 'RunNotExportable'

    reuse_fin_req = FinalizePipelineRequest.from_closed(repo.load_attempt('wt-reuse'), idempotency_key='wt-fin-2')
    reuse_term = pipeline.finalize_pipeline(repo, reuse_fin_req)
    assert reuse_term.deployment_disposition == 'reject'

    # Replay Stage 2, 5, 6 with same key/request -> exact receipt, no new content; same key different content -> conflict.
    settled = repo.snapshot()
    assert pipeline.publish_stage2(repo, reuse_s2) == reuse_ctx
    assert pipeline.run_stage5(repo, reuse_s5) == reuse_closure
    assert pipeline.finalize_pipeline(repo, reuse_fin_req) == reuse_term
    assert repo.snapshot() == settled

    with pytest.raises(RepositoryConflict) as idem_s2:
        pipeline.publish_stage2(repo, replace(reuse_s2, fragment_budget=401))
    assert idem_s2.value.code == 'IdempotencyConflict'
    with pytest.raises(RepositoryConflict) as idem_s5:
        pipeline.run_stage5(repo, replace(reuse_s5, expected_revision=reuse_s5.expected_revision + 1))
    assert idem_s5.value.code == 'IdempotencyConflict'
    with pytest.raises(RepositoryConflict) as idem_s6:
        pipeline.finalize_pipeline(repo, replace(reuse_fin_req, expected_revision=reuse_fin_req.expected_revision + 1))
    assert idem_s6.value.code == 'IdempotencyConflict'
    assert repo.snapshot() == settled

    # Rebind body to clean normal while requesting wt-lineage's old head -> BindingConflict, head and prior terminals intact.
    rebound_site = stage_sample(tmp_path / 'wt-rebound', 'normal')
    _, rebound_s2 = capture(repo, rebound_site, 'wt-rebound', lineage='wt-lineage', head=init_ctx.head_ref.id, budget=400)
    before_rebound = repo.snapshot()
    with pytest.raises(RepositoryConflict) as reb_err:
        pipeline.publish_stage2(repo, rebound_s2)
    assert reb_err.value.code == 'BindingConflict'
    assert repo.snapshot() == before_rebound
    assert repo.load_head('wt-lineage') == init_ctx.head_ref
    assert repo.read_terminal('wt-init') == init_term
    assert repo.read_terminal('wt-reuse') == reuse_term

    # 4. R4 destructive snapshot diagnostic tampering (missing key, deleted secondary cause + recomputed SHA, reordered, wrong field, wrong SHA).
    tamper_site = stage_sample(tmp_path / 'wt-tamper', 'normal')
    copyfile(FIXTURE / 'failures/body_wrong_type/body/context.json', tamper_site / 'body/context.json')
    rebind(tamper_site)
    _, tamper_s2 = capture(repo, tamper_site, 'wt-tamper-run', lineage='wt-lineage', head=init_ctx.head_ref.id, budget=400)
    tamper_ctx = pipeline.publish_stage2(repo, tamper_s2)
    assert isinstance(tamper_ctx, SealedContext)

    orig_items = wt_snap.state['checks']['external_body_issues']['items']
    assert len(orig_items) == 2

    # Build 5 destructive state variants that still pass FrozenMap construction:
    missing_key_checks = FrozenMap({k: v for k, v in wt_snap.state['checks'].items() if k != 'external_body_issues'})
    deleted_secondary_items = (
        FrozenMap({**dict(orig_items[1]), 'ordinal': 0, 'cause_ordinals': ()}),
    )
    reordered_items = (
        FrozenMap({**dict(orig_items[1]), 'ordinal': 0, 'cause_ordinals': ()}),
        FrozenMap({**dict(orig_items[0]), 'ordinal': 1, 'cause_ordinals': (0,)}),
    )
    wrong_field_items = (
        FrozenMap({
            **dict(orig_items[0]),
            'source': FrozenMap({**dict(orig_items[0]['source']), 'field': '/shapes/5'}),
        }),
        orig_items[1],
    )
    cross_capture_items = (
        FrozenMap({
            **dict(orig_items[0]),
            'source': FrozenMap({**dict(orig_items[0]['source']), 'sha256': 'f' * 64}),
        }),
        orig_items[1],
    )

    variants = [
        FrozenMap({**dict(wt_snap.state), 'checks': missing_key_checks}),
        FrozenMap({
            **dict(wt_snap.state),
            'checks': FrozenMap({
                **dict(missing_key_checks),
                'external_body_issues': FrozenMap({'schema_version': 1, 'items': deleted_secondary_items}),
            }),
        }),
        FrozenMap({
            **dict(wt_snap.state),
            'checks': FrozenMap({
                **dict(missing_key_checks),
                'external_body_issues': FrozenMap({'schema_version': 1, 'items': reordered_items}),
            }),
        }),
        FrozenMap({
            **dict(wt_snap.state),
            'checks': FrozenMap({
                **dict(missing_key_checks),
                'external_body_issues': FrozenMap({'schema_version': 1, 'items': wrong_field_items}),
            }),
        }),
        FrozenMap({
            **dict(wt_snap.state),
            'checks': FrozenMap({
                **dict(missing_key_checks),
                'external_body_issues': FrozenMap({'schema_version': 1, 'items': cross_capture_items}),
            }),
        }),
    ]

    tamper_attempt = repo.load_attempt('wt-tamper-run')
    for bad_state in variants:
        new_snap, new_snap_ref, new_ev, new_ev_ref, new_head, new_head_ref = _replace_snapshot_in_repo(
            repo, init_ctx.head_ref, bad_state
        )
        new_sealed = replace(tamper_ctx, head_ref=new_head_ref)
        new_sealed_ref = content_ref(new_sealed)
        new_attempt = replace(tamper_attempt, context_ref=new_sealed_ref)
        new_attempt_ref = content_ref(new_attempt)
        extra_contents = (
            (new_snap_ref, encode_record(new_snap)),
            (new_ev_ref, encode_record(new_ev)),
            (new_head_ref, encode_record(new_head)),
            (new_sealed_ref, encode_record(new_sealed)),
            (new_attempt_ref, encode_record(new_attempt)),
        )
        attempts_dict = dict(repo._root.attempts)
        attempts_dict['wt-tamper-run'] = new_attempt_ref
        heads_dict = dict(repo._root.heads)
        heads_dict['wt-lineage'] = new_head_ref

        with monkeypatch.context() as mp:
            mp.setattr(
                repo,
                '_root',
                replace(
                    repo._root,
                    attempts=tuple(attempts_dict.items()),
                    heads=tuple(heads_dict.items()),
                    contents=repo._root.contents + extra_contents,
                ),
            )
            with pytest.raises(SnapshotDiagnosticError):
                pipeline.open_constraint_context(repo, 'wt-tamper-run', new_sealed_ref)

            # A sealed run encountering corrupt snapshot diagnostics closes as InternalStageFailure, never physical pass/error.
            bad_s5 = Stage5Request('wt-tamper-run', 'wt-lineage', new_attempt.revision, new_sealed_ref, new_head_ref, 'tamper-close')
            bad_closure = pipeline.run_stage5(repo, bad_s5)
            bad_rec = repo.read(bad_closure.run_record_ref)
            bad_fail = repo.read(bad_rec.failure_ref)
            assert bad_rec.status == 'sealed_no_publication'
            assert bad_fail.category == 'internal' and bad_fail.code == 'InternalStageFailure'


def test_cr1_and_r2_01_snapshot_object_and_binding_tamper_never_closes_no_change(tmp_path, monkeypatch):
    """CR1 physical object swaps and R2-01 forged Stage 2 bindings with recomputed digests must never close as no_change."""
    from layauto_v2.constraints.drc_context import ConstraintContext

    repo = PublicationRepository()
    normal_site = stage_sample(tmp_path / 'normal', 'normal')
    _, normal_s2 = capture(repo, normal_site, 'normal-run', lineage='normal-lineage', budget=400)
    normal_ctx = pipeline.publish_stage2(repo, normal_s2)
    assert isinstance(normal_ctx, SealedContext)
    normal_head = repo.read(normal_ctx.head_ref)
    normal_snap = repo.read(normal_head.snapshot_ref)

    _, cr1_s2 = capture(
        repo, normal_site, 'normal-cr1-tamper', lineage='normal-lineage', head=normal_ctx.head_ref.id, budget=400
    )
    cr1_ctx = pipeline.publish_stage2(repo, cr1_s2)
    assert isinstance(cr1_ctx, SealedContext)
    cr1_attempt = repo.load_attempt('normal-cr1-tamper')
    assert cr1_attempt.context_ref is not None
    real_normal_view = pipeline.open_constraint_context(repo, 'normal-cr1-tamper', cr1_attempt.context_ref)

    orig_terms = list(normal_snap.state['terminals'])
    term_index = {
        (row['target']['device_id']['name'], row['target']['role']): idx
        for idx, row in enumerate(orig_terms)
    }
    mn0_b_idx = term_index['MN0', 'B']
    mp0_b = orig_terms[term_index['MP0', 'B']]
    mn0_d_idx = term_index['MN0', 'D']
    mp0_d = orig_terms[term_index['MP0', 'D']]
    assert orig_terms[mn0_b_idx]['node_refs'] != mp0_b['node_refs']
    assert orig_terms[mn0_b_idx]['component_refs'] != mp0_b['component_refs']

    def _with_replaced_terminal(idx: int, updated_row: FrozenMap) -> FrozenMap:
        rows = list(orig_terms)
        rows[idx] = updated_row
        return FrozenMap({**dict(normal_snap.state), 'terminals': tuple(rows)})

    cr1_variants = [
        # (a) CR1 exact counterexample: MN0.B node_refs & component_refs replaced with MP0.B's real references.
        (
            _with_replaced_terminal(
                mn0_b_idx,
                FrozenMap({
                    **dict(orig_terms[mn0_b_idx]),
                    'node_refs': mp0_b['node_refs'],
                    'component_refs': mp0_b['component_refs'],
                }),
            ),
            'UnboundTerminalComponent',
        ),
        # (b) Extended body swap: also replacing annotation_target_refs with MP0.B's target ref -> caught by both readback & UnboundBodyTerminal.
        (
            _with_replaced_terminal(
                mn0_b_idx,
                FrozenMap({
                    **dict(orig_terms[mn0_b_idx]),
                    'node_refs': mp0_b['node_refs'],
                    'component_refs': mp0_b['component_refs'],
                    'annotation_target_refs': mp0_b['annotation_target_refs'],
                }),
            ),
            'UnboundBodyTerminal',
        ),
        # (c) Local terminal physical swap: MN0.D physical refs replaced with MP0.D's real references (both observe net Y!).
        (
            _with_replaced_terminal(
                mn0_d_idx,
                FrozenMap({
                    **dict(orig_terms[mn0_d_idx]),
                    'node_refs': mp0_d['node_refs'],
                    'component_refs': mp0_d['component_refs'],
                    'annotation_target_refs': mp0_d['annotation_target_refs'],
                    'evidence_refs': mp0_d['evidence_refs'],
                }),
            ),
            'UnboundTerminalComponent',
        ),
    ]

    for swapped_state, expected_t08_code in cr1_variants:
        c_snap, c_snap_ref, c_ev, c_ev_ref, c_head, c_head_ref = _replace_snapshot_in_repo(
            repo, normal_ctx.head_ref, swapped_state
        )
        c_sealed = replace(cr1_ctx, head_ref=c_head_ref)
        c_sealed_ref = content_ref(c_sealed)
        c_attempt = replace(cr1_attempt, context_ref=c_sealed_ref)
        c_attempt_ref = content_ref(c_attempt)
        c_extra = (
            (c_snap_ref, encode_record(c_snap)),
            (c_ev_ref, encode_record(c_ev)),
            (c_head_ref, encode_record(c_head)),
            (c_sealed_ref, encode_record(c_sealed)),
            (c_attempt_ref, encode_record(c_attempt)),
        )
        c_attempts = dict(repo._root.attempts)
        c_attempts['normal-cr1-tamper'] = c_attempt_ref
        c_heads = dict(repo._root.heads)
        c_heads['normal-lineage'] = c_head_ref

        with monkeypatch.context() as mp:
            mp.setattr(
                repo,
                '_root',
                replace(
                    repo._root,
                    attempts=tuple(c_attempts.items()),
                    heads=tuple(c_heads.items()),
                    contents=repo._root.contents + c_extra,
                ),
            )
            with pytest.raises(SnapshotDiagnosticError):
                pipeline.open_constraint_context(repo, 'normal-cr1-tamper', c_sealed_ref)

            cr1_close = Stage5Request(
                'normal-cr1-tamper', 'normal-lineage', c_attempt.revision, c_sealed_ref, c_head_ref, 'cr1-close'
            )
            cr1_closure = pipeline.run_stage5(repo, cr1_close)
            cr1_rec = repo.read(cr1_closure.run_record_ref)
            cr1_fail = repo.read(cr1_rec.failure_ref)
            assert cr1_rec.status == 'sealed_no_publication'
            assert cr1_fail.category == 'internal' and cr1_fail.code == 'InternalStageFailure'
            with pytest.raises(ExportError) as cr1_exp:
                pipeline.export_core_artifacts(repo, 'normal-cr1-tamper', 'cr1-no-export')
            assert cr1_exp.value.code == 'RunNotExportable'

        # Defense-in-depth: even if open_constraint_context were bypassed, T08.terminal_graph itself rejects.
        direct_view = ConstraintContext._published(
            replace(real_normal_view.version, head_ref=c_head_ref, snapshot_ref=c_snap_ref),
            c_snap,
            real_normal_view.catalog,
            real_normal_view.physical,
            real_normal_view.inputs,
            real_normal_view.source_circuit,
            real_normal_view.target,
            real_normal_view.eco_commits,
        )
        direct_report = constraints.check_rules(direct_view)
        assert not direct_report.all_required_passed
        t08 = direct_report.for_rule('T08.terminal_graph')
        assert t08.status == 'indeterminate' and t08.policy_action == 'indeterminate_then_reject'
        assert t08.issue is not None and t08.issue.code == expected_t08_code

    # 6. R2-01 independent binding verification:
    #    (a) Zeroing body.binding.channel_binding_ref.sha256 (both alone and synchronized with channels.binding_ref),
    #    (b) Replacing all 8 terminals' target.binding_ref on normal with a real body_enclosure TerminalRef('binding', ...),
    #    (c) Zeroing body.binding.local_ref + connectivity.binding_id, and
    #    (d) Zeroing annotation.binding_id + targets[*].id.binding_ref + body.binding.annotation_binding_ref.
    #    Recomputing snapshot/event/head/context digests must NEVER close as no_change.
    from shutil import copytree
    from layauto_v2.derive.body_relations import expected_terminal_binding_ref
    from layauto_v2.domain.evidence import EvidenceRecord
    from layauto_v2.importers.config import load_document

    enc_bind_site = copytree(normal_site, tmp_path / 'enc-real-binding')
    copyfile(FIXTURE / 'failures/body_enclosure/body/context.json', enc_bind_site / 'body/context.json')
    rebind(enc_bind_site)
    enc_ready, _ = capture(repo, enc_bind_site, 'enc-real-binding-run', lineage='enc-bind-lineage', budget=400)
    enc_cp = repo.read(enc_ready.checkpoint_ref)
    enc_tool = repo.read(enc_cp.tool_ref)
    enc_parse = repo.read(enc_cp.parse_ref)
    enc_evs = tuple(repo.read(r) for r in enc_cp.evidence_refs)
    from layauto_v2.domain.channel_identity import ChannelSeed
    from layauto_v2.domain.net_annotation import NetEvidence
    from layauto_v2.normalization.component import normalize
    from layauto_v2.normalization.geometry_input import geometry_from_inputs_ready
    from layauto_v2.normalization.net_annotation import _capture_binding

    enc_geo = geometry_from_inputs_ready(enc_ready, enc_cp, enc_parse, enc_tool, enc_evs)
    enc_cb = _capture_binding(enc_geo.semantic_input)
    enc_sem = normalize(enc_geo.semantic_input)
    assert enc_sem.status != 'error'
    enc_facts = enc_sem.completed
    enc_devs = {i.device_id: i for i in enc_facts.device_identities}
    enc_nets = {i.query_key: i for i in enc_facts.net_identities}
    enc_cseeds = tuple(
        ChannelSeed(s.semantic_id, s.query_key, s.record, enc_devs[s.semantic_id].provenance)
        for s in enc_facts.device_seeds
    )
    enc_nevs = tuple(
        NetEvidence(s.semantic_id, s.query_key, s.record, enc_nets[s.query_key].provenance)
        for s in enc_facts.net_seeds
    )
    enc_body_src = next(s for s in enc_tool.sources if s.uri == 'body/context.json')
    enc_gds_src = next(s for s in enc_tool.sources if s.uri == 'source.gds')
    enc_derived_src = next(s for s in enc_tool.sources if s.uri == enc_cp.ready_value['tech_bundle']['owners']['derived']['path'])
    enc_derived_ev = EvidenceRecord('derived', load_document(enc_derived_src), (enc_derived_src.ref(),))
    enc_body_ev = EvidenceRecord('body', load_document(enc_body_src), (enc_body_src.ref(), enc_gds_src.ref()))
    enc_term_binding_ref = expected_terminal_binding_ref(
        # identical source.gds and tech owners between normal and body_enclosure
        local_ref_value=normal_snap.state['body']['binding']['local_ref'],
        source_circuit=enc_facts.source,
        channel_seeds=enc_cseeds,
        raw_net_evidence=enc_nevs,
        derived=enc_derived_ev,
        body_evidence=enc_body_ev,
        capture_binding=enc_cb,
    )
    real_enc_term_binding = FrozenMap({
        'kind': 'binding',
        'sha256': enc_term_binding_ref.sha256,
    })
    assert real_enc_term_binding != orig_terms[0]['target']['binding_ref']

    orig_body = normal_snap.state['body']
    orig_body_binding = orig_body['binding']
    zero_sha = '0' * 64

    # R2-01 (1a): Exact counterexample — body.binding.channel_binding_ref.sha256 set to all zeros.
    zero_body_channel_ref = FrozenMap({**dict(orig_body_binding['channel_binding_ref']), 'sha256': zero_sha})
    r2_01_zero_body_channel_state = FrozenMap({
        **dict(normal_snap.state),
        'body': FrozenMap({
            **dict(orig_body),
            'binding': FrozenMap({**dict(orig_body_binding), 'channel_binding_ref': zero_body_channel_ref}),
        }),
    })

    # R2-01 (1b): Synchronized channel binding tamper across both body.binding and channels table.
    orig_channels = normal_snap.state['channels']
    synced_channels_dict = dict(orig_channels)
    synced_channels_dict['binding_ref'] = zero_body_channel_ref
    for table_key in ('locations', 'associations', 'topology', 'measurements', 'fin_relations', 'comparisons'):
        synced_channels_dict[table_key] = tuple(
            FrozenMap({
                **dict(item),
                'fields': FrozenMap({**dict(item['fields']), 'binding_ref': zero_body_channel_ref}),
            })
            for item in orig_channels[table_key]
        )
    r2_01_synced_zero_channel_state = FrozenMap({
        **dict(r2_01_zero_body_channel_state),
        'channels': FrozenMap(synced_channels_dict),
    })

    # R2-01 (2): Exact counterexample — all 8 terminals' target.binding_ref replaced with body_enclosure's real TerminalRef.
    r2_01_foreign_terminal_binding_state = FrozenMap({
        **dict(normal_snap.state),
        'terminals': tuple(
            FrozenMap({
                **dict(t_row),
                'target': FrozenMap({**dict(t_row['target']), 'binding_ref': real_enc_term_binding}),
            })
            for t_row in orig_terms
        ),
    })

    # R2-01 (3): Synchronized local_ref + connectivity.binding_id set to all zeros.
    zero_local_ref = FrozenMap({**dict(orig_body_binding['local_ref']), 'sha256': zero_sha})
    r2_01_zero_local_binding_state = FrozenMap({
        **dict(normal_snap.state),
        'connectivity': FrozenMap({**dict(normal_snap.state['connectivity']), 'binding_id': zero_sha}),
        'body': FrozenMap({
            **dict(orig_body),
            'binding': FrozenMap({**dict(orig_body_binding), 'local_ref': zero_local_ref}),
        }),
    })

    # R2-01 (4): Synchronized annotation.binding_id + targets[*].id.binding_ref + body.binding.annotation_binding_ref set to zeros.
    orig_ann = normal_snap.state['annotation']
    zero_ann_ref = FrozenMap({**dict(orig_body_binding['annotation_binding_ref']), 'sha256': zero_sha})
    zero_ann_targets = FrozenMap({
        t_sha: FrozenMap({
            **dict(t_row),
            'id': FrozenMap({
                **dict(t_row['id']),
                'binding_ref': FrozenMap({**dict(t_row['id']['binding_ref']), 'sha256': zero_sha}),
            }),
        })
        for t_sha, t_row in orig_ann['targets'].items()
    })
    r2_01_zero_ann_binding_state = FrozenMap({
        **dict(normal_snap.state),
        'annotation': FrozenMap({**dict(orig_ann), 'binding_id': zero_sha, 'targets': zero_ann_targets}),
        'body': FrozenMap({
            **dict(orig_body),
            'binding': FrozenMap({**dict(orig_body_binding), 'annotation_binding_ref': zero_ann_ref}),
        }),
    })

    # 7. R3-01: Replacing BTAP_N's policy.source in snapshot.state['layers'] with BTAP_P's source
    #    on a clean normal snapshot must NEVER close as no_change, and direct check_rules must also reject T05.
    orig_layers = normal_snap.state['layers']
    btap_p_policy_src = orig_layers['BTAP_P']['policy']['source']
    assert btap_p_policy_src != orig_layers['BTAP_N']['policy']['source']
    r3_01_tampered_layers_state = FrozenMap({
        **dict(normal_snap.state),
        'layers': FrozenMap({
            **dict(orig_layers),
            'BTAP_N': FrozenMap({
                **dict(orig_layers['BTAP_N']),
                'policy': FrozenMap({
                    **dict(orig_layers['BTAP_N']['policy']),
                    'source': btap_p_policy_src,
                }),
            }),
        }),
    })

    for r2_idx, r2_bad_state in enumerate((
        r2_01_zero_body_channel_state,
        r2_01_synced_zero_channel_state,
        r2_01_foreign_terminal_binding_state,
        r2_01_zero_local_binding_state,
        r2_01_zero_ann_binding_state,
        r3_01_tampered_layers_state,
    )):
        b_snap, b_snap_ref, b_ev, b_ev_ref, b_head, b_head_ref = _replace_snapshot_in_repo(
            repo, normal_ctx.head_ref, r2_bad_state
        )
        b_sealed = replace(cr1_ctx, head_ref=b_head_ref)
        b_sealed_ref = content_ref(b_sealed)
        b_attempt = replace(cr1_attempt, context_ref=b_sealed_ref)
        b_attempt_ref = content_ref(b_attempt)
        b_extra = (
            (b_snap_ref, encode_record(b_snap)),
            (b_ev_ref, encode_record(b_ev)),
            (b_head_ref, encode_record(b_head)),
            (b_sealed_ref, encode_record(b_sealed)),
            (b_attempt_ref, encode_record(b_attempt)),
        )
        b_attempts = dict(repo._root.attempts)
        b_attempts['normal-cr1-tamper'] = b_attempt_ref
        b_heads = dict(repo._root.heads)
        b_heads['normal-lineage'] = b_head_ref

        with monkeypatch.context() as mp:
            mp.setattr(
                repo,
                '_root',
                replace(
                    repo._root,
                    attempts=tuple(b_attempts.items()),
                    heads=tuple(b_heads.items()),
                    contents=repo._root.contents + b_extra,
                ),
            )
            with pytest.raises(SnapshotDiagnosticError):
                pipeline.open_constraint_context(repo, 'normal-cr1-tamper', b_sealed_ref)

            r2_close = Stage5Request(
                'normal-cr1-tamper',
                'normal-lineage',
                b_attempt.revision,
                b_sealed_ref,
                b_head_ref,
                f'r2-01-close-{r2_idx}',
            )
            r2_closure = pipeline.run_stage5(repo, r2_close)
            r2_rec = repo.read(r2_closure.run_record_ref)
            r2_fail = repo.read(r2_rec.failure_ref)
            assert r2_rec.status == 'sealed_no_publication'
            assert r2_fail.category == 'internal' and r2_fail.code == 'InternalStageFailure'
            with pytest.raises(ExportError) as r2_exp:
                pipeline.export_core_artifacts(repo, 'normal-cr1-tamper', f'r2-01-no-export-{r2_idx}')
            assert r2_exp.value.code == 'RunNotExportable'

    # Defense-in-depth for R3-01: direct check_rules on the BTAP_N->BTAP_P tampered snapshot rejects T05.
    r3_snap, r3_snap_ref, _, _, _, r3_head_ref = _replace_snapshot_in_repo(
        repo, normal_ctx.head_ref, r3_01_tampered_layers_state
    )
    r3_direct_view = ConstraintContext._published(
        replace(real_normal_view.version, head_ref=r3_head_ref, snapshot_ref=r3_snap_ref),
        r3_snap,
        real_normal_view.catalog,
        real_normal_view.physical,
        real_normal_view.inputs,
        real_normal_view.source_circuit,
        real_normal_view.target,
        real_normal_view.eco_commits,
    )
    r3_direct_report = constraints.check_rules(r3_direct_view)
    assert not r3_direct_report.all_required_passed
    t05 = r3_direct_report.for_rule('T05.contact_enclosure')
    assert t05.status == 'indeterminate' and t05.policy_action == 'indeterminate_then_reject'
    assert t05.issue is not None and t05.issue.code == 'InvalidSnapshotOperand'

    # 8. R3-02: Bad tech/formats.json binding must consistently raise BindingConflict BOTH before
    #    and after opening the clean normal snapshot (no global binding cache bypass).
    from layauto_v2.domain.codec import digest

    formats_uri = real_normal_view.inputs['tech_bundle']['owners']['formats']['path']
    bad_sources = dict(normal_snap.binding['sources'])
    assert formats_uri in bad_sources
    bad_sources[formats_uri] = zero_sha
    bad_binding = FrozenMap({**dict(normal_snap.binding), 'sources': FrozenMap(bad_sources)})
    bad_fmt_snap = replace(normal_snap, binding=bad_binding)
    bad_fmt_snap_ref = content_ref(bad_fmt_snap)
    orig_normal_head = repo.read(normal_ctx.head_ref)
    bad_fmt_ev = replace(repo.read(orig_normal_head.event_ref), snapshot_ref=bad_fmt_snap_ref)
    bad_fmt_ev_ref = content_ref(bad_fmt_ev)
    bad_fmt_head = replace(orig_normal_head, snapshot_ref=bad_fmt_snap_ref, event_ref=bad_fmt_ev_ref)
    bad_fmt_head_ref = content_ref(bad_fmt_head)
    bad_fmt_sealed = replace(cr1_ctx, head_ref=bad_fmt_head_ref, binding_digest=digest(bad_binding))
    bad_fmt_sealed_ref = content_ref(bad_fmt_sealed)
    bad_fmt_attempt = replace(cr1_attempt, context_ref=bad_fmt_sealed_ref)
    bad_fmt_attempt_ref = content_ref(bad_fmt_attempt)
    bad_fmt_extra = (
        (bad_fmt_snap_ref, encode_record(bad_fmt_snap)),
        (bad_fmt_ev_ref, encode_record(bad_fmt_ev)),
        (bad_fmt_head_ref, encode_record(bad_fmt_head)),
        (bad_fmt_sealed_ref, encode_record(bad_fmt_sealed)),
        (bad_fmt_attempt_ref, encode_record(bad_fmt_attempt)),
    )
    bad_fmt_attempts = dict(repo._root.attempts)
    bad_fmt_attempts['normal-cr1-tamper'] = bad_fmt_attempt_ref
    bad_fmt_heads = dict(repo._root.heads)
    bad_fmt_heads['normal-lineage'] = bad_fmt_head_ref

    with monkeypatch.context() as mp:
        mp.setattr(
            repo,
            '_root',
            replace(
                repo._root,
                attempts=tuple(bad_fmt_attempts.items()),
                heads=tuple(bad_fmt_heads.items()),
                contents=repo._root.contents + bad_fmt_extra,
            ),
        )
        with pytest.raises(RepositoryConflict) as first_bad:
            pipeline.open_constraint_context(repo, 'normal-cr1-tamper', bad_fmt_sealed_ref)
        assert first_bad.value.code == 'BindingConflict'

    # Open the clean normal snapshot in between.
    clean_view_again = pipeline.open_constraint_context(repo, 'normal-cr1-tamper', cr1_attempt.context_ref)
    assert clean_view_again.snapshot == normal_snap

    with monkeypatch.context() as mp:
        mp.setattr(
            repo,
            '_root',
            replace(
                repo._root,
                attempts=tuple(bad_fmt_attempts.items()),
                heads=tuple(bad_fmt_heads.items()),
                contents=repo._root.contents + bad_fmt_extra,
            ),
        )
        with pytest.raises(RepositoryConflict) as second_bad:
            pipeline.open_constraint_context(repo, 'normal-cr1-tamper', bad_fmt_sealed_ref)
        assert second_bad.value.code == 'BindingConflict'

    # 9. R3-03: Stage 3 open_constraint_context and Stage 4/5 preparation MUST NOT rebuild Stage 2
    #    layout, partition, occupancy, effective regions, connectivity, channel or annotation drafts.
    import ast
    from pathlib import Path
    import layauto_v2.annotation.net_regions as net_regions_mod
    import layauto_v2.derive.channel_identity as channel_id_mod
    import layauto_v2.state.coordinate as coord_mod
    import layauto_v2.state.layout_store as layout_mod
    import layauto_v2.state.local_connectivity as local_conn_mod
    import layauto_v2.state.occupancy as occ_mod
    import layauto_v2.state.regions as regions_mod

    def _forbid_stage2_rebuild(*args, **kwargs):
        raise AssertionError('Stage 3 must not rebuild Stage 2 layout/partition/occupancy/connectivity state')

    with monkeypatch.context() as mp:
        mp.setattr(layout_mod, 'build_layout', _forbid_stage2_rebuild)
        mp.setattr(coord_mod, 'build_partition', _forbid_stage2_rebuild)
        mp.setattr(occ_mod, 'build_occupancy', _forbid_stage2_rebuild)
        mp.setattr(regions_mod, 'build_effective_draft', _forbid_stage2_rebuild)
        mp.setattr(local_conn_mod, 'build_local_connectivity_draft', _forbid_stage2_rebuild)
        mp.setattr(channel_id_mod, 'build_channel_identity_draft', _forbid_stage2_rebuild)
        mp.setattr(net_regions_mod, 'build_net_annotation_draft', _forbid_stage2_rebuild)

        opened_no_rebuild = pipeline.open_constraint_context(repo, 'normal-cr1-tamper', cr1_attempt.context_ref)
        assert opened_no_rebuild.snapshot == normal_snap
        prep_req = Stage5Request(
            'normal-cr1-tamper', 'normal-lineage', cr1_attempt.revision, cr1_attempt.context_ref,
            cr1_ctx.head_ref, 'r3-03-no-rebuild-prep',
        )
        prepared_no_rebuild = pipeline.prepare_stage5(repo, prep_req)
        assert not prepared_no_rebuild.planning.issues
        assert prepared_no_rebuild.rules is not None and not prepared_no_rebuild.rules.issues

    # Static AST guard: pipeline.py Stage 3 helpers must not import Stage 2 state builders or keep a binding cache.
    pipeline_src = Path(pipeline.__file__).read_text(encoding='utf-8')
    assert '_STAGE2_BINDING_CACHE' not in pipeline_src
    tree = ast.parse(pipeline_src)
    stage3_funcs = {
        node.name: node for node in ast.walk(tree)
        if isinstance(node, ast.FunctionDef)
        and node.name in ('open_constraint_context', '_authenticated_capture_facts_for_snapshot')
    }
    assert set(stage3_funcs) == {'open_constraint_context', '_authenticated_capture_facts_for_snapshot'}
    forbidden_modules = (
        'layauto_v2.state.layout_store',
        'layauto_v2.state.coordinate',
        'layauto_v2.state.occupancy',
        'layauto_v2.state.regions',
        'layauto_v2.state.local_connectivity',
    )
    for fn_name, fn_node in stage3_funcs.items():
        for child in ast.walk(fn_node):
            if isinstance(child, ast.ImportFrom) and child.module is not None:
                assert not child.module.startswith(forbidden_modules), (fn_name, child.module)
            if isinstance(child, ast.Import):
                for alias in child.names:
                    assert not alias.name.startswith(forbidden_modules), (fn_name, alias.name)


