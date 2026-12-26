"""Exact, read-only body context proofs, separate from the local graph.

This neutral evaluator checks internal source/owner closure. Its caller owns
captured-byte authentication; no expected net name creates a physical edge.
"""
from __future__ import annotations

from dataclasses import dataclass, replace
from fractions import Fraction
from typing import TYPE_CHECKING, Literal, cast

if TYPE_CHECKING:
    from layauto_v2.state.analysis_annotation import AnalysisAnnotationDraft
    from layauto_v2.state.mutation import ProposedInitialState

from layauto_v2.domain.channel_identity import RationalRect
from layauto_v2.domain.circuit import SemanticCircuitDraft
from layauto_v2.domain.codec import FrozenMap, Value, rational
from layauto_v2.domain.evidence import EvidenceRecord, SourceRef
from layauto_v2.domain.geometry import (
    UnitBinding, evidence_value, integer, mapping, sequence, source_value, text,
)
from layauto_v2.domain.identifiers import CellId, NetId, QueryKey, identity_value
from layauto_v2.domain.local_connectivity import LocalRef
from layauto_v2.domain.net_annotation import (
    AnnotationRef, NetEvidence, policy_for_operands, sha, validate_annotation_graph,
)
from layauto_v2.domain.publication import (
    SnapshotDiagnosticError, validate_external_body_issues_structure,
)
from layauto_v2.domain.results import EvidenceIssue
from layauto_v2.domain.source_location import ref_from_location
from layauto_v2.domain.terminal_relations import ROLES, validate_terminal_graph
from layauto_v2.state.annotation import AnnotationDraft, DRAFT_TYPES as ANNOTATION_TYPES
from layauto_v2.state.local_connectivity import LocalConnectivityDraft
from layauto_v2.tech.schema import SchemaError, validate_payload
from .channel_identity import ChannelIdentityDraft, DRAFT_TYPES as CHANNEL_TYPES


class BodyProblem(ValueError):
    """A located owner policy outside the implemented body context contract."""

    def __init__(self, issue: EvidenceIssue) -> None:
        self.issue = issue
        super().__init__(issue.message)


def _unsupported(source: SourceRef, field: str, message: str) -> BodyProblem:
    return BodyProblem(EvidenceIssue('unsupported', 'UnsupportedBodyOperator', message,
                                     replace(source, field=field)))


_PROFILE = FrozenMap({
    'id': 'toy_readonly_tapcell_context/2', 'operator_ref': 'body_context/2',
    'coordinates': 'source local frame; integer nominal nm; identity transform only',
    'geometry_scope': 'external x<=frame left; never exported',
    'source_binding': 'actual source GDS bytes, top, FRAME and exact body/rail object identities required',
    'types': {'TOY_N': ('BODY_N', 'BTAP_N'), 'TOY_P': ('BODY_P', 'BTAP_P')},
    'missing_support': 'pre_context reject', 'geometry_failure': 'sealed_no_publication reject',
    'unique_matches_required': True,
})
_EXTRACTION = FrozenMap({
    'id': 'toy_device_terminal_context/2', 'cardinality': 'one_to_one',
    'device_reduction': 'forbidden', 'mapping_missing_or_ambiguous': 'typed_fail',
    'sd_policy': 'left connected component of OD minus channel is S, right is D; ordered terminals, swap unsupported',
    'body_operator': 'one same-type local body enclosing active; local graph separate; selected bound read-only external tapcell context supports body-to-rail association by exact geometry; no implicit edge from names',
    'gate_operator': 'POLY conductor continuous through channels; never an OD S-to-D conductor edge',
    'body_operator_ref': 'body_context/2',
})
_OPERATOR = ('same-type positive-length boundary-edge continuation local body to external body; '
             'unique typed external BTAP overlaps and is enclosed by exactly one external body and rail; '
             'external M1 rail uniquely continues local M1 at frame boundary; semantic rail checked only '
             'after geometry; no local graph union')
_RULES = {
    'T04.body': FrozenMap({
        'scope': 'local active/body and separate read-only context body chain',
        'predicate': 'matching local body encloses active >=10; no opposite body positive-area overlap in either local or external domain; bound external tapcell context proves body association to target rail',
        'relation_basis': 'same_component', 'required_relation_assurance': 'exact_local_components_plus_bound_context_association',
        'exact_evaluator_ref': 'w004-toy-predicate/T04.body/2'}),
    'T05.contact_enclosure': FrozenMap({
        'scope': 'local CONTACT,VIA0,GCONTACT; separately context BTAP_N/BTAP_P',
        'predicate': 'exactly one region on each side encloses connector >=1 nm on all sides',
        'relation_basis': 'geometry_only', 'required_relation_assurance': 'none',
        'exact_evaluator_ref': 'w004-toy-predicate/T05.contact_enclosure/2'}),
    'T08.terminal_graph': FrozenMap({
        'scope': 'all device terminals and conductor components',
        'predicate': 'ordered D/G/S agree with local exact components; B uses separately proven context association; no union by labels',
        'relation_basis': 'same_component', 'required_relation_assurance': 'exact_local_components_plus_bound_context_association',
        'exact_evaluator_ref': 'w004-toy-predicate/T08.terminal_graph/2'}),
}


@dataclass(frozen=True)
class LocalBodyCheck:
    check: str
    applicable: bool
    status: Literal['passed', 'failed', 'blocked']
    object_ids: tuple[str, ...]
    source: SourceRef
    issue: EvidenceIssue | None = None


@dataclass(frozen=True)
class BodyEvaluationAudit:
    body: FrozenMap
    issues: tuple[EvidenceIssue, ...]
    local_checks: tuple[LocalBodyCheck, ...]
    blocking_issues: tuple[EvidenceIssue, ...]
    external_issues: tuple[FrozenMap, ...]

    @property
    def local_verified(self) -> bool:
        return (bool(self.local_checks)
                and all(item.status == 'passed' for item in self.local_checks)
                and not self.blocking_issues)


@dataclass(frozen=True)
class _DrawnBodyRecord:
    sha256: str
    layer: str
    rect_nm: RationalRect


@dataclass(frozen=True)
class _ComponentNetOperand:
    component_ref_value: FrozenMap
    observed_net_ids: tuple[NetId, ...]
    evidence_ref_values: tuple[FrozenMap, ...]


@dataclass(frozen=True)
class _DeviceLocalProof:
    device_name: str
    device_id_value: FrozenMap
    body_layer: str
    tap_layer: str
    channel_value: FrozenMap | None
    active_sha: str | None
    assoc_index: int
    association: FrozenMap | None
    local_body: _DrawnBodyRecord | None
    local_declared: _DrawnBodyRecord | None
    rail: _DrawnBodyRecord | None
    active_margins: tuple[Fraction, Fraction, Fraction, Fraction] | None
    active_ok: bool
    local_body_node_ref: Value
    local_body_component_ref: Value
    rail_node_ref: Value
    rail_component_ref: Value
    fields_exist: bool
    local_typed: bool
    ext_typed: bool
    typed: bool
    exact_seeds: tuple[NetEvidence, ...]
    active_issue: EvidenceIssue | None
    body_target_issue: EvidenceIssue | None
    local_type_issue: EvidenceIssue | None
    ext_type_issue: EvidenceIssue | None
    wrong_ext_objects: tuple[str, ...]
    declared_body_issue: EvidenceIssue | None
    rail_target_issue: EvidenceIssue | None
    local_rail_query_issue: EvidenceIssue | None


def _owners_from_records(physical: EvidenceRecord, drawn: EvidenceRecord,
                         rules: EvidenceRecord) -> tuple[Fraction, Fraction]:
    for owner, kind in ((physical, 'physical'), (drawn, 'drawn'), (rules, 'rules')):
        failure: SchemaError | None = None
        try:
            validate_payload(owner.payload, kind)
        except SchemaError as exc:
            failure = exc
        if failure is not None:
            raise _unsupported(owner.sources[0], failure.path or '/', 'invalid body owner: ' + str(failure)) from failure
    for group, expected in (('body_context_profile', _PROFILE), ('device_extraction_contract', _EXTRACTION)):
        actual = mapping(physical.payload[group])
        for key, value in expected.items():
            if actual.get(key) != value:
                raise _unsupported(physical.sources[0], '/' + group + '/' + key, 'unsupported consumed body policy')
    operators = mapping(physical.payload['operators'])
    if (operators.get('body_context/2') != _OPERATOR
            or 'body_context/2' not in sequence(physical.payload['required_operator_refs'])):
        raise _unsupported(physical.sources[0], '/operators/body_context~12', 'required body operator is unavailable or changed')
    rows = tuple(mapping(row) for row in sequence(drawn.payload['layers']))
    for name, body_layer in (('BTAP_N', 'BODY_N'), ('BTAP_P', 'BODY_P')):
        matches = tuple((i, row) for i, row in enumerate(rows) if row['name'] == name)
        if len(matches) != 1:
            raise _unsupported(drawn.sources[0], '/layers', 'body tap layer must resolve uniquely')
        index, row = matches[0]
        for key, expected_value in (
                ('role', 'body_contact'), ('purpose', 'drawing'),
                ('electrical_connects', (body_layer, 'M1')),
                ('contact_predicate', 'positive_area_overlap_with_exactly_one_effective_region_on_each_side'),
                ('enclosure_rule', 'T05.contact_enclosure')):
            if row.get(key) != expected_value:
                raise _unsupported(drawn.sources[0], f'/layers/{index}/{key}', 'unsupported external body tap declaration')
    found: dict[str, FrozenMap] = {}
    for name, expected in _RULES.items():
        matches = tuple((i, mapping(row)) for i, row in enumerate(sequence(rules.payload['rules']))
                        if mapping(row)['id'] == name)
        if len(matches) != 1:
            raise _unsupported(rules.sources[0], '/rules', 'body rule must resolve uniquely')
        index, row = matches[0]
        for key, rule_value in (*expected.items(), ('schema_version', 'w004-toy-rule/2'),
                                    ('unit', 'nm'), ('missing_context_policy', 'reject_indeterminate'), ('required', True)):
            if row.get(key) != rule_value:
                raise _unsupported(rules.sources[0], f'/rules/{index}/{key}', 'unsupported consumed body rule')
        found[name] = row
    if mapping(found['T08.terminal_graph']['parameters']) != FrozenMap({'terminal_order': ('D', 'G', 'S', 'B')}):
        raise _unsupported(rules.sources[0], '/rules', 'unsupported body terminal ordering')
    active = mapping(found['T04.body']['parameters'])
    tap = mapping(found['T05.contact_enclosure']['parameters'])
    if set(active) != {'active_enclosure_nm'} or set(tap) != {'enclosure_nm'}:
        raise _unsupported(rules.sources[0], '/rules', 'unsupported body enclosure parameters')
    # Rule scalar schema uses native integer nm; rational() decodes only the
    # numerator/denominator wire representation used by unit declarations.
    active_value, tap_value = active['active_enclosure_nm'], tap['enclosure_nm']
    if type(active_value) is not int or type(tap_value) is not int:
        raise _unsupported(rules.sources[0], '/rules', 'body enclosure thresholds require native integer nm')
    active_nm, tap_nm = Fraction(active_value), Fraction(tap_value)
    if active_nm < 0 or tap_nm < 0:
        raise _unsupported(rules.sources[0], '/rules', 'body enclosure threshold cannot be negative')
    return active_nm, tap_nm


def _owners(channels: ChannelIdentityDraft) -> tuple[Fraction, Fraction]:
    binding = channels.local.binding
    return _owners_from_records(binding.physical, binding.drawn, binding.rules)


def _rectangle(value: Value) -> RationalRect:
    values = sequence(value)
    if len(values) != 4 or any(type(item) is not int for item in values):
        raise ValueError('context rectangle requires four native integer nm coordinates')
    return RationalRect(*(Fraction(cast(int, item)) for item in values))


def positive_area(left: RationalRect, right: RationalRect) -> bool:
    return min(left.x1, right.x1) > max(left.x0, right.x0) and min(left.y1, right.y1) > max(left.y0, right.y0)


def edge_length(left: RationalRect, right: RationalRect) -> Fraction:
    if left.x1 == right.x0 or right.x1 == left.x0:
        return max(Fraction(0), min(left.y1, right.y1) - max(left.y0, right.y0))
    if left.y1 == right.y0 or right.y1 == left.y0:
        return max(Fraction(0), min(left.x1, right.x1) - max(left.x0, right.x0))
    return Fraction(0)


def enclosure(outer: RationalRect, inner: RationalRect) -> tuple[Fraction, Fraction, Fraction, Fraction]:
    return inner.x0 - outer.x0, inner.y0 - outer.y0, outer.x1 - inner.x1, outer.y1 - inner.y1


def frame_edge_length(local: RationalRect, external: RationalRect, frame: RationalRect) -> Fraction:
    """Only vertical continuation at the declared local frame's left edge."""
    if local.x0 != frame.x0 or external.x1 != frame.x0:
        return Fraction(0)
    return max(Fraction(0), min(local.y1, external.y1) - max(local.y0, external.y0))


def _unique_strs(values: tuple[str, ...]) -> tuple[str, ...]:
    return tuple(dict.fromkeys(v for v in values if v))


def _device_key(device_map: FrozenMap) -> tuple[str, str]:
    cell_val = device_map['cell']
    cell_name = cell_val if type(cell_val) is str else text(mapping(cell_val)['name'])
    return cell_name, text(device_map['name'])


def _evaluate_body_core(
    *,
    layout_top: str,
    gds_source: SourceRef,
    nominal_tick_m: Fraction,
    unit_ref_value: FrozenMap,
    drawn_records: tuple[_DrawnBodyRecord, ...],
    nodes_by_owner: dict[str, tuple[FrozenMap, ...]],
    components_by_node: dict[str, tuple[FrozenMap, ...]],
    source_circuit: SemanticCircuitDraft,
    channel_by_device_key: dict[tuple[str, str], FrozenMap],
    active_by_channel_sha: dict[str, str],
    net_evidence: tuple[NetEvidence, ...],
    component_summaries: tuple[_ComponentNetOperand, ...],
    derived: EvidenceRecord,
    drawn: EvidenceRecord,
    physical: EvidenceRecord,
    rules: EvidenceRecord,
    body: EvidenceRecord,
    allowed: set[tuple[Value, Value]],
    local_ref_value: FrozenMap,
    channel_binding_ref_value: FrozenMap,
    annotation_binding_ref_value: FrozenMap,
) -> BodyEvaluationAudit:
    if any((ref.uri, ref.sha256) not in allowed for ref in body.sources):
        raise ValueError('body sources belong to another capture')
    if body.sources[1] != gds_source or body.sources[0].uri == body.sources[1].uri:
        raise ValueError('body source roles or local graph disagree with the common input')
    failure: SchemaError | None = None
    try:
        validate_payload(body.payload, 'body')
    except SchemaError as exc:
        failure = exc
    if failure is not None:
        raise ValueError('body evidence has an invalid neutral schema') from failure
    active_threshold, tap_threshold = _owners_from_records(physical, drawn, rules)
    doc = body.payload
    origin = body.sources[0]

    local_checks: list[LocalBodyCheck] = []
    issues: list[EvidenceIssue] = []
    blocking_issues: list[EvidenceIssue] = []
    pending_external: list[dict[str, object]] = []

    def make_issue(code: str, field: str, message: str) -> EvidenceIssue:
        return EvidenceIssue('binding', code, message, replace(origin, field=field))

    def record_local(check: str, applicable: bool, status: Literal['passed', 'failed', 'blocked'],
                     object_ids: tuple[str, ...], field: str, issue_item: EvidenceIssue | None = None) -> None:
        loc = replace(origin, field=field) if issue_item is None else issue_item.source
        local_checks.append(LocalBodyCheck(check, applicable, status, object_ids, loc, issue_item))

    def emit_blocking(issue_item: EvidenceIssue) -> None:
        issues.append(issue_item)
        blocking_issues.append(issue_item)

    def emit_external(check: str, issue_item: EvidenceIssue, *, object_ids: tuple[str, ...],
                      device_ids: tuple[str, ...], association_indices: tuple[int, ...],
                      tap_id: str | None, path_objects: tuple[str, ...] | None) -> None:
        issues.append(issue_item)
        pending_external.append({
            'check': check,
            'category': issue_item.category,
            'code': issue_item.code,
            'message': issue_item.message,
            'source': source_value(issue_item.source),
            'object_ids': _unique_strs(object_ids),
            'device_ids': device_ids,
            'association_indices': association_indices,
            'tap_id': tap_id,
            'path_objects': path_objects,
        })

    # Step 1a: Global source, profile, unit, local_bindings, frame, scope, opposite pairs and association coverage.
    body_gds = mapping(doc['source_gds'])
    declared_uri = body_gds['uri']
    selected_refs = {(uri, digest_val) for uri, digest_val in allowed if uri == declared_uri}
    wrong_role = bool(selected_refs) and selected_refs != {(body.sources[1].uri, body.sources[1].sha256)}
    if body_gds['sha256'] != body.sources[1].sha256 or doc['top'] != layout_top or wrong_role:
        src_issue = make_issue('BodySourceBindingMismatch', '/source_gds',
                               'body source GDS or top differs from actual local geometry')
        record_local('source_gds_binding', True, 'failed', (layout_top,), '/source_gds', src_issue)
        emit_blocking(src_issue)
    else:
        record_local('source_gds_binding', True, 'passed', (layout_top,), '/source_gds')

    if (doc['profile_ref'] != _PROFILE['id'] or doc['operator_ref'] != _PROFILE['operator_ref']
            or doc['coordinate_frame'] != 'source local frame; identity transform'):
        prof_issue = make_issue('BodyProfileBindingMismatch', '/profile_ref',
                                'body context has a different selected profile or transform')
        record_local('profile_binding', True, 'failed', (cast(str, doc['profile_ref']),), '/profile_ref', prof_issue)
        emit_blocking(prof_issue)
    else:
        record_local('profile_binding', True, 'passed', (cast(str, doc['profile_ref']),), '/profile_ref')

    if rational(mapping(doc['unit'])['metres_per_tick']) != nominal_tick_m:
        unit_issue = make_issue('BodyUnitMismatch', '/unit', 'body context nominal unit differs from actual source')
        record_local('unit_binding', True, 'failed', ('nm',), '/unit', unit_issue)
        emit_blocking(unit_issue)
    else:
        record_local('unit_binding', True, 'passed', ('nm',), '/unit')

    record_by_sha = {rec.sha256: rec for rec in drawn_records}
    local_rows = tuple(mapping(row) for row in sequence(doc['local_bindings']))
    external_rows = tuple(mapping(row) for row in sequence(doc['shapes']))
    context_local: dict[str, _DrawnBodyRecord] = {}
    local_bindings: list[FrozenMap] = []
    ids: set[str] = set()
    for index, row in enumerate(local_rows):
        name = cast(str, row['id'])
        if name in ids:
            dup_local = make_issue('BodyDuplicateIdentity', f'/local_bindings/{index}/id',
                                   'duplicate body context identity')
            record_local('local_binding_unique_id', True, 'failed', (name,), f'/local_bindings/{index}/id', dup_local)
            emit_blocking(dup_local)
        else:
            record_local('local_binding_unique_id', True, 'passed', (name,), f'/local_bindings/{index}/id')
        ids.add(name)
        rect = _rectangle(row['bbox'])
        matches = tuple(rec for rec in drawn_records if rec.layer == row['layer'] and rec.rect_nm == rect)
        local_bindings.append(FrozenMap({
            'id': name,
            'source': source_value(replace(origin, field=f'/local_bindings/{index}')),
            'record_ids': tuple(rec.sha256 for rec in matches),
            'bbox_nm': rect.bounds,
            'layer': row['layer'],
        }))
        if len(matches) != 1:
            bind_issue = make_issue('BodyObjectBindingMismatch', f'/local_bindings/{index}',
                                    'local context object has no unique exact drawn match')
            record_local('local_object_binding', True, 'failed', (name,), f'/local_bindings/{index}', bind_issue)
            emit_blocking(bind_issue)
        else:
            context_local[name] = matches[0]
            record_local('local_object_binding', True, 'passed', (name, matches[0].sha256), f'/local_bindings/{index}')

    ext: dict[str, FrozenMap] = {}
    ext_rects: dict[str, RationalRect] = {}
    ext_index: dict[str, int] = {}
    for index, row in enumerate(external_rows):
        name = cast(str, row['id'])
        if name in ids:
            dup_ext = make_issue('BodyDuplicateIdentity', f'/shapes/{index}/id',
                                 'duplicate local/external context identity')
            record_local('external_shape_unique_id', True, 'failed', (name,), f'/shapes/{index}/id', dup_ext)
            emit_blocking(dup_ext)
        else:
            record_local('external_shape_unique_id', True, 'passed', (name,), f'/shapes/{index}/id')
        ids.add(name)
        ext[name], ext_rects[name], ext_index[name] = row, _rectangle(row['bbox']), index

    frame_name = cast(str, doc['frame_id'])
    frame = context_local.get(frame_name)
    frames = tuple(rec for rec in drawn_records if rec.layer == 'BOUNDARY')
    frame_ok = (frame is not None and frame.layer == 'BOUNDARY' and len(frames) == 1
                and frames[0].sha256 == frame.sha256 and frame.rect_nm == _rectangle(doc['frame_bbox_nm']))
    if not frame_ok:
        frame_issue = make_issue('BodyObjectBindingMismatch', '/frame_id',
                                 'body FRAME does not bind the unique actual local boundary')
        record_local('frame_binding', True, 'failed', (frame_name,), '/frame_id', frame_issue)
        emit_blocking(frame_issue)
    else:
        assert frame is not None
        record_local('frame_binding', True, 'passed', (frame_name, frame.sha256), '/frame_id')

    for name, rect in ext_rects.items():
        if frame is None or rect.x1 > frame.rect_nm.x0:
            scope_issue = make_issue('BodyContextScope', f'/shapes/{ext_index[name]}/bbox',
                                     'external context extends inside the local frame')
            record_local('external_shape_scope', True, 'failed', (name,), f'/shapes/{ext_index[name]}/bbox', scope_issue)
            emit_blocking(scope_issue)
        else:
            record_local('external_shape_scope', True, 'passed', (name,), f'/shapes/{ext_index[name]}/bbox')

    # Every opposite-type pair is audited in both local and external domains; overlaps always block sealing.
    pair_audits: list[FrozenMap] = []
    for domain in ('local', 'external'):
        candidates = (tuple((rec.sha256, rec.layer, rec.rect_nm) for rec in drawn_records)
                      if domain == 'local'
                      else tuple((name, cast(str, row['layer']), ext_rects[name]) for name, row in ext.items()))
        pair_field = '/shapes' if domain == 'external' else '/local_bindings'
        for n_id, n_layer, n_rect in candidates:
            if n_layer != 'BODY_N':
                continue
            for p_id, p_layer, p_rect in candidates:
                if p_layer != 'BODY_P':
                    continue
                overlap = positive_area(n_rect, p_rect)
                pair_audits.append(FrozenMap({
                    'domain': domain, 'n_id': n_id, 'p_id': p_id,
                    'positive_area_overlap': overlap,
                    'status': 'violation' if overlap else 'satisfied',
                }))
                if overlap:
                    ov_issue = make_issue('BodyOppositeTypeOverlap', pair_field,
                                          'opposite body types overlap with positive area')
                    record_local('opposite_body_overlap', True, 'failed', (n_id, p_id), pair_field, ov_issue)
                    emit_blocking(ov_issue)
                else:
                    record_local('opposite_body_overlap', True, 'passed', (n_id, p_id), pair_field)

    selected = next(cell for cell in source_circuit.cells if cell.id == source_circuit.selected_cell)
    associations = tuple(mapping(row) for row in sequence(doc['associations']))
    expected_names = {device.id.name for device in selected.devices}
    actual_names = tuple(cast(str, row['device']) for row in associations)
    cardinality_issue: EvidenceIssue | None = None
    if len(actual_names) != len(set(actual_names)) or set(actual_names) != expected_names:
        cardinality_issue = make_issue('BodyAssociationCardinality', '/associations',
                                       'body associations must cover all source devices exactly once')
        record_local('association_cardinality', True, 'failed', tuple(sorted(expected_names)),
                     '/associations', cardinality_issue)
    else:
        record_local('association_cardinality', True, 'passed', tuple(sorted(expected_names)), '/associations')

    def physical_refs(record: _DrawnBodyRecord | None) -> tuple[Value, Value]:
        if record is None:
            return None, None
        nodes = nodes_by_owner.get(record.sha256, ())
        if len(nodes) != 1:
            return None, None
        node_val = nodes[0]
        components = components_by_node.get(text(node_val['sha256']), ())
        return node_val, components[0] if len(components) == 1 else None

    layer_evidence: list[NetEvidence] = []
    for seed in net_evidence:
        policy = policy_for_operands(derived, drawn, seed)
        if policy['target_layer'] == 'M1' and policy['supported'] is True:
            layer_evidence.append(seed)

    # Step 1b: Independent local verification across ALL devices and associations before external checks run.
    global_binding_invalid = any(
        row.code in (
            'BodySourceBindingMismatch', 'BodyProfileBindingMismatch', 'BodyUnitMismatch',
            'BodyContextScope', 'BodyObjectBindingMismatch', 'BodyDuplicateIdentity',
        )
        for row in blocking_issues
    )
    covered_actives: set[str] = set()
    active_audits: list[FrozenMap] = []
    device_proofs: list[_DeviceLocalProof] = []
    tap_referrers: dict[str, list[tuple[str, int]]] = {}

    for device in selected.devices:
        dev_val = identity_value(device.id)
        channel_val = channel_by_device_key.get((device.id.cell.name, device.id.name))
        active_sha = (None if channel_val is None
                      else active_by_channel_sha.get(text(channel_val['sha256'])))
        active_record = None if active_sha is None else record_by_sha.get(active_sha)
        device_matches = tuple((i, row) for i, row in enumerate(associations) if row['device'] == device.id.name)
        index, association = device_matches[0] if len(device_matches) == 1 else (-1, None)
        assoc_ptr = f'/associations/{index}' if index >= 0 else '/associations'

        if channel_val is None or active_record is None:
            record_local('device_channel_active', True, 'blocked', (device.id.name,), assoc_ptr)
        else:
            covered_actives.add(active_record.sha256)
            record_local('device_channel_active', True, 'passed', (device.id.name, active_record.sha256), assoc_ptr)

        pair = mapping(_PROFILE['types']).get(device.model)
        if pair is None:
            raise _unsupported(physical.sources[0], '/body_context_profile/types',
                               'device model has no supported body type')
        body_layer, tap_layer = (cast(str, value) for value in sequence(pair))
        enclosing = (() if active_record is None else tuple(
            rec for rec in drawn_records
            if rec.layer == body_layer and min(enclosure(rec.rect_nm, active_record.rect_nm)) >= 0
        ))
        local_body = enclosing[0] if len(enclosing) == 1 else None
        margins = (None if local_body is None or active_record is None
                   else enclosure(local_body.rect_nm, active_record.rect_nm))
        active_ok = margins is not None and min(margins) >= active_threshold
        active_audits.append(FrozenMap({
            'device_id': dev_val,
            'active_id': None if active_record is None else active_record.sha256,
            'body_candidates': tuple(rec.sha256 for rec in enclosing),
            'margins_nm': margins,
            'threshold_nm': active_threshold,
            'status': 'satisfied' if active_ok else 'violation',
        }))
        active_issue: EvidenceIssue | None = None
        if len(enclosing) != 1:
            active_issue = make_issue('BodyUniqueMatchFailure', f'/associations/{index}/local_body',
                                      'device active has no unique enclosing typed local body')
            record_local('local_active_unique_body', True, 'failed', (device.id.name,),
                         f'/associations/{index}/local_body', active_issue)
        elif not active_ok:
            assert local_body is not None
            active_issue = make_issue('BodyActiveEnclosureFailure', f'/associations/{index}/local_body',
                                      'local body does not satisfy the selected active enclosure threshold')
            record_local('local_active_enclosure', True, 'failed', (device.id.name, local_body.sha256),
                         f'/associations/{index}/local_body', active_issue)
        else:
            assert local_body is not None
            record_local('local_active_enclosure', True, 'passed', (device.id.name, local_body.sha256),
                         f'/associations/{index}/local_body')

        local_body_node_ref, local_body_component_ref = physical_refs(local_body)
        body_target_issue: EvidenceIssue | None = None
        if local_body is None:
            record_local('local_body_physical_target', False, 'blocked', (device.id.name,),
                         f'/associations/{index}/local_body')
        elif local_body_node_ref is None or local_body_component_ref is None:
            body_target_issue = make_issue('BodyObjectBindingMismatch', f'/associations/{index}/local_body',
                                           'local body has no unique physical node or component')
            record_local('local_body_physical_target', True, 'failed', (device.id.name, local_body.sha256),
                         f'/associations/{index}/local_body', body_target_issue)
        else:
            record_local('local_body_physical_target', True, 'passed', (device.id.name, local_body.sha256),
                         f'/associations/{index}/local_body')

        if association is None:
            record_local('device_association', True, 'blocked', (device.id.name,), '/associations')
            device_proofs.append(_DeviceLocalProof(
                device.id.name, dev_val, body_layer, tap_layer, channel_val,
                None if active_record is None else active_record.sha256, index, None,
                local_body, None, None, margins, active_ok,
                local_body_node_ref, local_body_component_ref, None, None,
                False, False, False, False, (),
                active_issue, body_target_issue, None, None, (), None, None, None,
            ))
            continue

        record_local('device_association', True, 'passed', (device.id.name,), assoc_ptr)
        local_declared = context_local.get(cast(str, association['local_body']))
        rail = context_local.get(cast(str, association['local_rail']))
        eb, tap_id, er = (cast(str, association[key]) for key in ('external_body', 'tap', 'external_rail'))
        tap_referrers.setdefault(tap_id, []).append((device.id.name, index))

        local_objects_exist = local_declared is not None and rail is not None
        ext_objects_exist = eb in ext and tap_id in ext and er in ext
        fields_exist = local_objects_exist and ext_objects_exist
        local_typed = (local_objects_exist and local_declared is not None and rail is not None
                       and local_declared.layer == body_layer and rail.layer == 'M1')
        ext_typed = (ext_objects_exist and ext[eb]['layer'] == body_layer
                     and ext[tap_id]['layer'] == tap_layer and ext[er]['layer'] == 'M1')
        typed = local_typed and ext_typed

        local_type_issue: EvidenceIssue | None = None
        ext_type_issue: EvidenceIssue | None = None
        wrong_ext_objects: tuple[str, ...] = ()
        if not fields_exist or not local_typed:
            local_type_issue = make_issue('BodyTypeMismatch', f'/associations/{index}',
                                          'body path objects have missing or incompatible model types')
            record_local('association_local_and_bound_types', True, 'failed', (device.id.name,),
                         f'/associations/{index}', local_type_issue)
        else:
            assert local_declared is not None and rail is not None
            record_local('association_local_and_bound_types', True, 'passed',
                         (device.id.name, local_declared.sha256, rail.sha256), f'/associations/{index}')
            if not ext_typed:
                ext_type_issue = make_issue('BodyTypeMismatch', f'/associations/{index}',
                                            'body path objects have missing or incompatible model types')
                wrong_ext_objects = _unique_strs(tuple(
                    obj_id for obj_id, actual_layer, req_layer in (
                        (eb, ext[eb]['layer'], body_layer),
                        (tap_id, ext[tap_id]['layer'], tap_layer),
                        (er, ext[er]['layer'], 'M1'),
                    ) if actual_layer != req_layer
                ))

        declared_body_issue: EvidenceIssue | None = None
        if local_body is None or local_declared is None or local_body.sha256 != local_declared.sha256:
            declared_body_issue = make_issue('BodyObjectBindingMismatch', f'/associations/{index}/local_body',
                                             'declared body is not the active uniquely enclosing body')
            record_local('declared_local_body_match', True, 'failed',
                         (device.id.name, cast(str, association['local_body'])),
                         f'/associations/{index}/local_body', declared_body_issue)
        else:
            record_local('declared_local_body_match', True, 'passed',
                         (device.id.name, local_declared.sha256), f'/associations/{index}/local_body')

        rail_node_ref, rail_component_ref = physical_refs(rail)
        rail_target_issue: EvidenceIssue | None = None
        local_rail_query_issue: EvidenceIssue | None = None
        exact_seeds: tuple[NetEvidence, ...] = ()
        if rail is None or rail.layer != 'M1':
            # Do not treat a skipped M1 check (for example when rail points to LI) as passed.
            record_local('local_rail_physical_target', False, 'blocked',
                         (device.id.name, cast(str, association['local_rail'])), f'/associations/{index}/local_rail')
            record_local('local_rail_query_match', False, 'blocked',
                         (device.id.name, cast(str, association['local_rail'])), f'/associations/{index}/local_rail')
        else:
            if rail_node_ref is None or rail_component_ref is None:
                rail_target_issue = make_issue('BodyObjectBindingMismatch', f'/associations/{index}/local_rail',
                                               'declared local M1 rail has no unique physical node or component')
                record_local('local_rail_physical_target', True, 'failed',
                             (device.id.name, rail.sha256), f'/associations/{index}/local_rail', rail_target_issue)
            else:
                record_local('local_rail_physical_target', True, 'passed',
                             (device.id.name, rail.sha256), f'/associations/{index}/local_rail')
            # Exact rail query check runs independently of external tap/continuation/type status.
            exact_seeds = tuple(seed for seed in layer_evidence if seed.rectangle == rail.rect_nm)
            overlapping = tuple(seed for seed in layer_evidence if positive_area(seed.rectangle, rail.rect_nm))
            if overlapping and not exact_seeds:
                local_rail_query_issue = make_issue('BodyTargetRailMismatch', f'/associations/{index}/local_rail',
                                                    'provided rail query geometry has no exact match to the local rail')
                record_local('local_rail_query_match', True, 'failed',
                             (device.id.name, cast(str, association['local_rail']), rail.sha256),
                             f'/associations/{index}/local_rail', local_rail_query_issue)
            else:
                record_local('local_rail_query_match', True, 'passed',
                             (device.id.name, cast(str, association['local_rail']), rail.sha256),
                             f'/associations/{index}/local_rail')

        device_proofs.append(_DeviceLocalProof(
            device.id.name, dev_val, body_layer, tap_layer, channel_val,
            None if active_record is None else active_record.sha256, index, association,
            local_body, local_declared, rail, margins, active_ok,
            local_body_node_ref, local_body_component_ref, rail_node_ref, rail_component_ref,
            fields_exist, local_typed, ext_typed, typed, exact_seeds,
            active_issue, body_target_issue, local_type_issue, ext_type_issue, wrong_ext_objects,
            declared_body_issue, rail_target_issue, local_rail_query_issue,
        ))

    unassociated_issues: list[EvidenceIssue] = []
    for rec in drawn_records:
        if rec.layer == 'OD' and rec.sha256 not in covered_actives:
            active_audits.append(FrozenMap({
                'device_id': None, 'active_id': rec.sha256, 'body_candidates': (),
                'margins_nm': None, 'threshold_nm': active_threshold, 'status': 'indeterminate',
            }))
            unassoc = make_issue('BodyUnassociatedActive', '/associations',
                                 'a local active has no unique source device for body audit')
            unassociated_issues.append(unassoc)
            record_local('local_active_device_coverage', True, 'failed', (rec.sha256,), '/associations', unassoc)
    if not unassociated_issues:
        record_local('local_active_device_coverage', True, 'passed', tuple(sorted(covered_actives)), '/associations')

    # Step 2: Evaluate all external taps and per-device external relations while preserving W014 issue order.
    taps: dict[str, FrozenMap] = {}
    for name, row in ext.items():
        if row['layer'] not in ('BTAP_N', 'BTAP_P'):
            continue
        tap_body_layer = 'BODY_N' if row['layer'] == 'BTAP_N' else 'BODY_P'
        body_matches = tuple(key for key, candidate in ext.items()
                             if candidate['layer'] == tap_body_layer and positive_area(ext_rects[key], ext_rects[name]))
        rail_matches = tuple(key for key, candidate in ext.items()
                             if candidate['layer'] == 'M1' and positive_area(ext_rects[key], ext_rects[name]))
        bm = None if len(body_matches) != 1 else enclosure(ext_rects[body_matches[0]], ext_rects[name])
        rm = None if len(rail_matches) != 1 else enclosure(ext_rects[rail_matches[0]], ext_rects[name])
        unique = len(body_matches) == len(rail_matches) == 1
        satisfied = unique and bm is not None and rm is not None and min(*bm, *rm) >= tap_threshold
        taps[name] = FrozenMap({
            'tap_id': name, 'layer': row['layer'],
            'body_candidates': body_matches, 'rail_candidates': rail_matches,
            'body_margins_nm': bm, 'rail_margins_nm': rm,
            'threshold_nm': tap_threshold,
            'status': 'satisfied' if satisfied else 'violation',
            'source': source_value(replace(origin, field=f'/shapes/{ext_index[name]}')),
        })
        refs = tap_referrers.get(name, [])
        ref_devs = tuple(dict.fromkeys(dev for dev, _ in refs))
        ref_assocs = tuple(dict.fromkeys(idx for _, idx in refs))
        tap_objects = (name, *body_matches, *rail_matches)
        if not unique:
            tap_issue = make_issue('BodyUniqueMatchFailure', f'/shapes/{ext_index[name]}',
                                   'external tap does not positively contact exactly one typed body and one rail')
            emit_external('external_tap_unique_match', tap_issue, object_ids=tap_objects,
                          device_ids=ref_devs, association_indices=ref_assocs, tap_id=name, path_objects=None)
        elif not satisfied:
            tap_enc_issue = make_issue('BodyTapEnclosureFailure', f'/shapes/{ext_index[name]}',
                                       'external tap enclosure violates the selected T05 threshold')
            emit_external('external_tap_enclosure', tap_enc_issue, object_ids=tap_objects,
                          device_ids=ref_devs, association_indices=ref_assocs, tap_id=name, path_objects=None)

    if cardinality_issue is not None:
        emit_blocking(cardinality_issue)

    opposite_overlap = any(row['status'] == 'violation' for row in pair_audits)
    paths: list[FrozenMap] = []
    for proof in device_proofs:
        row_out: dict[str, Value] = {key: None for key in (
            'channel_ref', 'active_id', 'association_source', 'context_claim', 'local_body_id',
            'local_body_record_id', 'local_body_node_ref', 'local_body_component_ref', 'external_body_id',
            'tap_id', 'external_rail_id', 'local_rail_id', 'rail_record_id', 'rail_node_ref', 'rail_component_ref',
            'body_edge_length_nm', 'rail_edge_length_nm', 'active_enclosure_nm',
            'tap_body_enclosure_nm', 'tap_rail_enclosure_nm',
        )}
        row_out.update({
            'device_id': proof.device_id_value, 'body_candidates': (), 'rail_candidates': (),
            'evidence_refs': (), 'observed_net_ids': (), 'chain_status': 'indeterminate',
            'rule_status': 'indeterminate', 'claim_status': 'indeterminate',
        })
        if proof.channel_value is not None:
            row_out['channel_ref'] = proof.channel_value
        if proof.active_sha is not None:
            row_out['active_id'] = proof.active_sha
        if proof.active_issue is not None:
            emit_blocking(proof.active_issue)
        if proof.body_target_issue is not None:
            emit_blocking(proof.body_target_issue)
        if proof.active_margins is not None:
            row_out['active_enclosure_nm'] = min(proof.active_margins)
        if not proof.active_ok or opposite_overlap:
            row_out['rule_status'] = 'violation'
        row_out['local_body_node_ref'] = proof.local_body_node_ref
        row_out['local_body_component_ref'] = proof.local_body_component_ref
        if proof.local_body is not None:
            row_out['local_body_record_id'] = proof.local_body.sha256

        association = proof.association
        if association is None:
            paths.append(FrozenMap(row_out))
            continue

        index = proof.assoc_index
        local_body_id = cast(str, association['local_body'])
        eb = cast(str, association['external_body'])
        tap_id = cast(str, association['tap'])
        er = cast(str, association['external_rail'])
        local_rail_id = cast(str, association['local_rail'])
        local_body_obj = local_body_id if proof.local_declared is None else proof.local_declared.sha256
        local_rail_obj = local_rail_id if proof.rail is None else proof.rail.sha256
        path_objs = (local_body_obj, eb, tap_id, er, local_rail_obj)

        row_out.update({
            'association_source': source_value(replace(origin, field=f'/associations/{index}')),
            'context_claim': association['expected_semantic_rail'],
            'local_body_id': local_body_id,
            'external_body_id': eb,
            'tap_id': tap_id,
            'external_rail_id': er,
            'local_rail_id': local_rail_id,
        })

        if proof.local_type_issue is not None:
            emit_blocking(proof.local_type_issue)
        elif proof.ext_type_issue is not None:
            emit_external('external_object_type', proof.ext_type_issue,
                          object_ids=proof.wrong_ext_objects,
                          device_ids=(proof.device_name,), association_indices=(index,),
                          tap_id=tap_id, path_objects=path_objs)

        if proof.declared_body_issue is not None:
            emit_blocking(proof.declared_body_issue)
        if proof.rail_target_issue is not None:
            emit_blocking(proof.rail_target_issue)

        row_out['rail_node_ref'] = proof.rail_node_ref
        row_out['rail_component_ref'] = proof.rail_component_ref
        if proof.rail is not None:
            row_out['rail_record_id'] = proof.rail.sha256

        if not proof.typed or proof.local_body is None or proof.rail is None:
            if proof.local_rail_query_issue is not None:
                emit_blocking(proof.local_rail_query_issue)
            paths.append(FrozenMap(row_out))
            continue

        local_body = proof.local_body
        rail = proof.rail
        body_candidates = tuple(
            name for name, value in ext.items()
            if value['layer'] == proof.body_layer and frame is not None
            and frame_edge_length(local_body.rect_nm, ext_rects[name], frame.rect_nm) > 0
        )
        rail_candidates = tuple(
            rec.sha256 for rec in drawn_records
            if rec.layer == 'M1' and frame is not None
            and frame_edge_length(rec.rect_nm, ext_rects[er], frame.rect_nm) > 0
        )
        row_out['body_candidates'], row_out['rail_candidates'] = body_candidates, rail_candidates
        row_out['body_edge_length_nm'] = edge_length(local_body.rect_nm, ext_rects[eb])
        row_out['rail_edge_length_nm'] = edge_length(rail.rect_nm, ext_rects[er])
        continuation = body_candidates == (eb,) and rail_candidates == (rail.sha256,)
        if not body_candidates or not rail_candidates:
            cont_issue = make_issue('BodyContinuationMismatch', f'/associations/{index}',
                                    'body or rail has no positive-length boundary continuation')
            emit_external('external_boundary_continuation', cont_issue,
                          object_ids=(local_body_obj, eb, er, local_rail_obj),
                          device_ids=(proof.device_name,), association_indices=(index,),
                          tap_id=tap_id, path_objects=path_objs)
        elif not continuation:
            amb_cont_issue = make_issue('BodyUniqueMatchFailure', f'/associations/{index}',
                                        'body or rail continuation is ambiguous or selects another object')
            emit_external('external_continuation_unique_match', amb_cont_issue,
                          object_ids=(local_body_obj, eb, *body_candidates, er, local_rail_obj, *rail_candidates),
                          device_ids=(proof.device_name,), association_indices=(index,),
                          tap_id=tap_id, path_objects=path_objs)

        tap_audit = taps.get(tap_id)
        tap_unique = (tap_audit is not None
                      and tap_audit['body_candidates'] == (eb,)
                      and tap_audit['rail_candidates'] == (er,))
        if not tap_unique:
            tap_body_cands = () if tap_audit is None else cast(tuple[str, ...], tap_audit['body_candidates'])
            tap_rail_cands = () if tap_audit is None else cast(tuple[str, ...], tap_audit['rail_candidates'])
            assoc_tap_issue = make_issue('BodyUniqueMatchFailure', f'/associations/{index}/tap',
                                         'selected tap does not uniquely contact the declared body and rail')
            emit_external('external_association_tap_match', assoc_tap_issue,
                          object_ids=(tap_id, eb, *tap_body_cands, er, *tap_rail_cands),
                          device_ids=(proof.device_name,), association_indices=(index,),
                          tap_id=tap_id, path_objects=path_objs)
        if tap_audit is not None:
            path_bm, path_rm = tap_audit['body_margins_nm'], tap_audit['rail_margins_nm']
            row_out['tap_body_enclosure_nm'] = None if path_bm is None else min(cast(tuple[Fraction, ...], path_bm))
            row_out['tap_rail_enclosure_nm'] = None if path_rm is None else min(cast(tuple[Fraction, ...], path_rm))

        geometric = (not global_binding_invalid and frame_ok and continuation and tap_unique
                     and proof.local_declared is not None and proof.local_declared.sha256 == local_body.sha256)
        if proof.local_rail_query_issue is not None:
            emit_blocking(proof.local_rail_query_issue)
            geometric = False

        rail_summaries = tuple(summary for summary in component_summaries
                               if summary.component_ref_value == row_out['rail_component_ref'])
        anchored_nets = {seed.net_id for seed in proof.exact_seeds}
        anchored_ref_vals: dict[str, FrozenMap] = {seed.ref.sha256: seed.ref.to_value() for seed in proof.exact_seeds}
        if proof.exact_seeds:
            anchored_nets.update(net for summary in rail_summaries for net in summary.observed_net_ids)
            for summary in rail_summaries:
                for ref_val in summary.evidence_ref_values:
                    anchored_ref_vals[text(ref_val['sha256'])] = ref_val
        observed = tuple(sorted(anchored_nets, key=lambda net: net.id)) if geometric and proof.exact_seeds else ()
        row_out['observed_net_ids'] = tuple(identity_value(net) for net in observed)
        row_out['evidence_refs'] = tuple(anchored_ref_vals[k] for k in sorted(anchored_ref_vals))
        row_out['chain_status'] = 'established' if geometric else 'indeterminate'
        row_out['rule_status'] = (
            'satisfied' if (not opposite_overlap and proof.active_ok
                            and tap_audit is not None and tap_audit['status'] == 'satisfied'
                            and geometric and len(observed) == 1)
            else 'violation' if (not proof.active_ok
                                 or (tap_audit is not None and tap_audit['status'] == 'violation'))
            else 'indeterminate'
        )
        claim_status = ('indeterminate' if not observed
                        else 'conflict' if len(observed) > 1
                        else 'equal' if observed[0].name == association['expected_semantic_rail']
                        else 'mismatch')
        row_out['claim_status'] = claim_status
        if claim_status == 'mismatch':
            claim_issue = make_issue('BodyTargetRailMismatch', f'/associations/{index}/expected_semantic_rail',
                                     'context rail claim differs from the independently observed rail net')
            emit_external('external_rail_claim', claim_issue,
                          object_ids=path_objs,
                          device_ids=(proof.device_name,), association_indices=(index,),
                          tap_id=tap_id, path_objects=path_objs)
        if opposite_overlap or claim_status == 'mismatch':
            row_out['rule_status'] = 'violation'
        if global_binding_invalid:
            row_out['chain_status'], row_out['observed_net_ids'] = 'indeterminate', ()
            row_out['claim_status'] = 'indeterminate'
            if row_out['rule_status'] == 'satisfied':
                row_out['rule_status'] = 'indeterminate'
        paths.append(FrozenMap(row_out))

    for unassoc in unassociated_issues:
        emit_blocking(unassoc)

    all_local_ok = bool(local_checks) and all(c.status == 'passed' for c in local_checks) and not blocking_issues
    external_records: tuple[FrozenMap, ...] = ()
    if all_local_ok and pending_external:
        # Link direct causes within the same capture in original evaluation order.
        built_entries: list[FrozenMap] = []
        for idx, raw_entry in enumerate(pending_external):
            check_kind = cast(str, raw_entry['check'])
            entry_tap = cast(str | None, raw_entry['tap_id'])
            causes: list[int] = []
            if check_kind == 'external_tap_unique_match' and entry_tap is not None:
                tap_rect = ext_rects[entry_tap]
                for other_idx, other in enumerate(pending_external):
                    if other['check'] != 'external_object_type' or other['tap_id'] != entry_tap:
                        continue
                    wrong_objs = cast(tuple[str, ...], other['object_ids'])
                    if entry_tap in wrong_objs or any(
                            obj in ext_rects and positive_area(ext_rects[obj], tap_rect) for obj in wrong_objs):
                        causes.append(other_idx)
            elif check_kind == 'external_association_tap_match' and entry_tap is not None:
                for other_idx, other in enumerate(pending_external):
                    if other['check'] == 'external_tap_unique_match' and other['tap_id'] == entry_tap:
                        causes.append(other_idx)
            built_entries.append(FrozenMap({
                'ordinal': idx,
                'check': check_kind,
                'category': raw_entry['category'],
                'code': raw_entry['code'],
                'message': raw_entry['message'],
                'source': raw_entry['source'],
                'object_ids': raw_entry['object_ids'],
                'device_ids': raw_entry['device_ids'],
                'association_indices': raw_entry['association_indices'],
                'tap_id': entry_tap,
                'path_objects': raw_entry['path_objects'],
                'cause_ordinals': tuple(dict.fromkeys(causes)),
            }))
        external_records = validate_external_body_issues_structure(
            FrozenMap({'external_body_issues': FrozenMap({'schema_version': 1, 'items': tuple(built_entries)})})
        )

    result = FrozenMap({
        'schema': 'layauto-body-relations/1',
        'binding': {
            'body_evidence': evidence_value(body),
            'local_ref': local_ref_value,
            'channel_binding_ref': channel_binding_ref_value,
            'annotation_binding_ref': annotation_binding_ref_value,
            'physical': evidence_value(physical),
            'rules': evidence_value(rules),
            'unit_ref': unit_ref_value,
            'active_threshold_nm': active_threshold,
            'tap_threshold_nm': tap_threshold,
            'rule_status_scope': ('T04.body', 'T05.contact_enclosure'),
            'terminal_comparison_rule': 'T08.terminal_graph',
        },
        'local_bindings': tuple(local_bindings),
        'active_audits': tuple(active_audits),
        'body_pair_audits': tuple(pair_audits),
        'tap_audits': tuple(taps.values()),
        'paths': tuple(paths),
        'production_matched_body_evidence': False,
        'lvs_status': doc['lvs_status'],
        'local_graph_union': False,
    })
    validate_annotation_graph(result)
    return BodyEvaluationAudit(result, tuple(issues), tuple(local_checks), tuple(blocking_issues), external_records)


def _local_graph_operands(local: LocalConnectivityDraft) -> tuple[
        tuple[_DrawnBodyRecord, ...], dict[str, tuple[FrozenMap, ...]], dict[str, tuple[FrozenMap, ...]]]:
    layout = local.effective.base.layout
    drawn_records = tuple(
        _DrawnBodyRecord(
            record.id.sha256,
            record.layer,
            RationalRect(*(layout.units.canonical_to_nm(v) for v in record.rect.bounds)),
        )
        for record in layout.records
    )
    nodes_by_owner: dict[str, list[FrozenMap]] = {}
    for node in local.nodes:
        nodes_by_owner.setdefault(node.region.owner_id.sha256, []).append(node.ref.to_value())
    components_by_node: dict[str, list[FrozenMap]] = {}
    for component in local.components:
        comp_val = component.ref.to_value()
        for member in component.members:
            components_by_node.setdefault(member.sha256, []).append(comp_val)
    return (
        drawn_records,
        {k: tuple(v) for k, v in nodes_by_owner.items()},
        {k: tuple(v) for k, v in components_by_node.items()},
    )


def audit_body_operands(channels: ChannelIdentityDraft, annotation: AnnotationDraft | AnalysisAnnotationDraft,
                        body: EvidenceRecord, allowed: set[tuple[Value, Value]]) -> BodyEvaluationAudit:
    local = channels.local
    layout = local.effective.base.layout
    if annotation.binding.local_ref != local.ref:
        raise ValueError('body source roles or local graph disagree with the common input')
    drawn_records, nodes_by_owner, components_by_node = _local_graph_operands(local)
    channel_by_device_key = {
        (row.device_id.cell.name, row.device_id.name): row.channel_ref.to_value() for row in channels.associations
    }
    active_by_channel_sha = {
        row.channel_ref.sha256: row.active_id.sha256 for row in channels.measurements
    }
    component_summaries = tuple(
        _ComponentNetOperand(
            summary.component_ref.to_value(),
            summary.observed_net_ids,
            tuple(ref.to_value() for ref in summary.evidence_refs),
        )
        for summary in annotation.components
    )
    return _evaluate_body_core(
        layout_top=layout.top,
        gds_source=layout.gds.sources[0],
        nominal_tick_m=layout.units.nominal_tick_m,
        unit_ref_value=layout.units.ref.to_value(),
        drawn_records=drawn_records,
        nodes_by_owner=nodes_by_owner,
        components_by_node=components_by_node,
        source_circuit=channels.source,
        channel_by_device_key=channel_by_device_key,
        active_by_channel_sha=active_by_channel_sha,
        net_evidence=annotation.evidence,
        component_summaries=component_summaries,
        derived=annotation.binding.derived,
        drawn=annotation.binding.drawn,
        physical=local.binding.physical,
        rules=local.binding.rules,
        body=body,
        allowed=allowed,
        local_ref_value=local.ref.to_value(),
        channel_binding_ref_value=channels.binding_ref.to_value(),
        annotation_binding_ref_value=annotation.binding.ref.to_value(),
    )


def audit_body_relations(channels: ChannelIdentityDraft, annotation: AnnotationDraft,
                         body: EvidenceRecord) -> BodyEvaluationAudit:
    validate_terminal_graph((channels, annotation, body), CHANNEL_TYPES + ANNOTATION_TYPES)
    if type(channels) is not ChannelIdentityDraft or type(annotation) is not AnnotationDraft:
        raise ValueError('body proof requires neutral channel and annotation drafts')
    if type(body) is not EvidenceRecord or body.kind != 'body' or len(body.sources) != 2:
        raise ValueError('body proof requires ordered context and GDS sources')
    allowed = {(mapping(row)['uri'], mapping(row)['sha256'])
               for row in sequence(annotation.binding.capture_binding['sources'])}
    return audit_body_operands(channels, annotation, body, allowed)


def evaluate_body(channels: ChannelIdentityDraft, annotation: AnnotationDraft,
                  body: EvidenceRecord) -> tuple[FrozenMap, tuple[EvidenceIssue, ...]]:
    """Recompute all applicable body facts without modifying local topology."""
    audit = audit_body_relations(channels, annotation, body)
    return audit.body, audit.issues


def evaluate_body_operands(channels: ChannelIdentityDraft, annotation: AnnotationDraft | AnalysisAnnotationDraft,
                           body: EvidenceRecord, allowed: set[tuple[Value, Value]]
                           ) -> tuple[FrozenMap, tuple[EvidenceIssue, ...]]:
    audit = audit_body_operands(channels, annotation, body, allowed)
    return audit.body, audit.issues


def _channel_maps_from_observations(channel_observations: FrozenMap) -> tuple[
        dict[tuple[str, str], FrozenMap], dict[str, str]]:
    channel_by_device_key: dict[tuple[str, str], FrozenMap] = {}
    for item in sequence(channel_observations['associations']):
        fields_map = mapping(mapping(item)['fields'])
        channel_by_device_key[_device_key(mapping(fields_map['device_id']))] = mapping(fields_map['channel_ref'])
    active_by_channel_sha: dict[str, str] = {}
    for item in sequence(channel_observations['measurements']):
        fields_map = mapping(mapping(item)['fields'])
        channel_sha = text(mapping(fields_map['channel_ref'])['sha256'])
        active_by_channel_sha[channel_sha] = text(mapping(fields_map['active_id'])['geometry_record_id'])
    return channel_by_device_key, active_by_channel_sha


def audit_body_from_stage2_draft(local: LocalConnectivityDraft, source: SemanticCircuitDraft,
                                 channel_observations: FrozenMap, annotation: AnnotationDraft,
                                 body_evidence: EvidenceRecord, capture_binding: FrozenMap) -> BodyEvaluationAudit:
    """Re-verify local and external body facts directly from an assembled Stage 2 draft."""
    if annotation.binding.local_ref != local.ref:
        raise ValueError('Stage 2 annotation local_ref differs from local connectivity draft')
    layout = local.effective.base.layout
    allowed = {(mapping(row)['uri'], mapping(row)['sha256'])
               for row in sequence(capture_binding['sources'])}
    drawn_records, nodes_by_owner, components_by_node = _local_graph_operands(local)
    channel_by_device_key, active_by_channel_sha = _channel_maps_from_observations(channel_observations)
    component_summaries = tuple(
        _ComponentNetOperand(
            summary.component_ref.to_value(),
            summary.observed_net_ids,
            tuple(ref.to_value() for ref in summary.evidence_refs),
        )
        for summary in annotation.components
    )
    return _evaluate_body_core(
        layout_top=layout.top,
        gds_source=layout.gds.sources[0],
        nominal_tick_m=layout.units.nominal_tick_m,
        unit_ref_value=layout.units.ref.to_value(),
        drawn_records=drawn_records,
        nodes_by_owner=nodes_by_owner,
        components_by_node=components_by_node,
        source_circuit=source,
        channel_by_device_key=channel_by_device_key,
        active_by_channel_sha=active_by_channel_sha,
        net_evidence=annotation.evidence,
        component_summaries=component_summaries,
        derived=annotation.binding.derived,
        drawn=annotation.binding.drawn,
        physical=local.binding.physical,
        rules=local.binding.rules,
        body=body_evidence,
        allowed=allowed,
        local_ref_value=local.ref.to_value(),
        channel_binding_ref_value=mapping(channel_observations['binding_ref']),
        annotation_binding_ref_value=annotation.binding.ref.to_value(),
    )


def _check_body_doc_flags(doc: FrozenMap, body_map: FrozenMap, external_ids: set[str],
                          local_record_ids: set[str], local_node_ids: set[str]) -> None:
    if (doc.get('read_only') is not True or doc.get('exported') is not False
            or doc.get('production_matched_body_evidence') is not False
            or body_map.get('production_matched_body_evidence') is not False
            or body_map.get('local_graph_union') is not False
            or doc.get('lvs_status') not in ('not_run', 'unknown')
            or body_map.get('lvs_status') != doc.get('lvs_status')):
        raise SnapshotDiagnosticError('body read-only, export, assurance or LVS flags violate contract')
    if external_ids & (local_record_ids | local_node_ids):
        raise SnapshotDiagnosticError('external body shapes must never enter local geometry or connectivity')


def verify_candidate_body_diagnostics(candidate: ProposedInitialState) -> tuple[FrozenMap, ...]:
    """Verify full W014 diagnostics, local terminal separation and external issue completeness before freeze."""
    if sequence(candidate.channel_observations['issues']) or candidate.annotation.issues:
        raise SnapshotDiagnosticError('candidate retains blocking channel or net annotation issues')
    audit = audit_body_from_stage2_draft(
        candidate.connectivity, candidate.current, candidate.channel_observations,
        candidate.annotation, candidate.body_evidence, candidate.capture_binding,
    )
    if not audit.local_verified or audit.blocking_issues:
        raise SnapshotDiagnosticError('candidate failed independent local body verification')
    if candidate.body != audit.body:
        raise SnapshotDiagnosticError('candidate body map differs from independently audited body facts')
    doc = candidate.body_evidence.payload
    external_ids = {text(mapping(s)['id']) for s in sequence(doc['shapes'])}
    local_record_ids = {r.id.sha256 for r in candidate.layout.records}
    local_node_ids = {n.ref.sha256 for n in candidate.connectivity.nodes}
    _check_body_doc_flags(doc, candidate.body, external_ids, local_record_ids, local_node_ids)

    selected = next(cell for cell in candidate.current.cells if cell.id == candidate.current.selected_cell)
    path_by_dev = {_device_key(mapping(mapping(p)['device_id'])): mapping(p) for p in sequence(audit.body['paths'])}
    if len(candidate.terminals) != len(selected.devices) * len(ROLES):
        raise SnapshotDiagnosticError('candidate terminal relation count disagrees with source devices')
    seen_targets: set[tuple[str, str]] = set()
    for rel in candidate.terminals:
        key = (rel.target.device_id.name, rel.target.role)
        seen_targets.add(key)
        if rel.target.role != 'B':
            if (rel.support_status != 'established' or not rel.node_refs or not rel.component_refs
                    or rel.context_path is not None or rel.local_observed_net_ids != rel.observed_net_ids):
                raise SnapshotDiagnosticError('local D/G/S terminal lacks independent local localization')
        else:
            expected_path = path_by_dev.get((rel.target.device_id.cell.name, rel.target.device_id.name))
            if (expected_path is None or rel.context_path != expected_path
                    or rel.local_observed_net_ids != ()):
                raise SnapshotDiagnosticError('B terminal differs from its independent external body path')
    if seen_targets != {(d.id.name, role) for d in selected.devices for role in ROLES}:
        raise SnapshotDiagnosticError('candidate terminal relations do not cover every ordered D/G/S/B target')

    if candidate.external_body_issues != audit.external_issues:
        raise SnapshotDiagnosticError('candidate external_body_issues differs from complete capture evaluation')
    if candidate.external_body_issues:
        validate_external_body_issues_structure(
            FrozenMap({'external_body_issues': FrozenMap({
                'schema_version': 1, 'items': candidate.external_body_issues,
            })})
        )
    return audit.external_issues


def _reconstruct_net_id(value: FrozenMap) -> NetId:
    cell_map = mapping(value['cell'])
    return NetId(CellId(text(cell_map['name'])), text(value['name']))


def _reconstruct_query_key(value: FrozenMap) -> QueryKey:
    kind_val = text(value['kind'])
    if kind_val not in ('device', 'net'):
        raise SnapshotDiagnosticError('invalid query key kind in snapshot annotation')
    db_val = value['database_id']
    idx_val = value['index']
    return QueryKey(
        text(value['header_id']),
        text(value['query_run_id']),
        None if db_val is None else text(db_val),
        cast(Literal['device', 'net'], kind_val),
        text(value['identity']),
        None if idx_val is None else text(idx_val),
    )


def verify_snapshot_body_diagnostics(
    state: FrozenMap,
    *,
    body_evidence: EvidenceRecord,
    source_circuit: SemanticCircuitDraft,
    drawn: EvidenceRecord,
    derived: EvidenceRecord,
    physical: EvidenceRecord,
    rules: EvidenceRecord,
    allowed_sources: set[tuple[Value, Value]],
) -> tuple[FrozenMap, ...]:
    """Recompute expected external issues from bound raw documents and local state at readback."""
    checks_map = mapping(state['checks'])
    actual_items = validate_external_body_issues_structure(checks_map, require_base_keys=True)
    try:
        expected_body_sources = tuple(source_value(s) for s in body_evidence.sources)
        if sequence(state['body_sources']) != expected_body_sources:
            raise SnapshotDiagnosticError('snapshot body_sources differs from authenticated body evidence roles')
        geometry = mapping(state['geometry'])
        units_map = mapping(geometry['units'])
        units = UnitBinding(
            mapping(units_map['contract']),
            mapping(units_map['encoded']),
            ref_from_location(mapping(units_map['source'])),
            text(units_map['schema']),
        )
        records_map = mapping(geometry['records'])
        ordered_rows = sorted(
            ((text(rec_id), mapping(row)) for rec_id, row in records_map.items()),
            key=lambda pair: (
                integer(mapping(pair[1]['source'])['record_index']),
                integer(mapping(pair[1]['source'])['byte_offset']),
            ),
        )
        drawn_records_list: list[_DrawnBodyRecord] = []
        for rec_id, row in ordered_rows:
            sha(rec_id)
            if text(row['id']) != rec_id:
                raise SnapshotDiagnosticError('snapshot drawn record key differs from record id')
            bounds = sequence(row['rect'])
            if len(bounds) != 4:
                raise SnapshotDiagnosticError('snapshot drawn record requires four bounds')
            drawn_records_list.append(_DrawnBodyRecord(
                rec_id,
                text(row['layer']),
                RationalRect(*(units.canonical_to_nm(integer(v)) for v in bounds)),
            ))

        regions_map = mapping(geometry['regions'])
        connectivity = mapping(state['connectivity'])
        nodes_map = mapping(connectivity['nodes'])
        nodes_by_owner_list: dict[str, list[FrozenMap]] = {}
        for node_sha, node_item in nodes_map.items():
            node_row = mapping(node_item)
            region_row = mapping(regions_map[text(node_row['region_id'])])
            owner_sha = text(region_row['owner_id'])
            nodes_by_owner_list.setdefault(owner_sha, []).append(LocalRef('node', text(node_sha)).to_value())

        components_by_node_list: dict[str, list[FrozenMap]] = {}
        for comp_sha, members in mapping(connectivity['components']).items():
            comp_val = LocalRef('component', text(comp_sha)).to_value()
            for member_sha in sequence(members):
                components_by_node_list.setdefault(text(member_sha), []).append(comp_val)

        channels_map = mapping(state['channels'])
        annotation_map = mapping(state['annotation'])
        if sequence(channels_map['issues']) or sequence(annotation_map['issues']):
            raise SnapshotDiagnosticError('sealed snapshot retains blocking channel or annotation issues')

        channel_by_device_key, active_by_channel_sha = _channel_maps_from_observations(channels_map)
        evidence_items: list[NetEvidence] = []
        for ev_sha, ev_item in mapping(annotation_map['evidence']).items():
            ev_row = mapping(ev_item)
            rebuilt_ev = NetEvidence(
                _reconstruct_net_id(mapping(ev_row['net_id'])),
                _reconstruct_query_key(mapping(ev_row['query_key'])),
                mapping(ev_row['record']),
                mapping(ev_row['identity_provenance']),
                text(ev_row['schema_version']),
            )
            if rebuilt_ev.ref.sha256 != text(ev_sha):
                raise SnapshotDiagnosticError('snapshot net evidence digest disagrees with reconstructed record')
            evidence_items.append(rebuilt_ev)

        comp_summaries: list[_ComponentNetOperand] = []
        for comp_item in sequence(annotation_map['components']):
            comp_row = mapping(comp_item)
            comp_ref_map = mapping(comp_row['component_ref'])
            comp_ref_val = LocalRef('component', text(comp_ref_map['sha256'])).to_value()
            obs_nets = tuple(_reconstruct_net_id(mapping(n)) for n in sequence(comp_row['observed_net_ids']))
            ev_refs = tuple(
                AnnotationRef('evidence', text(mapping(r)['sha256'])).to_value()
                for r in sequence(comp_row['evidence_refs'])
            )
            comp_summaries.append(_ComponentNetOperand(comp_ref_val, obs_nets, ev_refs))

        body_map = mapping(state['body'])
        body_binding = mapping(body_map['binding'])
        ann_binding_id = text(annotation_map['binding_id'])
        ann_ref_val = AnnotationRef('binding', ann_binding_id).to_value()
        if mapping(body_binding['annotation_binding_ref']) != ann_ref_val:
            raise SnapshotDiagnosticError('snapshot body annotation_binding_ref disagrees with annotation binding_id')

        audit = _evaluate_body_core(
            layout_top=text(geometry['top']),
            gds_source=body_evidence.sources[1],
            nominal_tick_m=units.nominal_tick_m,
            unit_ref_value=units.ref.to_value(),
            drawn_records=tuple(drawn_records_list),
            nodes_by_owner={k: tuple(v) for k, v in nodes_by_owner_list.items()},
            components_by_node={k: tuple(v) for k, v in components_by_node_list.items()},
            source_circuit=source_circuit,
            channel_by_device_key=channel_by_device_key,
            active_by_channel_sha=active_by_channel_sha,
            net_evidence=tuple(evidence_items),
            component_summaries=tuple(comp_summaries),
            derived=derived,
            drawn=drawn,
            physical=physical,
            rules=rules,
            body=body_evidence,
            allowed=allowed_sources,
            local_ref_value=mapping(body_binding['local_ref']),
            channel_binding_ref_value=mapping(body_binding['channel_binding_ref']),
            annotation_binding_ref_value=ann_ref_val,
        )
    except SnapshotDiagnosticError:
        raise
    except (KeyError, ValueError, TypeError) as exc:
        raise SnapshotDiagnosticError(f'corrupt snapshot body state: {exc}') from exc

    if not audit.local_verified or audit.blocking_issues:
        raise SnapshotDiagnosticError('sealed snapshot fails independent local body verification')
    if body_map != audit.body:
        raise SnapshotDiagnosticError('sealed snapshot body audit differs from independently evaluated facts')

    doc = body_evidence.payload
    external_ids = {text(mapping(s)['id']) for s in sequence(doc['shapes'])}
    local_record_ids = {r.sha256 for r in drawn_records_list}
    local_node_ids = {text(k) for k in nodes_map}
    _check_body_doc_flags(doc, body_map, external_ids, local_record_ids, local_node_ids)

    selected = next(cell for cell in source_circuit.cells if cell.id == source_circuit.selected_cell)
    path_by_dev_name = {text(mapping(mapping(p)['device_id'])['name']): mapping(p)
                        for p in sequence(audit.body['paths'])}
    terminals = tuple(mapping(t) for t in sequence(state['terminals']))
    if len(terminals) != len(selected.devices) * len(ROLES):
        raise SnapshotDiagnosticError('snapshot terminal count disagrees with source devices')
    seen_targets: set[tuple[str, str]] = set()
    for term_row in terminals:
        target_map = mapping(term_row['target'])
        dev_map = mapping(target_map['device_id'])
        dev_name = text(dev_map['name'])
        role = text(target_map['role'])
        seen_targets.add((dev_name, role))
        if role != 'B':
            if (term_row['support_status'] != 'established'
                    or not sequence(term_row['node_refs'])
                    or not sequence(term_row['component_refs'])
                    or term_row['context_path'] is not None
                    or term_row['local_observed_net_ids'] != term_row['observed_net_ids']):
                raise SnapshotDiagnosticError('snapshot local D/G/S terminal lacks independent local support')
        else:
            expected_path = path_by_dev_name.get(dev_name)
            if (expected_path is None or term_row['context_path'] != expected_path
                    or sequence(term_row['local_observed_net_ids']) != ()):
                raise SnapshotDiagnosticError('snapshot B terminal differs from its audited external body path')
            obs_names = tuple(text(mapping(n)['name']) for n in sequence(term_row['observed_net_ids']))
            path_obs_names = tuple(text(mapping(n)['name']) for n in sequence(expected_path['observed_net_ids']))
            expected_support = ('established'
                                if expected_path['chain_status'] == 'established' and term_row['channel_ref'] is not None
                                else 'indeterminate')
            if obs_names != path_obs_names or term_row['support_status'] != expected_support:
                raise SnapshotDiagnosticError('snapshot B terminal observation or support disagrees with path')
    if seen_targets != {(d.id.name, r) for d in selected.devices for r in ROLES}:
        raise SnapshotDiagnosticError('snapshot terminals do not cover every ordered D/G/S/B target')

    if not audit.external_issues:
        if 'external_body_issues' in checks_map:
            raise SnapshotDiagnosticError('unexpected checks.external_body_issues when body evaluation is clean')
    else:
        if 'external_body_issues' not in checks_map or actual_items != audit.external_issues:
            raise SnapshotDiagnosticError(
                'checks.external_body_issues is missing or differs from independently derived external issues'
            )
    return audit.external_issues
