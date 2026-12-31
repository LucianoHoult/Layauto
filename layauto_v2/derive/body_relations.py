"""Exact, read-only body context proofs, separate from the local graph.

This neutral evaluator checks internal source/owner closure. Its caller owns
captured-byte authentication; no expected net name creates a physical edge.
"""
from __future__ import annotations

from bisect import bisect_left, bisect_right
from dataclasses import dataclass, fields, is_dataclass, replace
from fractions import Fraction
from typing import TYPE_CHECKING, Literal, cast

if TYPE_CHECKING:
    from layauto_v2.state.analysis_annotation import AnalysisAnnotationDraft
    from layauto_v2.state.mutation import ProposedInitialState

from layauto_v2.domain.channel_identity import (
    SCOPE as CHANNEL_SCOPE, VERSION as CHANNEL_VERSION, ChannelProblem, ChannelRef, ChannelSeed, RationalRect,
)
from layauto_v2.domain.circuit import SemanticCircuitDraft, semantic_value
from layauto_v2.domain.codec import FrozenMap, Value, digest, freeze, rational
from layauto_v2.domain.evidence import EvidenceRecord, SourceRef
from layauto_v2.domain.geometry import (
    VERSION as GEOMETRY_VERSION, GeometryRecordId, GeometryRef, LayerPolicy, Rect, StreamLayerKey, UnitBinding,
    evidence_value, integer, mapping, record_identity, sequence, source_value, text,
)
from layauto_v2.domain.identifiers import CellId, NetId, identity_value
from layauto_v2.domain.local_connectivity import (
    CONDUCTOR_LAYERS as LOCAL_CONDUCTOR_LAYERS, CONNECTOR_PAIRS as LOCAL_CONNECTOR_PAIRS,
    CONSUMED_PHYSICAL as LOCAL_CONSUMED_PHYSICAL, SCOPE as LOCAL_SCOPE, VERSION as LOCAL_VERSION,
    ContactComponent, LocalContactBinding, LocalRef,
)
from layauto_v2.domain.net_annotation import (
    AnnotationBinding, AnnotationFragment, AnnotationProblem, AnnotationRef, AnnotationTargetId, NetEvidence,
    area as net_area, canonical_cover as net_canonical_cover, difference as net_difference,
    intersections as net_intersections, policy_for_operands, sha, validate_annotation_graph,
)
from layauto_v2.domain.publication import (
    SnapshotDiagnosticError, validate_external_body_issues_structure,
)
from layauto_v2.domain.regions import VERSION as REGION_VERSION, OperatorBinding, RegionRef
from layauto_v2.domain.results import EvidenceIssue
from layauto_v2.domain.source_location import ref_from_location
from layauto_v2.domain.terminal_relations import (
    ROLES, SCOPE as TERMINAL_SCOPE, VERSION as TERMINAL_VERSION, SupportStatus, TerminalProblem,
    TerminalRef, TerminalRelation, TerminalTarget, records as terminal_records_tuple, validate_terminal_graph,
)
from layauto_v2.state.annotation import AnnotationDraft, DRAFT_TYPES as ANNOTATION_TYPES
from layauto_v2.state.local_connectivity import (
    LocalConnectivityDraft, encloses_connector, same_layer_contact,
)
from layauto_v2.tech.schema import SchemaError, validate_payload
from .channel_identity import (
    CONSUMED_DERIVED as CHANNEL_CONSUMED_DERIVED, CONSUMED_PROFILE as CHANNEL_CONSUMED_PROFILE,
    ChannelIdentityDraft, DRAFT_TYPES as CHANNEL_TYPES,
)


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


def _dto_fields(value: object) -> FrozenMap:
    if not is_dataclass(value) or isinstance(value, type):
        raise TypeError('expected a Stage 2 value record')
    return FrozenMap({f.name: _dto_value(getattr(value, f.name)) for f in fields(value)})


def _dto_value(value: object) -> Value:
    if isinstance(value, FrozenMap):
        return value
    if isinstance(value, tuple):
        return tuple(_dto_value(v) for v in value)
    if is_dataclass(value):
        return _dto_fields(value)
    return freeze(value)


@dataclass(frozen=True)
class _VerifiedChannelTopology:
    channel_ref: RegionRef
    gate_nodes: tuple[LocalRef, ...]
    gate_components: tuple[LocalRef, ...]
    source_node: LocalRef
    source_component: LocalRef
    drain_node: LocalRef
    drain_component: LocalRef


def _verify_channel_topology_against_graph(
    *,
    terminal_records: dict[str, tuple[str, str, str, tuple[str, ...]]],
    node_info: dict[str, tuple[str, str, str]],
    node_by_region: dict[str, str],
    component_of_node: dict[str, str],
    channel_observations: FrozenMap,
    active_by_channel_sha: dict[str, str],
) -> dict[str, _VerifiedChannelTopology]:
    expected_topo_by_chan: dict[str, _VerifiedChannelTopology] = {}
    for owner_id, (chan_sha, src_reg_sha, drn_reg_sha, chan_contribs) in terminal_records.items():
        if chan_sha in expected_topo_by_chan:
            raise SnapshotDiagnosticError('duplicate channel region across terminal effective records')
        if active_by_channel_sha.get(chan_sha) != owner_id:
            raise SnapshotDiagnosticError('channel measurement active_id disagrees with effective channel owner')
        src_node_sha = node_by_region.get(src_reg_sha)
        drn_node_sha = node_by_region.get(drn_reg_sha)
        if src_node_sha is None or drn_node_sha is None:
            raise SnapshotDiagnosticError('channel source or drain region has no local node')
        contrib_set = set(chan_contribs)
        gate_node_shas = tuple(sorted(
            n_sha for n_sha, (layer, _, reg_owner) in node_info.items()
            if layer == 'POLY' and reg_owner in contrib_set
        ))
        if not gate_node_shas:
            raise SnapshotDiagnosticError('channel has no POLY gate node')
        gate_comp_shas = tuple(sorted({component_of_node[g] for g in gate_node_shas}))
        expected_topo_by_chan[chan_sha] = _VerifiedChannelTopology(
            RegionRef('region', chan_sha),
            tuple(LocalRef('node', g) for g in gate_node_shas),
            tuple(LocalRef('component', c) for c in gate_comp_shas),
            LocalRef('node', src_node_sha),
            LocalRef('component', component_of_node[src_node_sha]),
            LocalRef('node', drn_node_sha),
            LocalRef('component', component_of_node[drn_node_sha]),
        )
    if len(sequence(channel_observations['measurements'])) != len(expected_topo_by_chan):
        raise SnapshotDiagnosticError('channel measurement count disagrees with terminal effective records')
    actual_topo_rows = sequence(channel_observations['topology'])
    if len(actual_topo_rows) != len(expected_topo_by_chan):
        raise SnapshotDiagnosticError('channel topology count disagrees with terminal effective records')
    seen_chans: set[str] = set()
    for item in actual_topo_rows:
        f = mapping(mapping(item)['fields'])
        c_map = mapping(f['channel_ref'])
        c_sha = text(c_map['sha256'])
        if (c_sha in seen_chans or c_sha not in expected_topo_by_chan
                or RegionRef('region', c_sha).to_value() != c_map):
            raise SnapshotDiagnosticError('channel topology disagrees with effective channel geometry')
        seen_chans.add(c_sha)
        exp = expected_topo_by_chan[c_sha]
        if (tuple(n.to_value() for n in exp.gate_nodes) != sequence(f['gate_nodes'])
                or tuple(c.to_value() for c in exp.gate_components) != sequence(f['gate_components'])
                or exp.source_node.to_value() != mapping(f['source_node'])
                or exp.source_component.to_value() != mapping(f['source_component'])
                or exp.drain_node.to_value() != mapping(f['drain_node'])
                or exp.drain_component.to_value() != mapping(f['drain_component'])):
            raise SnapshotDiagnosticError('channel topology nodes or components disagree with local graph')
    return expected_topo_by_chan


def _expected_terminal_relations(
    *,
    source_circuit: SemanticCircuitDraft,
    binding_ref: TerminalRef,
    channel_by_device_key: dict[tuple[str, str], FrozenMap],
    association_count: int,
    topology_by_channel_sha: dict[str, _VerifiedChannelTopology],
    all_node_shas: set[str],
    all_comp_shas: set[str],
    targets_by_node_sha: dict[str, AnnotationRef],
    comp_summary_by_sha: dict[str, tuple[tuple[NetId, ...], tuple[AnnotationRef, ...]]],
    evidence_by_sha: dict[str, NetEvidence],
    audit_body: FrozenMap,
) -> tuple[TerminalRelation, ...]:
    selected = next(cell for cell in source_circuit.cells if cell.id == source_circuit.selected_cell)
    expected_dev_keys = {(selected.id.name, d.id.name) for d in selected.devices}
    if (association_count != len(selected.devices)
            or set(channel_by_device_key) != expected_dev_keys
            or len({text(v['sha256']) for v in channel_by_device_key.values()}) != len(selected.devices)):
        raise SnapshotDiagnosticError('channel associations do not form a bijection onto selected devices')
    selected_nets = tuple(n.id for n in selected.nets)
    paths = tuple(mapping(p) for p in sequence(audit_body['paths']))
    rows: list[TerminalRelation] = []
    for device in selected.devices:
        dev_key = (device.id.cell.name, device.id.name)
        chan_map = channel_by_device_key[dev_key]
        chan_sha = text(chan_map['sha256'])
        channel_ref = RegionRef('region', chan_sha)
        if channel_ref.to_value() != chan_map or chan_sha not in topology_by_channel_sha:
            raise SnapshotDiagnosticError('device channel reference does not close to verified channel topology')
        topo = topology_by_channel_sha[chan_sha]
        path_matches = tuple(p for p in paths if _device_key(mapping(p['device_id'])) == dev_key)
        if len(path_matches) != 1:
            raise SnapshotDiagnosticError('body paths must retain exactly one row per source device')
        path = path_matches[0]
        if tuple(t.role for t in device.terminals) != ROLES:
            raise SnapshotDiagnosticError('source device terminals violate canonical D/G/S/B order')
        for expected_term in device.terminals:
            role = expected_term.role
            node_refs: tuple[LocalRef, ...]
            comp_refs: tuple[LocalRef, ...]
            context_path: FrozenMap | None
            observed_nets: tuple[NetId, ...]
            support: SupportStatus
            extra_ev: set[AnnotationRef] = set()
            if role == 'B':
                context_path = path
                raw_node = path['local_body_node_ref']
                if raw_node is None:
                    node_refs = ()
                else:
                    n_map = mapping(raw_node)
                    n_sha = text(n_map['sha256'])
                    n_ref = LocalRef('node', n_sha)
                    if n_sha not in all_node_shas or n_ref.to_value() != n_map:
                        raise SnapshotDiagnosticError('body path local_body_node_ref is foreign to local nodes')
                    node_refs = (n_ref,)
                raw_comp = path['local_body_component_ref']
                if raw_comp is None:
                    comp_refs = ()
                else:
                    c_map = mapping(raw_comp)
                    c_sha = text(c_map['sha256'])
                    c_ref = LocalRef('component', c_sha)
                    if c_sha not in all_comp_shas or c_ref.to_value() != c_map:
                        raise SnapshotDiagnosticError('body path local_body_component_ref is foreign to local graph')
                    comp_refs = (c_ref,)
                obs_list: list[NetId] = []
                for net_val in sequence(path['observed_net_ids']):
                    matches = tuple(net for net in selected_nets if identity_value(net) == net_val)
                    if len(matches) != 1:
                        raise SnapshotDiagnosticError('body path observed net is absent from source cell')
                    obs_list.append(matches[0])
                observed_nets = tuple(sorted(set(obs_list), key=lambda item: item.id))
                if len(observed_nets) != len(obs_list):
                    raise SnapshotDiagnosticError('body path repeats an observed net identity')
                support = 'established' if path['chain_status'] == 'established' else 'indeterminate'
                for ev_val in sequence(path['evidence_refs']):
                    ev_map = mapping(ev_val)
                    ev_sha = text(ev_map['sha256'])
                    ev_ref = AnnotationRef('evidence', ev_sha)
                    if ev_sha not in evidence_by_sha or ev_ref.to_value() != ev_map:
                        raise SnapshotDiagnosticError('body path evidence does not close to annotation evidence')
                    extra_ev.add(ev_ref)
            else:
                context_path = None
                if role == 'D':
                    node_refs, comp_refs = (topo.drain_node,), (topo.drain_component,)
                elif role == 'S':
                    node_refs, comp_refs = (topo.source_node,), (topo.source_component,)
                else:
                    node_refs, comp_refs = topo.gate_nodes, topo.gate_components
                support = 'established'
                observed_nets = ()

            node_refs = tuple(sorted(set(node_refs), key=lambda item: item.sha256))
            comp_refs = tuple(sorted(set(comp_refs), key=lambda item: item.sha256))
            target_refs = tuple(sorted((targets_by_node_sha[n.sha256] for n in node_refs), key=lambda item: item.sha256))
            local_nets = tuple(sorted(
                {net for c in comp_refs for net in comp_summary_by_sha[c.sha256][0]},
                key=lambda item: item.id,
            ))
            if role == 'B' and local_nets != ():
                raise SnapshotDiagnosticError('B terminal must not carry local_observed_net_ids')
            evidence_refs = tuple(sorted(
                {ev for c in comp_refs for ev in comp_summary_by_sha[c.sha256][1]} | extra_ev,
                key=lambda item: item.sha256,
            ))
            if role != 'B':
                observed_nets = local_nets
            rows.append(TerminalRelation(
                TerminalTarget(binding_ref, device.id, role),
                expected_term,
                channel_ref,
                node_refs,
                comp_refs,
                target_refs,
                local_nets,
                evidence_refs,
                context_path,
                observed_nets,
                support,
            ))
    return tuple(rows)


@dataclass(frozen=True)
class AuthenticatedCaptureFacts:
    """Stage 1 capture-authenticated inputs from the creating checkpoint (no Stage 2 state)."""
    gds_record: EvidenceRecord
    formats: EvidenceRecord
    source_circuit: SemanticCircuitDraft
    channel_seeds: tuple[ChannelSeed, ...]
    raw_net_evidence: tuple[NetEvidence, ...]
    capture_binding: FrozenMap


def expected_channel_binding_ref(
    *,
    local_ref_value: FrozenMap,
    source_circuit: SemanticCircuitDraft,
    channel_seeds: tuple[ChannelSeed, ...],
    derived: EvidenceRecord,
    unit_ref_value: FrozenMap,
) -> ChannelRef:
    checked_seeds = terminal_records_tuple(channel_seeds, ChannelSeed, 'channel seeds')
    return ChannelRef(
        'binding',
        digest({
            'schema': CHANNEL_VERSION,
            'scope': CHANNEL_SCOPE,
            'local_ref': local_ref_value,
            'source_semantics': semantic_value(source_circuit),
            'selected_source_cell': identity_value(source_circuit.selected_cell),
            'source_evidence': evidence_value(source_circuit.preservation),
            'seeds': tuple(seed.to_value() for seed in checked_seeds),
            'derived': evidence_value(derived),
            'unit_ref': unit_ref_value,
            'consumed_profile': CHANNEL_CONSUMED_PROFILE,
            'consumed_derived': CHANNEL_CONSUMED_DERIVED,
        }),
    )


def expected_terminal_binding_ref(
    *,
    local_ref_value: FrozenMap,
    source_circuit: SemanticCircuitDraft,
    channel_seeds: tuple[ChannelSeed, ...],
    raw_net_evidence: tuple[NetEvidence, ...],
    derived: EvidenceRecord,
    body_evidence: EvidenceRecord,
    capture_binding: FrozenMap,
) -> TerminalRef:
    checked_seeds = terminal_records_tuple(channel_seeds, ChannelSeed, 'channel seeds')
    checked_net = terminal_records_tuple(raw_net_evidence, NetEvidence, 'net evidence')
    return TerminalRef(
        'binding',
        digest({
            'schema': TERMINAL_VERSION,
            'scope': TERMINAL_SCOPE,
            'local_ref': local_ref_value,
            'source_semantics': semantic_value(source_circuit),
            'source_preservation': evidence_value(source_circuit.preservation),
            'source_profile': source_circuit.profile_id,
            'source_dialect': source_circuit.dialect,
            'selected_source_cell': identity_value(source_circuit.selected_cell),
            'channel_seeds': tuple(seed.to_value() for seed in checked_seeds),
            'net_evidence': tuple(seed.to_value() for seed in checked_net),
            'derived': evidence_value(derived),
            'body_evidence': evidence_value(body_evidence),
            'capture_binding': capture_binding,
        }),
    )


def _expected_layer_policies(drawn: EvidenceRecord) -> dict[str, LayerPolicy]:
    if type(drawn) is not EvidenceRecord or drawn.kind != 'drawn' or len(drawn.sources) != 1:
        raise SnapshotDiagnosticError('expected single-source drawn owner')
    drawn_source = drawn.sources[0]
    policies: dict[str, LayerPolicy] = {}
    for idx, raw_row in enumerate(sequence(drawn.payload['layers'])):
        policy = LayerPolicy(
            mapping(raw_row),
            SourceRef(drawn_source.uri, drawn_source.sha256, field=f'/layers/{idx}'),
        )
        if policy.name in policies:
            raise SnapshotDiagnosticError('duplicate layer policy in drawn owner')
        policies[policy.name] = policy
    return policies


def _verify_channels_binding(
    channels_map: FrozenMap,
    *,
    expected_chan_binding: ChannelRef,
    channel_seeds: tuple[ChannelSeed, ...],
) -> None:
    if mapping(channels_map['binding_ref']) != expected_chan_binding.to_value():
        raise SnapshotDiagnosticError('channel observations binding_ref differs from authenticated capture binding')
    row_binding_val = FrozenMap({
        'type': 'ChannelRef',
        'fields': {'kind': 'binding', 'sha256': expected_chan_binding.sha256},
    })
    for table_name in ('locations', 'associations', 'topology', 'measurements', 'fin_relations', 'comparisons'):
        for item in sequence(channels_map[table_name]):
            fields_map = mapping(mapping(item)['fields'])
            if mapping(fields_map['binding_ref']) != row_binding_val:
                raise SnapshotDiagnosticError(
                    f'channel observations {table_name} row binding_ref differs from authenticated binding'
                )
    actual_seed_shas = [
        text(mapping(mapping(mapping(mapping(item)['fields'])['seed_ref'])['fields'])['sha256'])
        for item in sequence(channels_map['locations'])
    ]
    expected_seed_shas = [seed.ref.sha256 for seed in channel_seeds]
    if len(actual_seed_shas) != len(set(actual_seed_shas)) or set(actual_seed_shas) != set(expected_seed_shas):
        raise SnapshotDiagnosticError('channel observation seed_refs disagree with authenticated channel seeds')


@dataclass(frozen=True)
class _VerifiedGeometryRefs:
    units: UnitBinding
    top: str
    layout_ref: GeometryRef
    partition_ref: GeometryRef
    base_occupancy_ref: GeometryRef
    effective_ref: RegionRef
    record_rects: dict[str, Rect]
    record_layers: dict[str, str]


def _verify_geometry_against_capture(
    geometry: FrozenMap,
    *,
    gds_record: EvidenceRecord,
    formats: EvidenceRecord,
    policies: dict[str, LayerPolicy],
    physical: EvidenceRecord,
    drawn: EvidenceRecord,
) -> _VerifiedGeometryRefs:
    if type(gds_record) is not EvidenceRecord or gds_record.kind != 'gds' or len(gds_record.sources) != 1:
        raise SnapshotDiagnosticError('expected single-source captured GDS record')
    if type(formats) is not EvidenceRecord or formats.kind != 'formats' or len(formats.sources) != 1:
        raise SnapshotDiagnosticError('expected single-source formats owner')
    gds_source = gds_record.sources[0]
    formats_source = formats.sources[0]
    doc = gds_record.payload
    top = text(doc['top'])
    if text(geometry['top']) != top:
        raise SnapshotDiagnosticError('snapshot geometry top differs from captured GDS')
    expected_units = UnitBinding(
        mapping(formats.payload['unit_scale_contract']),
        mapping(doc['units']),
        SourceRef(formats_source.uri, formats_source.sha256, field='/unit_scale_contract'),
    )
    if mapping(geometry['units']) != expected_units.to_value():
        raise SnapshotDiagnosticError('snapshot geometry units differ from authenticated formats/GDS')

    expected_records: dict[str, Value] = {}
    ordered_record_values: list[FrozenMap] = []
    ordered_record_info: list[tuple[str, str, Rect]] = []
    record_rects: dict[str, Rect] = {}
    record_layers: dict[str, str] = {}
    unit_ref_val = expected_units.ref.to_value()
    for raw_elem in sequence(doc['elements']):
        row = mapping(raw_elem)
        layer = text(row['canonical_layer'])
        if layer not in policies:
            raise SnapshotDiagnosticError('captured GDS element references unknown drawn layer policy')
        policy = policies[layer]
        key = StreamLayerKey(text(row['element']), integer(row['layer']), integer(row['datatype']))
        if key.to_value() != policy.declaration['stream_key']:
            raise SnapshotDiagnosticError('captured GDS element stream key disagrees with drawn layer policy')
        offset, ordinal = integer(row['byte_offset']), integer(row['record_index'])
        source = SourceRef(gds_source.uri, gds_source.sha256, byte_offset=offset, record_index=ordinal)
        points = tuple(
            (integer(pair[0]), integer(pair[1]))
            for pair in (sequence(p) for p in sequence(row['xy']))
        )
        bounds = tuple(expected_units.source_to_canonical(integer(c)) for c in sequence(row['bbox']))
        if len(bounds) != 4:
            raise SnapshotDiagnosticError('captured GDS element bbox requires four coordinates')
        rec_rect = Rect(*bounds)
        rec_id = record_identity(source, top)
        rec_val = FrozenMap({
            'schema': GEOMETRY_VERSION,
            'id': rec_id.sha256,
            'top': top,
            'stream_key': key.to_value(),
            'layer': policy.name,
            'purpose': text(policy.declaration['purpose']),
            'source': source_value(source),
            'raw_xy': points,
            'rect': rec_rect.bounds,
            'unit_ref': unit_ref_val,
            'policy_ref': policy.ref.to_value(),
            'preservation': row,
        })
        expected_records[rec_id.sha256] = rec_val
        ordered_record_values.append(rec_val)
        ordered_record_info.append((rec_id.sha256, policy.name, rec_rect))
        record_rects[rec_id.sha256] = rec_rect
        record_layers[rec_id.sha256] = policy.name
    records_map = mapping(geometry['records'])
    if records_map != FrozenMap(expected_records):
        raise SnapshotDiagnosticError('snapshot geometry records differ from captured GDS and drawn layer policies')

    op_binding = OperatorBinding(physical, drawn, expected_units.ref)
    expected_op_ref_val = op_binding.ref.to_value()
    regions_map = mapping(geometry['regions'])
    for reg_key, reg_item in regions_map.items():
        reg_sha = text(reg_key)
        sha(reg_sha)
        reg_row = mapping(reg_item)
        if (mapping(reg_row['unit_ref']) != unit_ref_val
                or mapping(reg_row['operator_ref']) != expected_op_ref_val
                or digest(reg_row) != reg_sha):
            raise SnapshotDiagnosticError('snapshot geometry region disagrees with authenticated units/operators or digest')
        if text(reg_row['owner_id']) not in records_map:
            raise SnapshotDiagnosticError('snapshot geometry region references unknown drawn record')
        for contrib in sequence(reg_row['contributors']):
            if text(contrib) not in records_map:
                raise SnapshotDiagnosticError('snapshot geometry region contributor references unknown drawn record')

    pieces_map = mapping(geometry['pieces'])
    for piece_key, piece_item in pieces_map.items():
        piece_sha = text(piece_key)
        sha(piece_sha)
        piece_row = mapping(piece_item)
        if digest(piece_row) != piece_sha or text(mapping(piece_row['region_ref'])['sha256']) not in regions_map:
            raise SnapshotDiagnosticError('snapshot geometry piece disagrees with region or digest')

    # Purely re-anchor layout_ref, partition_ref, base_occupancy_ref and effective_ref
    # from authenticated capture inputs and published geometry records (no Stage 2 builders).
    sorted_policies = tuple(sorted(policies.values(), key=lambda p: p.name))
    layout_ref = GeometryRef(
        'layout',
        digest({
            'schema': GEOMETRY_VERSION,
            'gds': evidence_value(gds_record),
            'drawn': evidence_value(drawn),
            'formats': evidence_value(formats),
            'units': expected_units.to_value(),
            'policies': tuple(p.to_value() for p in sorted_policies),
            'records': tuple(ordered_record_values),
        }),
    )
    layer_axes: dict[str, tuple[tuple[int, ...], tuple[int, ...]]] = {}
    layer_part_vals: list[FrozenMap] = []
    for policy in sorted_policies:
        if not policy.projected:
            continue
        rects = [rec_rect for _, rec_layer, rec_rect in ordered_record_info if rec_layer == policy.name]
        xs = tuple(sorted({c for r in rects for c in (r.x0, r.x1)}))
        ys = tuple(sorted({c for r in rects for c in (r.y0, r.y1)}))
        layer_axes[policy.name] = (xs, ys)
        layer_part_vals.append(FrozenMap({
            'schema': GEOMETRY_VERSION,
            'layer': policy.name,
            'xs': xs,
            'ys': ys,
        }))
    partition_ref = GeometryRef(
        'base_partition',
        digest({
            'schema': GEOMETRY_VERSION,
            'algorithm': 'drawn-layer-edges/1',
            'boundary': 'half_open_min_included_max_excluded',
            'layout_ref': layout_ref.to_value(),
            'layers': tuple(layer_part_vals),
        }),
    )
    part_ref_val = partition_ref.to_value()
    base_frags: list[tuple[tuple[str, int, int, str], FrozenMap]] = []
    for rec_sha, rec_layer, rec_rect in ordered_record_info:
        if not policies[rec_layer].projected:
            continue
        xs, ys = layer_axes[rec_layer]
        x_start, y_start = bisect_right(xs, rec_rect.x0) - 1, bisect_right(ys, rec_rect.y0) - 1
        x_end, y_end = bisect_left(xs, rec_rect.x1), bisect_left(ys, rec_rect.y1)
        for ix in range(x_start, x_end):
            for iy in range(y_start, y_end):
                frag_rect = rec_rect.intersection(Rect(xs[ix], ys[iy], xs[ix + 1], ys[iy + 1]))
                if frag_rect is not None:
                    cell_val = FrozenMap({
                        'schema': 'layauto-base-cell-id/1',
                        'partition_ref': part_ref_val,
                        'layer': rec_layer,
                        'x': ix,
                        'y': iy,
                    })
                    frag_id = digest({
                        'schema': 'layauto-base-fragment-id/1',
                        'record_id': rec_sha,
                        'cell': cell_val,
                        'rect': frag_rect.bounds,
                        'unit_ref': unit_ref_val,
                    })
                    base_frags.append((
                        (rec_layer, ix, iy, rec_sha),
                        FrozenMap({
                            'schema': GEOMETRY_VERSION,
                            'id': frag_id,
                            'record_id': rec_sha,
                            'cell': cell_val,
                            'rect': frag_rect.bounds,
                            'unit_ref': unit_ref_val,
                        }),
                    ))
    base_frags.sort(key=lambda pair: pair[0])
    base_occupancy_ref = GeometryRef(
        'base_occupancy',
        digest({
            'schema': GEOMETRY_VERSION,
            'partition_ref': part_ref_val,
            'layout_ref': layout_ref.to_value(),
            'fragments': tuple(v for _, v in base_frags),
        }),
    )

    effective_by_record = mapping(geometry['effective_by_record'])
    expected_eff_owners = {rec_sha for rec_sha, rec_layer, _ in ordered_record_info if rec_layer in ('LI', 'OD')}
    if set(effective_by_record) != expected_eff_owners:
        raise SnapshotDiagnosticError('snapshot effective_by_record omits or adds non-effective drawn records')
    eff_record_vals: list[FrozenMap] = []
    for owner_sha in sorted(effective_by_record):
        eff_row = mapping(effective_by_record[owner_sha])
        owner_layer = record_layers[owner_sha]
        expected_op = 'cut' if owner_layer == 'LI' else 'terminal'
        if text(eff_row['operation']) != expected_op:
            raise SnapshotDiagnosticError('snapshot effective_by_record operation disagrees with drawn record layer')
        reg_ids = tuple(text(r) for r in sequence(eff_row['region_ids']))
        if any(r not in regions_map for r in reg_ids):
            raise SnapshotDiagnosticError('snapshot effective_by_record references unknown region')
        contribs = tuple(text(c) for c in sequence(eff_row['contributors']))
        if any(c not in records_map for c in contribs):
            raise SnapshotDiagnosticError('snapshot effective_by_record contributor references unknown drawn record')
        eff_record_vals.append(FrozenMap({
            'schema': REGION_VERSION,
            'record_id': owner_sha,
            'operation': expected_op,
            'contributors': contribs,
            'unit_ref': unit_ref_val,
            'operator_ref': expected_op_ref_val,
            'regions': tuple(mapping(regions_map[r_id]) for r_id in reg_ids),
        }))
    effective_ref = RegionRef(
        'draft',
        digest({
            'schema': REGION_VERSION,
            'base_ref': base_occupancy_ref.to_value(),
            'operators': op_binding.to_value(),
            'records': tuple(eff_record_vals),
        }),
    )
    return _VerifiedGeometryRefs(
        units=expected_units,
        top=top,
        layout_ref=layout_ref,
        partition_ref=partition_ref,
        base_occupancy_ref=base_occupancy_ref,
        effective_ref=effective_ref,
        record_rects=record_rects,
        record_layers=record_layers,
    )


def verify_candidate_body_diagnostics(candidate: ProposedInitialState) -> tuple[FrozenMap, ...]:
    """Verify full W014 diagnostics, layer/capture bindings and physical object bindings before freeze."""
    if sequence(candidate.channel_observations['issues']) or candidate.annotation.issues:
        raise SnapshotDiagnosticError('candidate retains blocking channel or net annotation issues')
    try:
        expected_policies = _expected_layer_policies(candidate.connectivity.binding.drawn)
        if set(candidate.layers) != set(expected_policies):
            raise SnapshotDiagnosticError('candidate layer table differs from bound drawn owner')
        for layer_name, expected_policy in expected_policies.items():
            if candidate.layers[layer_name].policy != expected_policy:
                raise SnapshotDiagnosticError(
                    f'candidate layer {layer_name} policy differs from bound drawn owner'
                )
        local_ref_val = candidate.connectivity.ref.to_value()
        expected_chan_binding = expected_channel_binding_ref(
            local_ref_value=local_ref_val,
            source_circuit=candidate.current,
            channel_seeds=candidate.channel_seeds,
            derived=candidate.annotation.binding.derived,
            unit_ref_value=candidate.layout.units.ref.to_value(),
        )
        _verify_channels_binding(
            candidate.channel_observations,
            expected_chan_binding=expected_chan_binding,
            channel_seeds=candidate.channel_seeds,
        )
        expected_net_evidence = tuple(
            sorted(
                terminal_records_tuple(candidate.raw_net_evidence, NetEvidence, 'net evidence'),
                key=lambda item: item.ref.sha256,
            )
        )
        if (candidate.annotation.binding.local_ref != candidate.connectivity.ref
                or candidate.annotation.binding.capture_binding != candidate.capture_binding
                or candidate.annotation.evidence != expected_net_evidence):
            raise SnapshotDiagnosticError('candidate annotation differs from authenticated local/capture inputs')
        terminal_binding = expected_terminal_binding_ref(
            local_ref_value=local_ref_val,
            source_circuit=candidate.current,
            channel_seeds=candidate.channel_seeds,
            raw_net_evidence=candidate.raw_net_evidence,
            derived=candidate.annotation.binding.derived,
            body_evidence=candidate.body_evidence,
            capture_binding=candidate.capture_binding,
        )
    except SnapshotDiagnosticError:
        raise
    except (ChannelProblem, AnnotationProblem, BodyProblem, TerminalProblem, ValueError, TypeError, KeyError) as exc:
        raise SnapshotDiagnosticError(f'candidate binding verification failed: {exc}') from exc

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

    try:
        terminal_records: dict[str, tuple[str, str, str, tuple[str, ...]]] = {}
        for eff_rec in candidate.connectivity.effective.records:
            if eff_rec.operation == 'terminal':
                if len(eff_rec.regions) != 3:
                    raise SnapshotDiagnosticError('candidate terminal effective record lacks three regions')
                terminal_records[eff_rec.record_id.sha256] = (
                    eff_rec.regions[0].ref.sha256,
                    eff_rec.regions[1].ref.sha256,
                    eff_rec.regions[2].ref.sha256,
                    tuple(c.sha256 for c in eff_rec.regions[0].contributors),
                )
        node_info: dict[str, tuple[str, str, str]] = {}
        node_by_region: dict[str, str] = {}
        for n in candidate.connectivity.nodes:
            r_sha = n.region.ref.sha256
            if r_sha in node_by_region:
                raise SnapshotDiagnosticError('candidate local nodes duplicate an effective region')
            node_by_region[r_sha] = n.ref.sha256
            node_info[n.ref.sha256] = (n.layer, r_sha, n.region.owner_id.sha256)
        component_of_node: dict[str, str] = {}
        for comp in candidate.connectivity.components:
            for member in comp.members:
                if member.sha256 not in node_info or member.sha256 in component_of_node:
                    raise SnapshotDiagnosticError('candidate local components do not partition local nodes')
                component_of_node[member.sha256] = comp.ref.sha256
        if set(component_of_node) != set(node_info):
            raise SnapshotDiagnosticError('candidate local components omit local nodes')

        channel_by_dev, active_by_chan = _channel_maps_from_observations(candidate.channel_observations)
        topo_by_chan = _verify_channel_topology_against_graph(
            terminal_records=terminal_records,
            node_info=node_info,
            node_by_region=node_by_region,
            component_of_node=component_of_node,
            channel_observations=candidate.channel_observations,
            active_by_channel_sha=active_by_chan,
        )
        targets_by_node = {t.node_ref.sha256: t.ref for t in candidate.annotation.targets}
        comp_summaries = {
            s.component_ref.sha256: (s.observed_net_ids, s.evidence_refs)
            for s in candidate.annotation.components
        }
        evidence_by_sha = {e.ref.sha256: e for e in candidate.annotation.evidence}
        selected = next(cell for cell in candidate.current.cells if cell.id == candidate.current.selected_cell)
        if selected.devices:
            if not candidate.terminals:
                raise SnapshotDiagnosticError('candidate terminal relations are empty for non-empty source cell')
            expected_relations = _expected_terminal_relations(
                source_circuit=candidate.current,
                binding_ref=terminal_binding,
                channel_by_device_key=channel_by_dev,
                association_count=len(sequence(candidate.channel_observations['associations'])),
                topology_by_channel_sha=topo_by_chan,
                all_node_shas=set(node_info),
                all_comp_shas={c.ref.sha256 for c in candidate.connectivity.components},
                targets_by_node_sha=targets_by_node,
                comp_summary_by_sha=comp_summaries,
                evidence_by_sha=evidence_by_sha,
                audit_body=audit.body,
            )
        else:
            expected_relations = ()
        if candidate.terminals != expected_relations:
            raise SnapshotDiagnosticError(
                'candidate terminal relations differ from independently verified physical objects'
            )
    except SnapshotDiagnosticError:
        raise
    except (KeyError, ValueError, TypeError) as exc:
        raise SnapshotDiagnosticError(f'corrupt candidate terminal state: {exc}') from exc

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
    capture_facts: AuthenticatedCaptureFacts,
) -> tuple[FrozenMap, ...]:
    """Verify published Stage 2 state and external body diagnostics without rebuilding Stage 2 state."""
    checks_map = mapping(state['checks'])
    actual_items = validate_external_body_issues_structure(checks_map, require_base_keys=True)
    try:
        if mapping(state['current']) != _dto_fields(source_circuit):
            raise SnapshotDiagnosticError('snapshot current circuit differs from authenticated source CDL')
        expected_body_sources = tuple(source_value(s) for s in body_evidence.sources)
        if sequence(state['body_sources']) != expected_body_sources:
            raise SnapshotDiagnosticError('snapshot body_sources differs from authenticated body evidence roles')

        expected_policies = _expected_layer_policies(drawn)
        layers_map = mapping(state['layers'])
        if set(layers_map) != set(expected_policies):
            raise SnapshotDiagnosticError('snapshot layers differ from authenticated drawn owner')
        for layer_name, expected_policy in expected_policies.items():
            if mapping(mapping(layers_map[layer_name])['policy']) != expected_policy.to_value():
                raise SnapshotDiagnosticError(
                    f'snapshot layer {layer_name} policy or source differs from authenticated drawn owner'
                )

        geometry = mapping(state['geometry'])
        geom_refs = _verify_geometry_against_capture(
            geometry,
            gds_record=capture_facts.gds_record,
            formats=capture_facts.formats,
            policies=expected_policies,
            physical=physical,
            drawn=drawn,
        )
        units = geom_refs.units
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
        effective_by_record = mapping(geometry['effective_by_record'])
        terminal_records: dict[str, tuple[str, str, str, tuple[str, ...]]] = {}
        expected_node_region_shas: set[str] = set()
        for owner_key, eff_item in effective_by_record.items():
            owner_sha = text(owner_key)
            sha(owner_sha)
            if owner_sha not in records_map:
                raise SnapshotDiagnosticError('snapshot effective record references unknown drawn record')
            eff_row = mapping(eff_item)
            reg_ids = tuple(text(r) for r in sequence(eff_row['region_ids']))
            if text(eff_row['operation']) == 'terminal':
                if len(reg_ids) != 3 or any(r not in regions_map for r in reg_ids):
                    raise SnapshotDiagnosticError('snapshot terminal effective record lacks three valid regions')
                chan_reg = mapping(regions_map[reg_ids[0]])
                if text(chan_reg['owner_id']) != owner_sha or text(chan_reg['role']) != 'channel':
                    raise SnapshotDiagnosticError('snapshot channel region disagrees with terminal effective owner')
                for sd_reg_id in reg_ids[1:]:
                    if text(mapping(regions_map[sd_reg_id])['owner_id']) != owner_sha:
                        raise SnapshotDiagnosticError('snapshot source/drain region disagrees with effective owner')
                    expected_node_region_shas.add(sd_reg_id)
                contribs = tuple(text(c) for c in sequence(chan_reg['contributors']))
                terminal_records[owner_sha] = (reg_ids[0], reg_ids[1], reg_ids[2], contribs)
            else:
                for eff_reg_id in reg_ids:
                    if eff_reg_id not in regions_map:
                        raise SnapshotDiagnosticError('snapshot cut effective record references unknown region')
                    if text(mapping(regions_map[eff_reg_id])['owner_id']) != owner_sha:
                        raise SnapshotDiagnosticError('snapshot cut region disagrees with effective owner')
                    expected_node_region_shas.add(eff_reg_id)
        for reg_key, reg_item in regions_map.items():
            reg_row = mapping(reg_item)
            owner_sha = text(reg_row['owner_id'])
            owner_layer = geom_refs.record_layers[owner_sha]
            if owner_layer in ('POLY', 'M1', 'BODY_N', 'BODY_P'):
                expected_node_region_shas.add(text(reg_key))

        connectivity = mapping(state['connectivity'])
        expected_conn_ops = FrozenMap({
            'physical_operators': LOCAL_CONSUMED_PHYSICAL,
            'local_connector_pairs': LOCAL_CONNECTOR_PAIRS,
            'local_rule': 'w004-toy-predicate/T05.contact_enclosure/2',
        })
        if connectivity['scope'] != LOCAL_SCOPE or mapping(connectivity['operators']) != expected_conn_ops:
            raise SnapshotDiagnosticError('snapshot connectivity scope or operators disagree with local contract')

        # R4-01: Cryptographically re-anchor connectivity['binding_id'] against authenticated owners & effective_ref.
        expected_conn_binding = LocalContactBinding(
            physical, drawn, rules, geom_refs.effective_ref, units.ref, geom_refs.top
        )
        conn_binding_id = text(connectivity['binding_id'])
        sha(conn_binding_id)
        if conn_binding_id != expected_conn_binding.ref.sha256:
            raise SnapshotDiagnosticError(
                'snapshot connectivity binding_id differs from authenticated local contact binding'
            )
        conn_binding_ref_val = expected_conn_binding.ref.to_value()

        nodes_map = mapping(connectivity['nodes'])
        nodes_by_owner_list: dict[str, list[FrozenMap]] = {}
        node_info: dict[str, tuple[str, str, str]] = {}
        node_rects: dict[str, tuple[Rect, ...]] = {}
        node_to_val: dict[str, FrozenMap] = {}
        node_by_region: dict[str, str] = {}
        for node_key, node_item in nodes_map.items():
            node_sha = text(node_key)
            sha(node_sha)
            node_row = mapping(node_item)
            reg_sha = text(node_row['region_id'])
            if reg_sha not in regions_map or reg_sha in node_by_region:
                raise SnapshotDiagnosticError('snapshot local node references missing or duplicate region')
            region_row = mapping(regions_map[reg_sha])
            owner_sha = text(region_row['owner_id'])
            if owner_sha not in records_map:
                raise SnapshotDiagnosticError('snapshot local node region references unknown drawn record')
            node_layer = text(node_row['layer'])
            if node_layer not in LOCAL_CONDUCTOR_LAYERS or text(mapping(records_map[owner_sha])['layer']) != node_layer:
                raise SnapshotDiagnosticError('snapshot local node layer disagrees with drawn record layer')
            if text(region_row['role']) == 'channel':
                raise SnapshotDiagnosticError('snapshot local node references channel region')
            node_val = FrozenMap({
                'schema': LOCAL_VERSION,
                'layer': node_layer,
                'region': region_row,
                'binding_ref': conn_binding_ref_val,
            })
            if node_sha != digest(node_val):
                raise SnapshotDiagnosticError('snapshot local node digest disagrees with region or connectivity binding')
            rects = tuple(
                Rect(*(integer(v) for v in sequence(r)))
                for r in sequence(region_row['rectangles'])
            )
            node_by_region[reg_sha] = node_sha
            node_info[node_sha] = (node_layer, reg_sha, owner_sha)
            node_rects[node_sha] = rects
            node_to_val[node_sha] = node_val
            nodes_by_owner_list.setdefault(owner_sha, []).append(LocalRef('node', node_sha).to_value())

        # Verify completeness of local conductor nodes against drawn/effective geometry.
        if set(node_by_region) != expected_node_region_shas:
            raise SnapshotDiagnosticError('snapshot local nodes omit or add conductor regions')
        direct_conductor_owners = {
            rec_sha for rec_sha, rec_layer in geom_refs.record_layers.items()
            if rec_layer in ('POLY', 'M1', 'BODY_N', 'BODY_P')
        }
        for rec_sha in direct_conductor_owners:
            owner_nodes = nodes_by_owner_list.get(rec_sha, ())
            if len(owner_nodes) != 1:
                raise SnapshotDiagnosticError('snapshot local nodes missing direct conductor record')
            n_sha = text(owner_nodes[0]['sha256'])
            if node_rects[n_sha] != (geom_refs.record_rects[rec_sha],):
                raise SnapshotDiagnosticError('snapshot direct conductor node geometry disagrees with drawn record')

        # R4-02: Verify local edges are physically sound & complete, and verify enclosure audits.
        edges_map = mapping(connectivity['edges'])
        neighbors: dict[str, set[str]] = {n_sha: set() for n_sha in node_info}
        expected_edge_values: dict[str, FrozenMap] = {}
        sorted_node_shas = sorted(node_info)
        for idx_a, n_a in enumerate(sorted_node_shas):
            layer_a = node_info[n_a][0]
            rects_a = node_rects[n_a]
            for n_b in sorted_node_shas[idx_a + 1:]:
                if node_info[n_b][0] == layer_a and same_layer_contact(rects_a, node_rects[n_b]):
                    e_val = FrozenMap({
                        'schema': LOCAL_VERSION,
                        'kind': 'same_layer',
                        'endpoints': (LocalRef('node', n_a).to_value(), LocalRef('node', n_b).to_value()),
                        'binding_ref': conn_binding_ref_val,
                        'connector_id': None,
                    })
                    expected_edge_values[digest(e_val)] = e_val
                    neighbors[n_a].add(n_b)
                    neighbors[n_b].add(n_a)

        margin_ticks = Fraction(1, units.canonical_tick_nm)
        expected_audits_list: list[FrozenMap] = []
        for rec_sha in sorted(geom_refs.record_layers):
            rec_layer = geom_refs.record_layers[rec_sha]
            if rec_layer not in LOCAL_CONNECTOR_PAIRS:
                continue
            conn_rect = geom_refs.record_rects[rec_sha]
            conn_ends: list[str] = []
            for side_layer in cast(tuple[str, ...], LOCAL_CONNECTOR_PAIRS[rec_layer]):
                cands = tuple(
                    n_sha for n_sha in sorted_node_shas
                    if node_info[n_sha][0] == side_layer
                    and any(piece.intersection(conn_rect) is not None for piece in node_rects[n_sha])
                )
                if len(cands) != 1:
                    raise SnapshotDiagnosticError(
                        f'snapshot local connector {rec_layer} lacks unique {side_layer} endpoint'
                    )
                ep_sha = cands[0]
                conn_ends.append(ep_sha)
                enc_status: Literal['pass', 'violation'] = (
                    'pass' if encloses_connector(node_rects[ep_sha], conn_rect, margin_ticks) else 'violation'
                )
                expected_audits_list.append(FrozenMap({
                    'schema': LOCAL_VERSION,
                    'connector_id': rec_sha,
                    'node_ref': LocalRef('node', ep_sha).to_value(),
                    'layer': side_layer,
                    'margin_ticks': margin_ticks,
                    'status': enc_status,
                    'binding_ref': conn_binding_ref_val,
                }))
            ep0, ep1 = sorted(conn_ends)
            c_edge_val = FrozenMap({
                'schema': LOCAL_VERSION,
                'kind': 'connector',
                'endpoints': (LocalRef('node', ep0).to_value(), LocalRef('node', ep1).to_value()),
                'binding_ref': conn_binding_ref_val,
                'connector_id': rec_sha,
            })
            expected_edge_values[digest(c_edge_val)] = c_edge_val
            neighbors[ep0].add(ep1)
            neighbors[ep1].add(ep0)

        if edges_map != FrozenMap(expected_edge_values):
            raise SnapshotDiagnosticError('snapshot local edges disagree with physical geometry or connectivity binding')

        expected_enclosure_rows = tuple(sorted(expected_audits_list, key=digest))
        actual_enclosure_rows = tuple(mapping(a) for a in sequence(connectivity['enclosure']))
        if actual_enclosure_rows != expected_enclosure_rows:
            raise SnapshotDiagnosticError('snapshot local enclosure audits disagree with physical geometry or binding')

        # R4-02: Compute exact connected components induced by verified (nodes, edges) and compare.
        remaining_nodes = set(neighbors)
        expected_components_map: dict[str, tuple[str, ...]] = {}
        comp_to_val: dict[str, FrozenMap] = {}
        while remaining_nodes:
            seed_node = min(remaining_nodes)
            pending = [seed_node]
            members_set = {seed_node}
            remaining_nodes.remove(seed_node)
            while pending:
                cur_node = pending.pop()
                for nbr in neighbors[cur_node]:
                    if nbr in remaining_nodes:
                        remaining_nodes.remove(nbr)
                        members_set.add(nbr)
                        pending.append(nbr)
            sorted_members = tuple(sorted(members_set))
            c_val = FrozenMap({
                'schema': LOCAL_VERSION,
                'members': tuple(LocalRef('node', m).to_value() for m in sorted_members),
                'binding_ref': conn_binding_ref_val,
            })
            c_sha = digest(c_val)
            expected_components_map[c_sha] = sorted_members
            comp_to_val[c_sha] = c_val

        components_map = mapping(connectivity['components'])
        if components_map != FrozenMap(expected_components_map):
            raise SnapshotDiagnosticError(
                'snapshot local components disagree with connected components induced by local nodes and edges'
            )

        components_by_node_list: dict[str, list[FrozenMap]] = {}
        component_of_node: dict[str, str] = {}
        for comp_sha, sorted_members in expected_components_map.items():
            comp_val = LocalRef('component', comp_sha).to_value()
            for m_sha in sorted_members:
                component_of_node[m_sha] = comp_sha
                components_by_node_list.setdefault(m_sha, []).append(comp_val)

        # R4-01: Cryptographically re-anchor body['binding']['local_ref'] against LocalConnectivityDraft.ref.
        required_ops = sequence(physical.payload['required_operator_refs'])
        local_coverage = FrozenMap({
            'scope': LOCAL_SCOPE,
            'executed_contact_operators': tuple(LOCAL_CONSUMED_PHYSICAL),
            'executed_rules': ('T05.contact_enclosure:local CONTACT,VIA0,GCONTACT sides only',),
            'unconsumed_operator_refs': tuple(ref for ref in required_ops if ref not in LOCAL_CONSUMED_PHYSICAL),
            'deferred': (
                'external_body_and_BTAP', 'complete_T05_and_mandatory_rule_set',
                'manufacturing_coordinates_and_region_occupancy', 'FIN_device_extraction',
                'semantic_net_join_and_annotation', 'lifecycle', 'baseline_publication',
                'no_change_terminal_and_Stage6',
            ),
            'node_count': len(nodes_map),
            'edge_count': len(edges_map),
            'connector_record_count': sum(1 for e in expected_edge_values.values() if e['kind'] == 'connector'),
            'enclosure_side_count': len(expected_enclosure_rows),
        })
        local_enc_status: Literal['pass', 'violation'] = (
            'violation' if any(a['status'] == 'violation' for a in expected_enclosure_rows) else 'pass'
        )
        expected_local_draft_ref = LocalRef(
            'draft',
            digest({
                'schema': LOCAL_VERSION,
                'effective_ref': geom_refs.effective_ref.to_value(),
                'binding': expected_conn_binding.to_value(),
                'nodes': tuple(node_to_val[n_sha] for n_sha in sorted_node_shas),
                'edges': tuple(expected_edge_values[e_sha] for e_sha in sorted(expected_edge_values)),
                'audits': expected_enclosure_rows,
                'components': tuple(comp_to_val[c_sha] for c_sha in sorted(comp_to_val)),
                'local_enclosure_status': local_enc_status,
                'coverage': local_coverage,
            }),
        )
        expected_local_ref_val = expected_local_draft_ref.to_value()

        body_map = mapping(state['body'])
        body_binding = mapping(body_map['binding'])
        if mapping(body_binding['local_ref']) != expected_local_ref_val:
            raise SnapshotDiagnosticError(
                'snapshot body local_ref differs from authenticated local connectivity draft ref'
            )

        expected_chan_binding = expected_channel_binding_ref(
            local_ref_value=expected_local_ref_val,
            source_circuit=capture_facts.source_circuit,
            channel_seeds=capture_facts.channel_seeds,
            derived=derived,
            unit_ref_value=units.ref.to_value(),
        )
        expected_chan_binding_val = expected_chan_binding.to_value()
        if mapping(body_binding['channel_binding_ref']) != expected_chan_binding_val:
            raise SnapshotDiagnosticError(
                'snapshot body channel_binding_ref differs from authenticated channel binding ref'
            )

        channels_map = mapping(state['channels'])
        annotation_map = mapping(state['annotation'])
        if sequence(channels_map['issues']) or sequence(annotation_map['issues']):
            raise SnapshotDiagnosticError('sealed snapshot retains blocking channel or annotation issues')
        _verify_channels_binding(
            channels_map,
            expected_chan_binding=expected_chan_binding,
            channel_seeds=capture_facts.channel_seeds,
        )

        channel_by_device_key, active_by_channel_sha = _channel_maps_from_observations(channels_map)
        topo_by_chan = _verify_channel_topology_against_graph(
            terminal_records=terminal_records,
            node_info=node_info,
            node_by_region=node_by_region,
            component_of_node=component_of_node,
            channel_observations=channels_map,
            active_by_channel_sha=active_by_channel_sha,
        )

        if mapping(annotation_map['rules_source']) != source_value(rules.sources[0]):
            raise SnapshotDiagnosticError('snapshot annotation rules_source differs from bound rules owner')
        expected_ev_map = FrozenMap({ev.ref.sha256: _dto_fields(ev) for ev in capture_facts.raw_net_evidence})
        if mapping(annotation_map['evidence']) != expected_ev_map:
            raise SnapshotDiagnosticError('snapshot annotation evidence differs from authenticated net query evidence')

        evidence_items = tuple(sorted(capture_facts.raw_net_evidence, key=lambda item: item.ref.sha256))
        evidence_by_sha = {ev.ref.sha256: ev for ev in evidence_items}

        # R4-01: Cryptographically re-anchor annotation['binding_id'] against authenticated AnnotationBinding.ref.
        expected_topology = tuple(
            ContactComponent(
                tuple(LocalRef('node', m) for m in expected_components_map[c_sha]),
                expected_conn_binding.ref,
            )
            for c_sha in sorted(expected_components_map)
        )
        expected_ann_binding = AnnotationBinding(
            expected_local_draft_ref,
            geom_refs.effective_ref,
            geom_refs.layout_ref,
            units.ref,
            geom_refs.partition_ref,
            units.canonical_tick_nm,
            geom_refs.top,
            capture_facts.source_circuit.selected_cell,
            digest(semantic_value(capture_facts.source_circuit)),
            capture_facts.source_circuit.preservation.sources[0],
            derived,
            drawn,
            expected_topology,
            tuple(sorted((GeometryRecordId(rec_sha) for rec_sha in records_map), key=lambda item: item.sha256)),
            tuple(ev.ref for ev in evidence_items),
            capture_facts.capture_binding,
        )
        ann_binding_ref = expected_ann_binding.ref
        ann_binding_ref_val = ann_binding_ref.to_value()
        if text(annotation_map['binding_id']) != ann_binding_ref.sha256:
            raise SnapshotDiagnosticError(
                'snapshot annotation binding_id differs from authenticated annotation binding'
            )
        if mapping(body_binding['annotation_binding_ref']) != ann_binding_ref_val:
            raise SnapshotDiagnosticError(
                'snapshot body annotation_binding_ref differs from authenticated annotation binding'
            )

        targets_by_node: dict[str, AnnotationRef] = {}
        targets_by_comp: dict[str, list[str]] = {c_sha: [] for c_sha in expected_components_map}
        target_layer_by_sha: dict[str, str] = {}
        target_rects_nm_by_sha: dict[str, tuple[RationalRect, ...]] = {}
        for t_key, t_item in mapping(annotation_map['targets']).items():
            t_sha = text(t_key)
            sha(t_sha)
            t_row = mapping(t_item)
            n_sha = text(t_row['node'])
            c_sha = text(t_row['component'])
            if n_sha not in node_info or n_sha in targets_by_node or component_of_node.get(n_sha) != c_sha:
                raise SnapshotDiagnosticError('snapshot annotation target node or component disagrees with local graph')
            n_layer, n_reg, n_owner = node_info[n_sha]
            rebuilt_tid = AnnotationTargetId(
                ann_binding_ref, n_layer, GeometryRecordId(n_owner), RegionRef('region', n_reg)
            )
            if (t_sha != rebuilt_tid.ref.sha256
                    or mapping(t_row['id']) != _dto_fields(rebuilt_tid)
                    or mapping(t_row['source']) != mapping(mapping(records_map[n_owner])['source'])):
                raise SnapshotDiagnosticError('snapshot annotation target identity or source disagrees with drawn owner')
            targets_by_node[n_sha] = rebuilt_tid.ref
            targets_by_comp[c_sha].append(t_sha)
            target_layer_by_sha[t_sha] = n_layer
            target_rects_nm_by_sha[t_sha] = net_canonical_cover(tuple(
                RationalRect(*(units.canonical_to_nm(c) for c in rect.bounds))
                for rect in node_rects[n_sha]
            ))
        if set(targets_by_node) != set(node_info):
            raise SnapshotDiagnosticError('snapshot annotation targets do not cover every local node')

        # R4-02: Verify every annotation fragment's key digest, exact fields, evidence soundness/completeness,
        # pairwise disjointness and exact geometric coverage of its target region.
        supported_ev_by_layer: dict[str, tuple[NetEvidence, ...]] = {}
        supported_ev_lists: dict[str, list[NetEvidence]] = {}
        for ev in evidence_items:
            ev_policy = policy_for_operands(derived, drawn, ev)
            if ev_policy['supported'] is True:
                supported_ev_lists.setdefault(text(ev_policy['target_layer']), []).append(ev)
        for layer_k, ev_list in supported_ev_lists.items():
            supported_ev_by_layer[layer_k] = tuple(ev_list)

        ev_by_target: dict[str, set[str]] = {t.sha256: set() for t in targets_by_node.values()}
        nets_by_target: dict[str, set[NetId]] = {t.sha256: set() for t in targets_by_node.values()}
        frag_rect_groups_by_target: dict[str, list[tuple[RationalRect, ...]]] = {
            t.sha256: [] for t in targets_by_node.values()
        }
        seen_frag_ev_sets_by_target: dict[str, set[tuple[str, ...]]] = {
            t.sha256: set() for t in targets_by_node.values()
        }
        for f_key, f_item in mapping(annotation_map['fragments']).items():
            f_sha = text(f_key)
            sha(f_sha)
            f_row = mapping(f_item)
            f_t_sha = text(mapping(f_row['target_ref'])['sha256'])
            if f_t_sha not in ev_by_target:
                raise SnapshotDiagnosticError('snapshot annotation fragment references unknown target')
            f_ev_shas = tuple(text(mapping(r)['sha256']) for r in sequence(f_row['evidence_refs']))
            if any(e_s not in evidence_by_sha for e_s in f_ev_shas):
                raise SnapshotDiagnosticError('snapshot annotation fragment references unknown net evidence')
            def _frag_frac(raw: Value) -> Fraction:
                if type(raw) is not Fraction:
                    raise SnapshotDiagnosticError('snapshot annotation fragment coordinate requires exact Fraction')
                return raw

            f_rects = tuple(
                RationalRect(
                    _frag_frac(mapping(r)['x0']),
                    _frag_frac(mapping(r)['y0']),
                    _frag_frac(mapping(r)['x1']),
                    _frag_frac(mapping(r)['y1']),
                )
                for r in sequence(f_row['rectangles'])
            )
            f_nets = tuple(_reconstruct_net_id(mapping(n)) for n in sequence(f_row['net_ids']))
            rebuilt_frag = AnnotationFragment(
                AnnotationRef('target', f_t_sha),
                f_rects,
                tuple(AnnotationRef('evidence', e_s) for e_s in f_ev_shas),
                f_nets,
                text(f_row['status']),
                text(f_row['validity']),
                text(f_row['schema_version']),
            )
            if f_sha != rebuilt_frag.ref.sha256 or f_row != _dto_fields(rebuilt_frag):
                raise SnapshotDiagnosticError('snapshot annotation fragment key digest or fields disagree with value')
            exp_f_nets = tuple(sorted({evidence_by_sha[e_s].net_id for e_s in f_ev_shas}, key=lambda item: item.id))
            if f_nets != exp_f_nets:
                raise SnapshotDiagnosticError('snapshot annotation fragment net_ids disagree with fragment evidence')
            if f_ev_shas in seen_frag_ev_sets_by_target[f_t_sha]:
                raise SnapshotDiagnosticError('snapshot annotation target repeats identical evidence fragment group')
            seen_frag_ev_sets_by_target[f_t_sha].add(f_ev_shas)
            layer_evs = supported_ev_by_layer.get(target_layer_by_sha[f_t_sha], ())
            layer_ev_by_sha = {ev.ref.sha256: ev for ev in layer_evs}
            f_ev_sha_set = set(f_ev_shas)
            for e_s in f_ev_shas:
                if e_s not in layer_ev_by_sha or net_difference(f_rects, (layer_ev_by_sha[e_s].rectangle,)):
                    raise SnapshotDiagnosticError(
                        'snapshot annotation fragment extends beyond its cited net evidence geometry'
                    )
            for ev in layer_evs:
                if ev.ref.sha256 not in f_ev_sha_set and net_intersections(f_rects, (ev.rectangle,)):
                    raise SnapshotDiagnosticError(
                        'snapshot annotation fragment omits overlapping supported net evidence'
                    )
            frag_rect_groups_by_target[f_t_sha].append(f_rects)
            if f_ev_shas:
                ev_by_target[f_t_sha].update(f_ev_shas)
                nets_by_target[f_t_sha].update(f_nets)

        for t_sha, target_cover in target_rects_nm_by_sha.items():
            groups = frag_rect_groups_by_target[t_sha]
            if not groups:
                raise SnapshotDiagnosticError('snapshot annotation target has no geometric fragments')
            summed_area = sum((net_area(grp) for grp in groups), Fraction())
            all_frag_rects = tuple(rect for grp in groups for rect in grp)
            if summed_area != net_area(target_cover) or net_canonical_cover(all_frag_rects) != target_cover:
                raise SnapshotDiagnosticError(
                    'snapshot annotation fragments do not exactly partition target geometry'
                )

        comp_summaries: list[_ComponentNetOperand] = []
        comp_summary_by_sha: dict[str, tuple[tuple[NetId, ...], tuple[AnnotationRef, ...]]] = {}
        comp_rows = sequence(annotation_map['components'])
        if len(comp_rows) != len(expected_components_map):
            raise SnapshotDiagnosticError('snapshot annotation component count disagrees with local components')
        for comp_item in comp_rows:
            comp_row = mapping(comp_item)
            comp_ref_map = mapping(comp_row['component_ref'])
            c_sha = text(comp_ref_map['sha256'])
            if c_sha in comp_summary_by_sha or c_sha not in expected_components_map:
                raise SnapshotDiagnosticError('snapshot annotation component summary references unknown component')
            comp_ref_val = LocalRef('component', c_sha).to_value()
            actual_members = tuple(text(mapping(m)['sha256']) for m in sequence(comp_row['members']))
            expected_members = expected_components_map[c_sha]
            actual_targets = tuple(text(mapping(t)['sha256']) for t in sequence(comp_row['target_refs']))
            expected_targets = tuple(sorted(targets_by_comp[c_sha]))
            obs_nets = tuple(_reconstruct_net_id(mapping(n)) for n in sequence(comp_row['observed_net_ids']))
            exp_nets = tuple(sorted({n for t_s in expected_targets for n in nets_by_target[t_s]}, key=lambda item: item.id))
            ev_shas = tuple(text(mapping(r)['sha256']) for r in sequence(comp_row['evidence_refs']))
            exp_ev_shas = tuple(sorted({e_s for t_s in expected_targets for e_s in ev_by_target[t_s]}))
            if (actual_members != expected_members or actual_targets != expected_targets
                    or obs_nets != exp_nets or ev_shas != exp_ev_shas):
                raise SnapshotDiagnosticError(
                    'snapshot annotation component summary disagrees with physical component or fragments'
                )
            ev_ref_objs = tuple(AnnotationRef('evidence', e_s) for e_s in ev_shas)
            ev_refs = tuple(r.to_value() for r in ev_ref_objs)
            comp_summaries.append(_ComponentNetOperand(comp_ref_val, obs_nets, ev_refs))
            comp_summary_by_sha[c_sha] = (obs_nets, ev_ref_objs)

        terminal_binding = expected_terminal_binding_ref(
            local_ref_value=expected_local_ref_val,
            source_circuit=capture_facts.source_circuit,
            channel_seeds=capture_facts.channel_seeds,
            raw_net_evidence=capture_facts.raw_net_evidence,
            derived=derived,
            body_evidence=body_evidence,
            capture_binding=capture_facts.capture_binding,
        )

        audit = _evaluate_body_core(
            layout_top=geom_refs.top,
            gds_source=body_evidence.sources[1],
            nominal_tick_m=units.nominal_tick_m,
            unit_ref_value=units.ref.to_value(),
            drawn_records=tuple(drawn_records_list),
            nodes_by_owner={k: tuple(v) for k, v in nodes_by_owner_list.items()},
            components_by_node={k: tuple(v) for k, v in components_by_node_list.items()},
            source_circuit=source_circuit,
            channel_by_device_key=channel_by_device_key,
            active_by_channel_sha=active_by_channel_sha,
            net_evidence=evidence_items,
            component_summaries=tuple(comp_summaries),
            derived=derived,
            drawn=drawn,
            physical=physical,
            rules=rules,
            body=body_evidence,
            allowed=allowed_sources,
            local_ref_value=expected_local_ref_val,
            channel_binding_ref_value=expected_chan_binding_val,
            annotation_binding_ref_value=ann_binding_ref_val,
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

    try:
        selected = next(cell for cell in source_circuit.cells if cell.id == source_circuit.selected_cell)
        terminals = tuple(mapping(t) for t in sequence(state['terminals']))
        if selected.devices:
            if not terminals:
                raise SnapshotDiagnosticError('snapshot terminals are empty for non-empty source cell')
            expected_relations = _expected_terminal_relations(
                source_circuit=source_circuit,
                binding_ref=terminal_binding,
                channel_by_device_key=channel_by_device_key,
                association_count=len(sequence(channels_map['associations'])),
                topology_by_channel_sha=topo_by_chan,
                all_node_shas=set(node_info),
                all_comp_shas=set(comp_summary_by_sha),
                targets_by_node_sha=targets_by_node,
                comp_summary_by_sha=comp_summary_by_sha,
                evidence_by_sha=evidence_by_sha,
                audit_body=audit.body,
            )
            expected_terminal_rows = tuple(_dto_fields(rel) for rel in expected_relations)
        else:
            expected_terminal_rows = ()
        if terminals != expected_terminal_rows:
            raise SnapshotDiagnosticError(
                'snapshot terminal relations differ from independently verified physical objects'
            )
    except SnapshotDiagnosticError:
        raise
    except (KeyError, ValueError, TypeError) as exc:
        raise SnapshotDiagnosticError(f'corrupt snapshot terminal relations: {exc}') from exc

    if not audit.external_issues:
        if 'external_body_issues' in checks_map:
            raise SnapshotDiagnosticError('unexpected checks.external_body_issues when body evaluation is clean')
    else:
        if 'external_body_issues' not in checks_map or actual_items != audit.external_issues:
            raise SnapshotDiagnosticError(
                'checks.external_body_issues is missing or differs from independently derived external issues'
            )
    return audit.external_issues
