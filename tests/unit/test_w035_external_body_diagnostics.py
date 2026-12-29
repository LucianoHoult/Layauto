"""Unit tests for W035 two-step body evaluation, external issue schema, and causal ordering."""
from __future__ import annotations

from dataclasses import replace
from fractions import Fraction
from pathlib import Path
import sys

import pytest

ROOT = Path(__file__).resolve().parents[2]
for extra in (ROOT / 'tests/contracts', ROOT / 'tests/support'):
    if str(extra) not in sys.path:
        sys.path.insert(0, str(extra))

from analysis_inputs import materialize
from docs.tasks.W027.example import stage_sample
from layauto_v2.analysis import AnalysisRequest, analyze_cell
from layauto_v2.constraints.audit import freeze_rule_audit
from layauto_v2.constraints.result import RuleCheck, RuleReport
from layauto_v2.derive.body_relations import audit_body_from_stage2_draft
from layauto_v2.domain.codec import FrozenMap
from layauto_v2.domain.evidence import SourceRef
from layauto_v2.domain.geometry import source_value
from layauto_v2.domain.publication import (
    EXTERNAL_BODY_ISSUES_VERSION,
    AuditBinding,
    BaselineSnapshot,
    ContentRef,
    SnapshotDiagnosticError,
    order_external_body_issues,
    validate_external_body_issues_structure,
)
from layauto_v2.domain.results import EvidenceIssue
from layauto_v2.importers.reader import read_inputs
from layauto_v2.tech.rules import RuleCatalog
from w005_cases import FIXTURE, apply_case, rebind, without_cache
from w010_cases import build_local
from w013_cases import rewrite_net_response
from w014_cases import change_body, neutral, relation_map


def _sample_source(field: str = '/shapes/4') -> FrozenMap:
    return source_value(SourceRef('body/context.json', 'a' * 64, field=field))


def _sample_item(
    ordinal: int = 0,
    *,
    check: str = 'external_tap_unique_match',
    code: str = 'BodyUniqueMatchFailure',
    field: str = '/shapes/4',
    object_ids: tuple[str, ...] = ('TN.ext',),
    device_ids: tuple[str, ...] = ('MN0',),
    association_indices: tuple[int, ...] = (0,),
    tap_id: str | None = 'TN.ext',
    path_objects: tuple[str, ...] | None = None,
    cause_ordinals: tuple[int, ...] = (),
) -> FrozenMap:
    return FrozenMap({
        'ordinal': ordinal,
        'check': check,
        'category': 'binding',
        'code': code,
        'message': f'{check} diagnostic {ordinal}',
        'source': _sample_source(field),
        'object_ids': object_ids,
        'device_ids': device_ids,
        'association_indices': association_indices,
        'tap_id': tap_id,
        'path_objects': path_objects,
        'cause_ordinals': cause_ordinals,
    })


def _base_checks(**extra: object) -> FrozenMap:
    base: dict[str, object] = {
        'comparator': _sample_source('/comparator'),
        'frame_rule': _sample_source('/rules/0'),
        'lifecycle_operator': _sample_source('/operators/lifecycle'),
    }
    base.update(extra)
    return FrozenMap(base)


@pytest.fixture(scope='module')
def shared_local(tmp_path_factory):
    root = stage_sample(tmp_path_factory.mktemp('w035-unit-local'), 'normal')
    without_cache(root)
    local = build_local(root).value
    assert local is not None
    snapshot_bytes = {p: p.read_bytes() for p in root.rglob('*') if p.is_file()}
    return root, local, snapshot_bytes


def _restore_site(root: Path, files: dict[Path, bytes]) -> Path:
    for current in list(root.rglob('*')):
        if current.is_file() and current not in files:
            current.unlink()
    for path, content in files.items():
        if not path.is_file() or path.read_bytes() != content:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(content)
    return root


def _evaluate_site_with_local(site: Path, local):
    draft = neutral(site, local)
    audit = audit_body_from_stage2_draft(
        draft.local, draft.source, draft.channel_observations,
        draft.annotation, draft.body_evidence, draft.capture_binding,
    )
    return audit, draft


def test_external_body_issues_structure_and_causal_topological_ordering():
    assert validate_external_body_issues_structure(_base_checks(), require_base_keys=True) == ()

    path = ('b' * 64, 'BN.ext', 'TN.ext', 'MN.ext', 'c' * 64)
    tap_issue = _sample_item(0, cause_ordinals=(1,))
    type_issue = _sample_item(
        1,
        check='external_object_type',
        code='BodyTypeMismatch',
        field='/associations/0',
        object_ids=('TN.ext',),
        path_objects=path,
    )
    assoc_tap_issue = _sample_item(
        2,
        check='external_association_tap_match',
        code='BodyUniqueMatchFailure',
        field='/associations/0/tap',
        object_ids=('TN.ext', 'BN.ext', 'MN.ext'),
        path_objects=path,
        cause_ordinals=(0,),
    )
    orphan_issue = _sample_item(
        3,
        check='external_tap_unique_match',
        code='BodyUniqueMatchFailure',
        field='/shapes/6',
        object_ids=('orphan',),
        device_ids=(),
        association_indices=(),
        tap_id='orphan',
    )
    checks = _base_checks(external_body_issues=FrozenMap({
        'schema_version': EXTERNAL_BODY_ISSUES_VERSION,
        'items': (tap_issue, type_issue, assoc_tap_issue, orphan_issue),
    }))
    validated = validate_external_body_issues_structure(checks, require_base_keys=True)
    assert len(validated) == 4
    ordered_all = order_external_body_issues(validated)
    assert tuple(item['ordinal'] for item in ordered_all) == (1, 0, 2, 3)
    ordered_mn0 = order_external_body_issues(validated, (0, 1, 2))
    assert tuple(item['code'] for item in ordered_mn0) == (
        'BodyTypeMismatch', 'BodyUniqueMatchFailure', 'BodyUniqueMatchFailure',
    )
    assert tuple(mapping_field := item['source']['field'] for item in ordered_mn0) == (
        '/associations/0', '/shapes/4', '/associations/0/tap',
    )


@pytest.mark.parametrize('bad_checks', [
    FrozenMap({'comparator': _sample_source('/c')}),
    _base_checks(unexpected=1),
    _base_checks(external_body_issues=FrozenMap({'schema_version': 2, 'items': (_sample_item(),)})),
    _base_checks(external_body_issues=FrozenMap({'schema_version': True, 'items': (_sample_item(),)})),
    _base_checks(external_body_issues=FrozenMap({'schema_version': 1, 'items': ()})),
    _base_checks(external_body_issues=FrozenMap({'schema_version': 1, 'items': (_sample_item(ordinal=1),)})),
    _base_checks(external_body_issues=FrozenMap({
        'schema_version': 1,
        'items': (_sample_item(check='unknown_check'),),
    })),
    _base_checks(external_body_issues=FrozenMap({
        'schema_version': 1,
        'items': (_sample_item(code='BodyTypeMismatch'),),
    })),
    _base_checks(external_body_issues=FrozenMap({
        'schema_version': 1,
        'items': (_sample_item(object_ids=()),),
    })),
    _base_checks(external_body_issues=FrozenMap({
        'schema_version': 1,
        'items': (_sample_item(device_ids=('MN0',), association_indices=()),),
    })),
    _base_checks(external_body_issues=FrozenMap({
        'schema_version': 1,
        'items': (_sample_item(
            check='external_rail_claim',
            code='BodyTargetRailMismatch',
            device_ids=(),
            association_indices=(),
            path_objects=('b' * 64, 'BN.ext', 'TN.ext', 'MN.ext', 'c' * 64),
        ),),
    })),
    _base_checks(external_body_issues=FrozenMap({
        'schema_version': 1,
        'items': (_sample_item(0, cause_ordinals=(0,)),),
    })),
    _base_checks(external_body_issues=FrozenMap({
        'schema_version': 1,
        'items': (
            _sample_item(0, cause_ordinals=(1,)),
            _sample_item(1, cause_ordinals=(0,)),
        ),
    })),
    _base_checks(external_body_issues=FrozenMap({
        'schema_version': 1,
        'items': (
            _sample_item(0, tap_id='TN.ext', device_ids=('MN0',), association_indices=(0,), cause_ordinals=(1,)),
            _sample_item(1, tap_id='TP.ext', object_ids=('TP.ext',), device_ids=('MP0',), association_indices=(1,)),
        ),
    })),
])
def test_invalid_external_body_issues_rejected_at_structure_and_snapshot_boundary(bad_checks):
    with pytest.raises(SnapshotDiagnosticError):
        validate_external_body_issues_structure(bad_checks, require_base_keys=True)
    if 'external_body_issues' in bad_checks:
        full_binding = FrozenMap({
            'sources': FrozenMap({}),
            'normalized_caches': FrozenMap({}),
            'evidence': (),
            'value_digest': '2' * 64,
            'capability': 'baseline',
        })
        full_state = FrozenMap({
            k: FrozenMap({}) for k in (
                'current', 'semantic_assurance', 'geometry', 'coordinates', 'layers', 'occupancy',
                'connectivity', 'annotation', 'terminals', 'channels', 'body', 'body_sources',
            )
        } | {'checks': bad_checks})
        with pytest.raises(SnapshotDiagnosticError):
            BaselineSnapshot(
                'run-bad',
                ContentRef('checkpoint', 'run-bad', '1' * 64),
                full_binding,
                full_state,
            )


def test_r1_mixed_local_and_external_failures_never_skip_local_checks(shared_local):
    root, local, files = shared_local

    # 1. Partial M1 query (45.05 nm) + external wrong tap layer -> local /associations/0/local_rail blocks.
    site_partial_type = _restore_site(root, files)
    change_body(
        site_partial_type,
        lambda doc: next(s for s in doc['shapes'] if s['id'] == 'TN.ext').__setitem__('layer', 'BTAP_P'),
    )
    rewrite_net_response(site_partial_type, 'n_lo', [
        ('toy_li', (28, 30, 34, 55)),
        ('toy_m1', (0, 48, Fraction(901, 20), 58)),
    ])
    audit_pt, draft_pt = _evaluate_site_with_local(site_partial_type, local)
    assert not audit_pt.local_verified
    assert audit_pt.external_issues == ()
    assert [(i.code, i.source.field) for i in audit_pt.blocking_issues] == [
        ('BodyTargetRailMismatch', '/associations/0/local_rail'),
    ]
    assert [(i.code, i.source.field) for i in draft_pt.issues] == [
        ('BodyUniqueMatchFailure', '/shapes/4'),
        ('BodyTypeMismatch', '/associations/0'),
        ('BodyTargetRailMismatch', '/associations/0/local_rail'),
    ]

    # 2. MN0 wrong semantic rail claim + MP0 local_rail pointing to LI -> MP0 local type blocks, M1 checks marked blocked.
    site_claim_li = _restore_site(root, files)

    def _edit_claim_li(doc):
        doc['associations'][0]['expected_semantic_rail'] = 'VDD'
        doc['local_bindings'].append({'id': 'LN', 'layer': 'LI', 'bbox': [28, 30, 34, 55]})
        doc['associations'][1]['local_rail'] = 'LN'

    change_body(site_claim_li, _edit_claim_li)
    audit_cl, _ = _evaluate_site_with_local(site_claim_li, local)
    assert not audit_cl.local_verified
    assert audit_cl.external_issues == ()
    assert [(i.code, i.source.field) for i in audit_cl.blocking_issues] == [
        ('BodyTypeMismatch', '/associations/1'),
    ]
    mp0_rail_checks = [
        c for c in audit_cl.local_checks
        if c.check in ('local_rail_physical_target', 'local_rail_query_match')
        and c.source.field == '/associations/1/local_rail'
    ]
    assert len(mp0_rail_checks) == 2
    assert all(c.status == 'blocked' and not c.applicable for c in mp0_rail_checks)

    # 3. Absent M1 observation control -> local facts verified, no fabricated mismatch, MN0.B stays unknown.
    site_absent = _restore_site(root, files)
    rewrite_net_response(site_absent, 'n_lo', [('toy_li', (28, 30, 34, 55))])
    audit_abs, draft_abs = _evaluate_site_with_local(site_absent, local)
    assert audit_abs.local_verified and audit_abs.blocking_issues == () and audit_abs.external_issues == ()
    rels = relation_map(draft_abs)
    assert rels['MN0', 'B'].status == 'unknown' and rels['MN0', 'B'].observed_net_ids == ()
    assert rels['MP0', 'B'].status == 'equal'


def test_r2_r3_local_active_opposite_overlap_orphan_and_five_external_cases(shared_local):
    from shutil import copyfile

    root, local, files = shared_local

    # External opposite-type body overlap remains a blocking pre-sealing error.
    site_overlap = _restore_site(root, files)
    change_body(
        site_overlap,
        lambda doc: doc['shapes'].append({'id': 'BP.overlap', 'layer': 'BODY_P', 'bbox': [-20, 0, 0, 20]}),
    )
    audit_ov, _ = _evaluate_site_with_local(site_overlap, local)
    assert not audit_ov.local_verified and audit_ov.external_issues == ()
    assert audit_ov.blocking_issues[0].code == 'BodyOppositeTypeOverlap'
    assert audit_ov.blocking_issues[0].source.field == '/shapes'

    # Unreferenced orphan tap verifies all local facts, preserves MN0.B/MP0.B, and records device-free /shapes/6 issue.
    site_orphan = _restore_site(root, files)
    change_body(
        site_orphan,
        lambda doc: doc['shapes'].append({'id': 'orphan', 'layer': 'BTAP_N', 'bbox': [-18, 92, -16, 94]}),
    )
    audit_orph, draft_orph = _evaluate_site_with_local(site_orphan, local)
    assert audit_orph.local_verified and audit_orph.blocking_issues == ()
    assert len(audit_orph.external_issues) == 1
    orph_entry = audit_orph.external_issues[0]
    assert orph_entry['check'] == 'external_tap_unique_match'
    assert orph_entry['code'] == 'BodyUniqueMatchFailure'
    assert orph_entry['source']['field'] == '/shapes/6'
    assert orph_entry['object_ids'] == ('orphan',)
    assert orph_entry['device_ids'] == () and orph_entry['association_indices'] == ()
    rels_orph = relation_map(draft_orph)
    assert rels_orph['MN0', 'B'].status == 'equal' and rels_orph['MP0', 'B'].status == 'equal'

    # Verify all five deferrable external fixtures retain complete diagnostics, causal links, and independent MP0/D/G/S facts.
    expected_primary = {
        'body_wrong_type': ('BodyTypeMismatch', '/associations/0', 2),
        'body_disconnected': ('BodyContinuationMismatch', '/associations/0', 1),
        'body_ambiguous': ('BodyUniqueMatchFailure', '/shapes/4', 3),
        'body_enclosure': ('BodyTapEnclosureFailure', '/shapes/4', 1),
        'body_wrong_rail': ('BodyTargetRailMismatch', '/associations/0/expected_semantic_rail', 1),
    }
    for case_name, (exp_code, exp_field, exp_count) in expected_primary.items():
        site_case = _restore_site(root, files)
        copyfile(FIXTURE / 'failures' / case_name / 'body/context.json', site_case / 'body/context.json')
        rebind(site_case)
        audit_case, draft_case = _evaluate_site_with_local(site_case, local)
        assert audit_case.local_verified and audit_case.blocking_issues == ()
        assert len(audit_case.external_issues) == exp_count
        ordered = order_external_body_issues(audit_case.external_issues)
        assert (ordered[0]['code'], ordered[0]['source']['field']) == (exp_code, exp_field)
        rels = relation_map(draft_case)
        assert all(rels[dev, role].support_status == 'established' for dev in ('MN0', 'MP0') for role in ('D', 'G', 'S'))
        assert rels['MP0', 'B'].status == 'equal' and [n.name for n in rels['MP0', 'B'].observed_net_ids] == ['VDD']
        mn0_path = rels['MN0', 'B'].context_path
        assert mn0_path is not None
        if case_name == 'body_wrong_type':
            for uncomputed in ('body_edge_length_nm', 'rail_edge_length_nm',
                               'tap_body_enclosure_nm', 'tap_rail_enclosure_nm'):
                assert mn0_path[uncomputed] is None
            assert ordered[1]['source']['field'] == '/shapes/4'
        elif case_name == 'body_disconnected':
            assert mn0_path['body_edge_length_nm'] == 0 and mn0_path['rail_edge_length_nm'] > 0
            assert mn0_path['tap_body_enclosure_nm'] is not None and mn0_path['tap_rail_enclosure_nm'] is not None
        elif case_name == 'body_ambiguous':
            tap_row = next(row for row in audit_case.body['tap_audits'] if row['tap_id'] == 'TN.ext')
            assert len(set(tap_row['body_candidates'])) == 2


def test_w016_unselected_body_context_preserves_readonly_unknown_path(tmp_path):
    materialize(tmp_path)
    result = analyze_cell(AnalysisRequest(tmp_path / 'analysis.json'))
    assert result.request_status == 'completed'
    assert result.external_body.status == 'not_selected'
    assert all(
        term.comparison == 'indeterminate' and term.observed_net_ids == ()
        for term in result.local.facets.terminals.value
        if term.expected.role == 'B'
    )


def test_freeze_rule_audit_false_success_guard_retains_verbatim_rows_and_appends_inconsistency():
    from layauto_v2.constraints.drc_context import CheckedVersion
    from layauto_v2.constraints.result import RuleIssue

    rules_doc = read_inputs(FIXTURE / 'site_config.yaml').value['tech']['rules']
    catalog = RuleCatalog.from_owner(rules_doc, SourceRef('tech/rules.yaml', 'd' * 64))
    binding = AuditBinding(
        ContentRef('sealed_context', 'run-1', '1' * 64),
        ContentRef('target_intent', 'run-1', '2' * 64),
        ContentRef('state_head', 'run-1', '3' * 64),
        ContentRef('snapshot', 'run-1', '4' * 64),
    )
    version = CheckedVersion(
        binding.context_ref,
        ContentRef('checkpoint', 'run-1', '5' * 64),
        ContentRef('tool_run', 'run-1', '6' * 64),
        binding.head_ref,
        binding.snapshot_ref,
        ContentRef('checkpoint', 'run-1', '5' * 64),
        0,
    )
    ext_issue = _sample_item(
        0,
        check='external_rail_claim',
        code='BodyTargetRailMismatch',
        field='/associations/0/expected_semantic_rail',
        object_ids=('b' * 64, 'BN.ext', 'TN.ext', 'MN.ext', 'c' * 64),
        path_objects=('b' * 64, 'BN.ext', 'TN.ext', 'MN.ext', 'c' * 64),
    )

    # 1. All-pass report injected against snapshot with external_rail_claim:
    all_pass = RuleReport(
        version,
        catalog,
        tuple(RuleCheck(rule, 'pass') for rule in catalog.rules),
    )
    audit_pass = freeze_rule_audit(binding, all_pass, external_body_issues=(ext_issue,))
    assert all(row['status'] == 'pass' for row in audit_pass.checks)
    assert [issue.code for issue in audit_pass.issues] == [
        'BodyTargetRailMismatch',
        'InconsistentExternalBodyAudit',
    ]
    assert audit_pass.issues[0].sources[0].field == '/associations/0/expected_semantic_rail'
    assert audit_pass.issues[1].sources[0].field == '/checks/external_body_issues'

    # 2. Report with independent PredicateExecutionError missing corresponding T04 violation observation:
    exec_err = RuleIssue('PredicateExecutionError', 'simulated T04 crash', catalog.rules[3].source)
    checks_with_err = tuple(
        RuleCheck(
            rule,
            'indeterminate' if rule.id == 'T04.body' else 'pass',
            issue=exec_err if rule.id == 'T04.body' else None,
            policy_action='indeterminate_then_reject' if rule.id == 'T04.body' else None,
        )
        for rule in catalog.rules
    )
    audit_err = freeze_rule_audit(binding, RuleReport(version, catalog, checks_with_err), external_body_issues=(ext_issue,))
    assert [row['status'] for row in audit_err.checks if row['id'] == 'T04.body'] == ['indeterminate']
    assert [issue.code for issue in audit_err.issues] == [
        'PredicateExecutionError',
        'BodyTargetRailMismatch',
        'InconsistentExternalBodyAudit',
    ]


def test_cr2_stage4_causal_attribution_excludes_non_chain_external_issues():
    from layauto_v2.planning.no_change import _device_external_causes

    enc_issue = _sample_item(
        0,
        check='external_tap_enclosure',
        code='BodyTapEnclosureFailure',
        field='/shapes/4',
        object_ids=('TN.ext', 'BN.ext', 'MN.ext'),
        device_ids=('MN0',),
        association_indices=(0,),
        tap_id='TN.ext',
    )
    claim_issue = _sample_item(
        1,
        check='external_rail_claim',
        code='BodyTargetRailMismatch',
        field='/associations/0/expected_semantic_rail',
        object_ids=('b' * 64, 'BN.ext', 'TN.ext', 'MN.ext', 'c' * 64),
        device_ids=('MN0',),
        association_indices=(0,),
        tap_id=None,
        path_objects=('b' * 64, 'BN.ext', 'TN.ext', 'MN.ext', 'c' * 64),
    )
    assert _device_external_causes((enc_issue, claim_issue), 'MN0') == ()

    disc_issue = _sample_item(
        1,
        check='external_boundary_continuation',
        code='BodyContinuationMismatch',
        field='/associations/0',
        object_ids=('b' * 64, 'BN.ext'),
        device_ids=('MN0',),
        association_indices=(0,),
        tap_id=None,
        path_objects=('b' * 64, 'BN.ext', 'TN.ext', 'MN.ext', 'c' * 64),
    )
    causes = _device_external_causes((enc_issue, disc_issue), 'MN0')
    assert [c.code for c in causes] == ['BodyContinuationMismatch']
    assert causes[0].sources[0].field == '/associations/0'


def test_cr3_freeze_rule_audit_verifies_t05_and_t04_measurements_sides_and_sources():
    from layauto_v2.constraints.drc_context import CheckedVersion
    from layauto_v2.constraints.result import Observation

    rules_doc = read_inputs(FIXTURE / 'site_config.yaml').value['tech']['rules']
    catalog = RuleCatalog.from_owner(rules_doc, SourceRef('tech/rules.yaml', 'd' * 64))
    binding = AuditBinding(
        ContentRef('sealed_context', 'run-cr3', '1' * 64),
        ContentRef('target_intent', 'run-cr3', '2' * 64),
        ContentRef('state_head', 'run-cr3', '3' * 64),
        ContentRef('snapshot', 'run-cr3', '4' * 64),
    )
    version = CheckedVersion(
        binding.context_ref,
        ContentRef('checkpoint', 'run-cr3', '5' * 64),
        ContentRef('tool_run', 'run-cr3', '6' * 64),
        binding.head_ref,
        binding.snapshot_ref,
        ContentRef('checkpoint', 'run-cr3', '5' * 64),
        0,
    )

    # 1. T05 external_tap_enclosure verification:
    t05_rule = next(r for r in catalog.rules if r.id == 'T05.contact_enclosure')
    tap_issue = _sample_item(
        0,
        check='external_tap_enclosure',
        code='BodyTapEnclosureFailure',
        field='/shapes/4',
        object_ids=('TN.ext', 'BN.ext', 'MN.ext'),
        device_ids=('MN0',),
        association_indices=(0,),
        tap_id='TN.ext',
    )
    tap_src = SourceRef('body/context.json', 'a' * 64, field='/shapes/4')
    cond_src = SourceRef('body/context.json', 'a' * 64, field='/shapes/2')
    pair_src = SourceRef('tech/drawn_layers.yaml', 'b' * 64, field='/layers/8/electrical_connects')
    param_src = t05_rule.location('parameters/enclosure_nm')
    op_src = SourceRef('tech/physical_profile.yaml', 'c' * 64, field='/operators/body_context~12')
    valid_t05_sources = (tap_src, cond_src, pair_src, param_src, op_src)
    valid_t05_facts = FrozenMap({
        'connector_layer': 'BTAP_N',
        'side_layer': 'M1',
        'side': 'rail',
        'candidate_ids': ('MN.ext',),
        'margins_nm': (Fraction(1), Fraction(0), Fraction(2), Fraction(1)),
        'threshold_nm': 1,
        'connector_bbox_nm': (Fraction(-19), Fraction(48), Fraction(-17), Fraction(57)),
        'conductor_bbox_nm': (Fraction(-20), Fraction(48), Fraction(-15), Fraction(58)),
    })

    def _run_t05(obs: Observation):
        checks = tuple(
            RuleCheck(rule, 'violation', observations=(obs,)) if rule.id == 'T05.contact_enclosure'
            else RuleCheck(rule, 'pass')
            for rule in catalog.rules
        )
        return freeze_rule_audit(binding, RuleReport(version, catalog, checks), external_body_issues=(tap_issue,))

    valid_t05_obs = Observation('external_enclosure', ('TN.ext', 'MN.ext'), 'violation', valid_t05_facts, valid_t05_sources)
    assert [i.code for i in _run_t05(valid_t05_obs).issues] == ['BodyTapEnclosureFailure', 'RuleViolation']

    # CR3 exact counterexample: cleared margins_nm and threshold_nm, plus side/geometry/source tamper cases:
    tampered_t05_obs_cases = [
        replace(valid_t05_obs, facts=FrozenMap({**dict(valid_t05_facts), 'margins_nm': None, 'threshold_nm': None})),
        replace(valid_t05_obs, facts=FrozenMap({**dict(valid_t05_facts), 'margins_nm': ()})),
        replace(valid_t05_obs, facts=FrozenMap({**dict(valid_t05_facts), 'threshold_nm': None})),
        replace(valid_t05_obs, facts=FrozenMap({**dict(valid_t05_facts), 'threshold_nm': 2})),
        replace(valid_t05_obs, facts=FrozenMap({
            **dict(valid_t05_facts),
            'margins_nm': (Fraction(1), Fraction(1), Fraction(2), Fraction(1)),
            'connector_bbox_nm': (Fraction(-19), Fraction(49), Fraction(-17), Fraction(57)),
        })),
        replace(valid_t05_obs, facts=FrozenMap({
            **dict(valid_t05_facts),
            'margins_nm': (Fraction(0), Fraction(0), Fraction(2), Fraction(1)),
        })),
        replace(valid_t05_obs, facts=FrozenMap({**dict(valid_t05_facts), 'side': 'body', 'side_layer': 'BODY_N'})),
        replace(valid_t05_obs, sources=valid_t05_sources[:1]),
        replace(valid_t05_obs, sources=(tap_src, cond_src, pair_src, tap_src, op_src)),
    ]
    for bad_obs in tampered_t05_obs_cases:
        codes = [i.code for i in _run_t05(bad_obs).issues]
        assert codes == ['RuleViolation', 'BodyTapEnclosureFailure', 'InconsistentExternalBodyAudit']

    # 2. T04 external_rail_claim verification:
    path_objs = ('e' * 64, 'BN.ext', 'TN.ext', 'MN.ext', 'f' * 64)
    rail_issue = _sample_item(
        0,
        check='external_rail_claim',
        code='BodyTargetRailMismatch',
        field='/associations/0/expected_semantic_rail',
        object_ids=path_objs,
        device_ids=('MN0',),
        association_indices=(0,),
        tap_id='TN.ext',
        path_objects=path_objs,
    )
    valid_t04_sources = (
        SourceRef('body/context.json', 'a' * 64, field='/associations/0'),
        SourceRef('source.gds', '7' * 64, byte_offset=100, record_index=1),
        SourceRef('source.gds', '7' * 64, byte_offset=200, record_index=2),
        SourceRef('body/context.json', 'a' * 64, field='/shapes/0'),
        SourceRef('body/context.json', 'a' * 64, field='/shapes/4'),
        SourceRef('body/context.json', 'a' * 64, field='/shapes/2'),
        SourceRef('query/raw/net.txt', '8' * 64, line=3, column=1),
    )
    valid_t04_facts = FrozenMap({
        'claim': 'VDD',
        'observed_nets': ('VSS',),
        'rail_component': '9' * 64,
        'body_edge_length_nm': Fraction(20),
        'rail_edge_length_nm': Fraction(10),
        'body_candidates': ('BN.ext',),
        'rail_candidates': (path_objs[4],),
    })

    def _run_t04(obs: Observation):
        checks = tuple(
            RuleCheck(rule, 'violation', observations=(obs,)) if rule.id == 'T04.body'
            else RuleCheck(rule, 'pass')
            for rule in catalog.rules
        )
        return freeze_rule_audit(binding, RuleReport(version, catalog, checks), external_body_issues=(rail_issue,))

    valid_t04_obs = Observation('body_to_rail', ('MN0', *path_objs), 'violation', valid_t04_facts, valid_t04_sources)
    assert [i.code for i in _run_t04(valid_t04_obs).issues] == ['BodyTargetRailMismatch', 'RuleViolation']

    for bad_t04 in (
        replace(valid_t04_obs, facts=FrozenMap({**dict(valid_t04_facts), 'claim': None, 'observed_nets': ()})),
        replace(valid_t04_obs, facts=FrozenMap({**dict(valid_t04_facts), 'claim': 'VSS'})),
        replace(valid_t04_obs, facts=FrozenMap({**dict(valid_t04_facts), 'body_edge_length_nm': None})),
        replace(valid_t04_obs, sources=valid_t04_sources[:6]),
    ):
        assert [i.code for i in _run_t04(bad_t04).issues] == [
            'RuleViolation', 'BodyTargetRailMismatch', 'InconsistentExternalBodyAudit',
        ]


def test_r2_02_freeze_rule_audit_verifies_exact_object_sources_against_snapshot_state():
    from layauto_v2.constraints.drc_context import CheckedVersion
    from layauto_v2.constraints.result import Observation
    from layauto_v2.domain.geometry import source_value

    rules_doc = read_inputs(FIXTURE / 'site_config.yaml').value['tech']['rules']
    catalog = RuleCatalog.from_owner(rules_doc, SourceRef('tech/rules.yaml', 'd' * 64))
    binding = AuditBinding(
        ContentRef('sealed_context', 'run-r2', '1' * 64),
        ContentRef('target_intent', 'run-r2', '2' * 64),
        ContentRef('state_head', 'run-r2', '3' * 64),
        ContentRef('snapshot', 'run-r2', '4' * 64),
    )
    version = CheckedVersion(
        binding.context_ref,
        ContentRef('checkpoint', 'run-r2', '5' * 64),
        ContentRef('tool_run', 'run-r2', '6' * 64),
        binding.head_ref,
        binding.snapshot_ref,
        ContentRef('checkpoint', 'run-r2', '5' * 64),
        0,
    )

    body_file_src = SourceRef('body/context.json', 'a' * 64)
    gds_file_src = SourceRef('source.gds', '7' * 64)
    phys_file_src = SourceRef('tech/physical_profile.yaml', 'c' * 64)
    btap_n_pol_src = SourceRef('tech/drawn_layers.yaml', 'b' * 64, field='/layers/8')
    btap_p_pol_src = SourceRef('tech/drawn_layers.yaml', 'b' * 64, field='/layers/9')
    btap_n_pair_src = replace(btap_n_pol_src, field='/layers/8/electrical_connects')
    btap_p_pair_src = replace(btap_p_pol_src, field='/layers/9/electrical_connects')
    op_src = replace(phys_file_src, field='/operators/body_context~12')

    rec_176_id = 'e' * 64
    rec_240_id = '9' * 64
    rail_rec_id = 'f' * 64
    other_rail_id = '8' * 64
    rec_176_src = SourceRef('source.gds', '7' * 64, byte_offset=176, record_index=1)
    rec_240_src = SourceRef('source.gds', '7' * 64, byte_offset=240, record_index=2)
    rail_rec_src = SourceRef('source.gds', '7' * 64, byte_offset=2352, record_index=35)
    other_rail_src = SourceRef('source.gds', '7' * 64, byte_offset=2480, record_index=37)
    vss_query_src = SourceRef('query/raw/net_shapes_n_lo.txt', '5' * 64, line=3, column=1)
    vdd_query_src = SourceRef('query/raw/net_shapes_n_hi.txt', '6' * 64, line=3, column=1)
    vss_ev_sha = 'a1' * 32
    vdd_ev_sha = 'b2' * 32

    shapes = (
        FrozenMap({'id': 'BN.ext', 'layer': 'BODY_N', 'bbox': (Fraction(-20), Fraction(46), Fraction(0), Fraction(60))}),
        FrozenMap({'id': 'BP.ext', 'layer': 'BODY_P', 'bbox': (Fraction(-20), Fraction(70), Fraction(0), Fraction(84))}),
        FrozenMap({'id': 'MN.ext', 'layer': 'M1', 'bbox': (Fraction(-20), Fraction(48), Fraction(0), Fraction(58))}),
        FrozenMap({'id': 'MP.ext', 'layer': 'M1', 'bbox': (Fraction(-20), Fraction(72), Fraction(0), Fraction(82))}),
        FrozenMap({'id': 'TN.ext', 'layer': 'BTAP_N', 'bbox': (Fraction(-19), Fraction(48), Fraction(-17), Fraction(57))}),
        FrozenMap({'id': 'TP.ext', 'layer': 'BTAP_P', 'bbox': (Fraction(-19), Fraction(73), Fraction(-17), Fraction(81))}),
    )
    path_objs = (rec_176_id, 'BN.ext', 'TN.ext', 'MN.ext', rail_rec_id)
    assoc_src = replace(body_file_src, field='/associations/0')

    snapshot_state = FrozenMap({
        'geometry': FrozenMap({
            'records': FrozenMap({
                rec_176_id: FrozenMap({'source': source_value(rec_176_src)}),
                rec_240_id: FrozenMap({'source': source_value(rec_240_src)}),
                rail_rec_id: FrozenMap({'source': source_value(rail_rec_src)}),
                other_rail_id: FrozenMap({'source': source_value(other_rail_src)}),
            }),
        }),
        'layers': FrozenMap({
            'BTAP_N': FrozenMap({
                'policy': FrozenMap({
                    'source': source_value(btap_n_pol_src),
                    'declaration': FrozenMap({
                        'role': 'body_contact',
                        'enclosure_rule': 'T05.contact_enclosure',
                        'electrical_connects': ('BODY_N', 'M1'),
                    }),
                }),
            }),
            'BTAP_P': FrozenMap({
                'policy': FrozenMap({
                    'source': source_value(btap_p_pol_src),
                    'declaration': FrozenMap({
                        'role': 'body_contact',
                        'enclosure_rule': 'T05.contact_enclosure',
                        'electrical_connects': ('BODY_P', 'M1'),
                    }),
                }),
            }),
        }),
        'annotation': FrozenMap({
            'evidence': FrozenMap({
                vss_ev_sha: FrozenMap({
                    'record': FrozenMap({
                        'field_sources': FrozenMap({
                            'bbox_nm': FrozenMap({'sources': (source_value(vss_query_src),)}),
                            'schematic_name': FrozenMap({'sources': (source_value(vss_query_src),)}),
                        }),
                    }),
                }),
                vdd_ev_sha: FrozenMap({
                    'record': FrozenMap({
                        'field_sources': FrozenMap({
                            'bbox_nm': FrozenMap({'sources': (source_value(vdd_query_src),)}),
                            'schematic_name': FrozenMap({'sources': (source_value(vdd_query_src),)}),
                        }),
                    }),
                }),
            }),
        }),
        'body': FrozenMap({
            'binding': FrozenMap({
                'body_evidence': FrozenMap({
                    'sources': (source_value(body_file_src), source_value(gds_file_src)),
                    'payload': FrozenMap({'shapes': shapes}),
                }),
                'physical': FrozenMap({'sources': (source_value(phys_file_src),)}),
            }),
            'tap_audits': (
                FrozenMap({
                    'tap_id': 'TN.ext',
                    'layer': 'BTAP_N',
                    'threshold_nm': Fraction(1),
                    'body_margins_nm': (Fraction(1), Fraction(2), Fraction(17), Fraction(3)),
                    'rail_margins_nm': (Fraction(1), Fraction(0), Fraction(17), Fraction(1)),
                }),
            ),
            'paths': (
                FrozenMap({
                    'device_id': FrozenMap({'name': 'MN0'}),
                    'local_body_record_id': rec_176_id,
                    'external_body_id': 'BN.ext',
                    'tap_id': 'TN.ext',
                    'external_rail_id': 'MN.ext',
                    'rail_record_id': rail_rec_id,
                    'association_source': source_value(assoc_src),
                    'context_claim': 'VDD',
                    'observed_net_ids': (FrozenMap({'name': 'VSS'}),),
                    'rail_component_ref': FrozenMap({'sha256': '3' * 64}),
                    'body_edge_length_nm': Fraction(14),
                    'rail_edge_length_nm': Fraction(10),
                    'evidence_refs': (FrozenMap({'sha256': vss_ev_sha}),),
                }),
            ),
        }),
    })

    # 1. T05 exact source verification (BTAP_N vs BTAP_P, conductor shape, physical operator):
    t05_rule = next(r for r in catalog.rules if r.id == 'T05.contact_enclosure')
    param_src = t05_rule.location('parameters/enclosure_nm')
    tn_src = replace(body_file_src, field='/shapes/4')
    tp_src = replace(body_file_src, field='/shapes/5')
    bn_src = replace(body_file_src, field='/shapes/0')
    mn_src = replace(body_file_src, field='/shapes/2')
    mp_src = replace(body_file_src, field='/shapes/3')

    tap_issue = _sample_item(
        0,
        check='external_tap_enclosure',
        code='BodyTapEnclosureFailure',
        field='/shapes/4',
        object_ids=('TN.ext', 'BN.ext', 'MN.ext'),
        device_ids=('MN0',),
        association_indices=(0,),
        tap_id='TN.ext',
    )
    t05_body_pass = Observation(
        'external_enclosure',
        ('TN.ext', 'BN.ext'),
        'pass',
        FrozenMap({
            'connector_layer': 'BTAP_N',
            'side_layer': 'BODY_N',
            'side': 'body',
            'candidate_ids': ('BN.ext',),
            'margins_nm': (Fraction(1), Fraction(2), Fraction(17), Fraction(3)),
            'threshold_nm': 1,
            'connector_bbox_nm': shapes[4]['bbox'],
            'conductor_bbox_nm': shapes[0]['bbox'],
        }),
        (tn_src, bn_src, btap_n_pair_src, param_src, op_src),
    )
    t05_rail_viol = Observation(
        'external_enclosure',
        ('TN.ext', 'MN.ext'),
        'violation',
        FrozenMap({
            'connector_layer': 'BTAP_N',
            'side_layer': 'M1',
            'side': 'rail',
            'candidate_ids': ('MN.ext',),
            'margins_nm': (Fraction(1), Fraction(0), Fraction(17), Fraction(1)),
            'threshold_nm': 1,
            'connector_bbox_nm': shapes[4]['bbox'],
            'conductor_bbox_nm': shapes[2]['bbox'],
        }),
        (tn_src, mn_src, btap_n_pair_src, param_src, op_src),
    )

    def _audit_t05(*obs_rows: Observation):
        checks = tuple(
            RuleCheck(rule, 'violation', observations=obs_rows) if rule.id == 'T05.contact_enclosure'
            else RuleCheck(rule, 'pass')
            for rule in catalog.rules
        )
        return freeze_rule_audit(
            binding,
            RuleReport(version, catalog, checks),
            external_body_issues=(tap_issue,),
            snapshot_state=snapshot_state,
        )

    assert [i.code for i in _audit_t05(t05_body_pass, t05_rail_viol).issues] == [
        'BodyTapEnclosureFailure', 'RuleViolation',
    ]
    for bad_obs_pair in (
        # R2-02(a): BTAP_N declaration replaced with BTAP_P on violating observation
        (t05_body_pass, replace(t05_rail_viol, sources=(tn_src, mn_src, btap_p_pair_src, param_src, op_src))),
        # R2-02(a) passing-side variant: BTAP_N declaration replaced with BTAP_P on passing observation only
        (replace(t05_body_pass, sources=(tn_src, bn_src, btap_p_pair_src, param_src, op_src)), t05_rail_viol),
        # Wrong conductor shape source (MP.ext instead of MN.ext)
        (t05_body_pass, replace(t05_rail_viol, sources=(tn_src, mp_src, btap_n_pair_src, param_src, op_src))),
        # Wrong physical operator SHA-256
        (t05_body_pass, replace(t05_rail_viol, sources=(
            tn_src, mn_src, btap_n_pair_src, param_src, replace(op_src, sha256='0' * 64),
        ))),
    ):
        assert [i.code for i in _audit_t05(*bad_obs_pair).issues] == [
            'RuleViolation', 'BodyTapEnclosureFailure', 'InconsistentExternalBodyAudit',
        ]

    # 2. T04 exact source verification (TN.ext vs TP.ext, GDS offset 176 vs 240, rail GDS offset, net query source):
    rail_issue = _sample_item(
        0,
        check='external_rail_claim',
        code='BodyTargetRailMismatch',
        field='/associations/0/expected_semantic_rail',
        object_ids=path_objs,
        device_ids=('MN0',),
        association_indices=(0,),
        tap_id='TN.ext',
        path_objects=path_objs,
    )
    t04_sources = (assoc_src, rec_176_src, rail_rec_src, bn_src, tn_src, mn_src, vss_query_src)
    t04_obs = Observation(
        'body_to_rail',
        ('MN0', *path_objs),
        'violation',
        FrozenMap({
            'claim': 'VDD',
            'observed_nets': ('VSS',),
            'rail_component': '3' * 64,
            'body_edge_length_nm': Fraction(14),
            'rail_edge_length_nm': Fraction(10),
            'body_candidates': ('BN.ext',),
            'rail_candidates': (rail_rec_id,),
        }),
        t04_sources,
    )

    def _audit_t04(obs: Observation):
        checks = tuple(
            RuleCheck(rule, 'violation', observations=(obs,)) if rule.id == 'T04.body'
            else RuleCheck(rule, 'pass')
            for rule in catalog.rules
        )
        return freeze_rule_audit(
            binding,
            RuleReport(version, catalog, checks),
            external_body_issues=(rail_issue,),
            snapshot_state=snapshot_state,
        )

    assert [i.code for i in _audit_t04(t04_obs).issues] == ['BodyTargetRailMismatch', 'RuleViolation']
    for bad_srcs in (
        # R2-02(b): TN.ext (/shapes/4) replaced with TP.ext (/shapes/5)
        (assoc_src, rec_176_src, rail_rec_src, bn_src, tp_src, mn_src, vss_query_src),
        # R2-02(c): GDS record offset 176 replaced with 240
        (assoc_src, rec_240_src, rail_rec_src, bn_src, tn_src, mn_src, vss_query_src),
        # Local M1 rail GDS record replaced with another M1 GDS record
        (assoc_src, rec_176_src, other_rail_src, bn_src, tn_src, mn_src, vss_query_src),
        # External rail MN.ext replaced with MP.ext
        (assoc_src, rec_176_src, rail_rec_src, bn_src, tn_src, mp_src, vss_query_src),
        # Net query evidence source replaced with VDD query source
        (assoc_src, rec_176_src, rail_rec_src, bn_src, tn_src, mn_src, vdd_query_src),
    ):
        assert [i.code for i in _audit_t04(replace(t04_obs, sources=bad_srcs)).issues] == [
            'RuleViolation', 'BodyTargetRailMismatch', 'InconsistentExternalBodyAudit',
        ]


def test_r3_01_freeze_rule_audit_rejects_shared_tampered_layer_source_against_drawn_owner():
    """R3-01: Even if snapshot_state['layers']['BTAP_N'] AND T05 observations share BTAP_P's source,
    freeze_rule_audit(drawn=...) rejects both clean-pass and violating reports against the bound drawn owner."""
    from dataclasses import replace
    from fractions import Fraction
    from layauto_v2.constraints.drc_context import CheckedVersion
    from layauto_v2.constraints.result import Observation, RuleCheck, RuleReport
    from layauto_v2.domain.evidence import EvidenceRecord, SourceFile
    from layauto_v2.domain.geometry import source_value
    from layauto_v2.domain.publication import AuditBinding, ContentRef
    from layauto_v2.importers.config import load_document
    from layauto_v2.tech.rules import RuleCatalog

    parsed = read_inputs(FIXTURE / 'site_config.yaml')
    rules_doc = parsed.value['tech']['rules']
    drawn_doc = parsed.value['tech']['drawn']
    drawn_uri = parsed.value['tech_bundle']['owners']['drawn']['path']
    drawn_src = next(s for s in parsed.sources if s.uri == drawn_uri)
    drawn_owner = EvidenceRecord('drawn', drawn_doc, (drawn_src.ref(),))
    catalog = RuleCatalog.from_owner(rules_doc, SourceRef('tech/rules.yaml', 'a' * 64))
    ref = lambda kind: ContentRef(kind, 'r3-01-unit', 'b' * 64)
    version = CheckedVersion(ref('sealed_context'), ref('checkpoint'), ref('tool_run'), ref('state_head'),
                             ref('snapshot'), ref('checkpoint'), 1)
    binding = AuditBinding(ref('sealed_context'), ref('target_intent'), ref('state_head'), ref('snapshot'))

    btap_n_idx, btap_n_decl = next((i, r) for i, r in enumerate(drawn_doc['layers']) if r['name'] == 'BTAP_N')
    btap_p_idx, btap_p_decl = next((i, r) for i, r in enumerate(drawn_doc['layers']) if r['name'] == 'BTAP_P')
    btap_n_policy_src = SourceRef(drawn_uri, drawn_src.sha256, field=f'/layers/{btap_n_idx}')
    btap_p_policy_src = SourceRef(drawn_uri, drawn_src.sha256, field=f'/layers/{btap_p_idx}')
    btap_n_pair_src = SourceRef(drawn_uri, drawn_src.sha256, field=f'/layers/{btap_n_idx}/electrical_connects')
    btap_p_pair_src = SourceRef(drawn_uri, drawn_src.sha256, field=f'/layers/{btap_p_idx}/electrical_connects')

    body_sha = 'c' * 64
    phys_sha = 'd' * 64
    tn_src = SourceRef('body/context.json', body_sha, field='/shapes/4')
    bn_src = SourceRef('body/context.json', body_sha, field='/shapes/0')
    mn_src = SourceRef('body/context.json', body_sha, field='/shapes/2')
    param_src = next(r for r in catalog.rules if r.id == 'T05.contact_enclosure').location('parameters/enclosure_nm')
    op_src = SourceRef('tech/physical.json', phys_sha, field='/operators/body_context~12')

    # Tampered snapshot_state where BTAP_N's policy.source is overwritten with BTAP_P's /layers/<idx>.
    tampered_layers = FrozenMap({
        'BTAP_N': FrozenMap({'policy': FrozenMap({'declaration': btap_n_decl, 'source': source_value(btap_p_policy_src)})}),
        'BTAP_P': FrozenMap({'policy': FrozenMap({'declaration': btap_p_decl, 'source': source_value(btap_p_policy_src)})}),
    })
    clean_layers = FrozenMap({
        'BTAP_N': FrozenMap({'policy': FrozenMap({'declaration': btap_n_decl, 'source': source_value(btap_n_policy_src)})}),
        'BTAP_P': FrozenMap({'policy': FrozenMap({'declaration': btap_p_decl, 'source': source_value(btap_p_policy_src)})}),
    })

    # 1. Clean normal pass report where T05 shares the tampered BTAP_P source for BTAP_N:
    good_pass_obs = Observation(
        'external_enclosure',
        ('TN.ext', 'BN.ext'),
        'pass',
        FrozenMap({
            'connector_layer': 'BTAP_N', 'side_layer': 'BODY_N', 'side': 'body',
            'candidate_ids': ('BN.ext',),
            'margins_nm': (Fraction(1), Fraction(2), Fraction(17), Fraction(3)),
            'threshold_nm': 1,
            'connector_bbox_nm': (Fraction(-24), Fraction(20), Fraction(-20), Fraction(30)),
            'conductor_bbox_nm': (Fraction(-25), Fraction(18), Fraction(-3), Fraction(33)),
        }),
        (tn_src, bn_src, btap_n_pair_src, param_src, op_src),
    )
    tampered_pass_obs = replace(good_pass_obs, sources=(tn_src, bn_src, btap_p_pair_src, param_src, op_src))

    clean_checks = tuple(
        RuleCheck(rule, 'pass', observations=(good_pass_obs,)) if rule.id == 'T05.contact_enclosure'
        else RuleCheck(rule, 'pass')
        for rule in catalog.rules
    )
    clean_audit = freeze_rule_audit(
        binding, RuleReport(version, catalog, clean_checks),
        snapshot_state=FrozenMap({'layers': clean_layers}), drawn=drawn_owner,
    )
    assert clean_audit.issues == ()

    tampered_pass_checks = tuple(
        RuleCheck(rule, 'pass', observations=(tampered_pass_obs,)) if rule.id == 'T05.contact_enclosure'
        else RuleCheck(rule, 'pass')
        for rule in catalog.rules
    )
    tampered_pass_audit = freeze_rule_audit(
        binding, RuleReport(version, catalog, tampered_pass_checks),
        snapshot_state=FrozenMap({'layers': tampered_layers}), drawn=drawn_owner,
    )
    assert [i.code for i in tampered_pass_audit.issues] == ['InconsistentRuleResult']

    # 2. Violating report where BOTH snapshot_state['layers']['BTAP_N'] AND T05 observations share BTAP_P's source:
    shapes = (
        FrozenMap({'id': 'BN.ext', 'layer': 'BODY_N', 'bbox': (Fraction(-25), Fraction(18), Fraction(-3), Fraction(33))}),
        FrozenMap({'id': 'BP.ext', 'layer': 'BODY_P', 'bbox': (Fraction(-25), Fraction(40), Fraction(-3), Fraction(55))}),
        FrozenMap({'id': 'MN.ext', 'layer': 'M1', 'bbox': (Fraction(-25), Fraction(20), Fraction(-3), Fraction(31))}),
        FrozenMap({'id': 'MP.ext', 'layer': 'M1', 'bbox': (Fraction(-25), Fraction(42), Fraction(-3), Fraction(53))}),
        FrozenMap({'id': 'TN.ext', 'layer': 'BTAP_N', 'bbox': (Fraction(-24), Fraction(20), Fraction(-20), Fraction(30))}),
    )
    tampered_viol_state = FrozenMap({
        'layers': tampered_layers,
        'body': FrozenMap({
            'binding': FrozenMap({
                'body_evidence': FrozenMap({
                    'payload': FrozenMap({'shapes': shapes}),
                    'sources': (source_value(SourceRef('body/context.json', body_sha)),
                                source_value(SourceRef('source.gds', 'e' * 64))),
                }),
                'physical': FrozenMap({'sources': (source_value(SourceRef('tech/physical.json', phys_sha)),)}),
            }),
            'tap_audits': (FrozenMap({
                'tap_id': 'TN.ext', 'layer': 'BTAP_N', 'threshold_nm': 1,
                'body_margins_nm': (Fraction(1), Fraction(2), Fraction(17), Fraction(3)),
                'rail_margins_nm': (Fraction(1), Fraction(0), Fraction(17), Fraction(1)),
            }),),
        }),
    })
    tap_issue = _sample_item(
        0, check='external_tap_enclosure', code='BodyTapEnclosureFailure', field='/shapes/4',
        object_ids=('TN.ext', 'BN.ext', 'MN.ext'), device_ids=('MN0',), association_indices=(0,),
        tap_id='TN.ext', path_objects=None,
    )
    tap_issue = FrozenMap({**dict(tap_issue), 'source': source_value(tn_src)})
    tampered_viol_obs = Observation(
        'external_enclosure',
        ('TN.ext', 'MN.ext'),
        'violation',
        FrozenMap({
            'connector_layer': 'BTAP_N', 'side_layer': 'M1', 'side': 'rail',
            'candidate_ids': ('MN.ext',),
            'margins_nm': (Fraction(1), Fraction(0), Fraction(17), Fraction(1)),
            'threshold_nm': 1,
            'connector_bbox_nm': shapes[4]['bbox'],
            'conductor_bbox_nm': shapes[2]['bbox'],
        }),
        (tn_src, mn_src, btap_p_pair_src, param_src, op_src),
    )
    tampered_viol_checks = tuple(
        RuleCheck(rule, 'violation', observations=(tampered_pass_obs, tampered_viol_obs))
        if rule.id == 'T05.contact_enclosure' else RuleCheck(rule, 'pass')
        for rule in catalog.rules
    )
    tampered_viol_audit = freeze_rule_audit(
        binding, RuleReport(version, catalog, tampered_viol_checks),
        external_body_issues=(tap_issue,), snapshot_state=tampered_viol_state, drawn=drawn_owner,
    )
    codes = [i.code for i in tampered_viol_audit.issues]
    assert 'InconsistentRuleResult' in codes
    assert 'InconsistentExternalBodyAudit' in codes


