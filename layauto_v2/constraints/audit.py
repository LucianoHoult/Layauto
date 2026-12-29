"""Freeze a formal rule invocation for repository readback."""
from __future__ import annotations

from collections import Counter
from collections.abc import Iterator
from dataclasses import replace
from fractions import Fraction
from itertools import combinations

from layauto_v2.domain.codec import FrozenMap
from layauto_v2.domain.evidence import EvidenceRecord, SourceRef
from layauto_v2.domain.geometry import integer, mapping, sequence, source_value, text
from layauto_v2.domain.policy import BODY, CONTACT_ENCLOSURE, LI_SPACING, M1_SPACING, REQUIRED_M1_RULES
from layauto_v2.domain.publication import (
    EXTERNAL_BODY_ISSUES_VERSION, AuditBinding, AuditIssue, RuleAudit,
    order_external_body_issues, validate_external_body_issues_structure,
)
from layauto_v2.domain.source_location import ref_from_location
from layauto_v2.tech.rules import RuleRecord

from .result import MissingRule, Observation, PairMeasurement, RuleCheck, RuleReport, ShapeWitness


def _shape(shape: ShapeWitness) -> FrozenMap:
    return FrozenMap({'record_id': shape.record_id, 'rect': shape.rect.bounds,
                      'source': source_value(shape.source), 'region_id': shape.region_id,
                      'piece_id': shape.piece_id, 'cuts': tuple(_shape(cut) for cut in shape.cuts)})


def _pair(pair: PairMeasurement) -> FrozenMap:
    return FrozenMap({'first': _shape(pair.first), 'second': _shape(pair.second),
                      'dx_dbu': pair.dx_dbu, 'dy_dbu': pair.dy_dbu, 'nm_per_dbu': pair.nm_per_dbu,
                      'threshold_nm': pair.threshold_nm, 'same_layer_contact': pair.same_layer_contact,
                      'status': pair.status, 'distance_nm': pair.distance_nm,
                      'distance_squared_nm2': pair.distance_squared_nm2})


def _row(check: RuleCheck) -> FrozenMap:
    rule, issue = check.rule, check.issue
    return FrozenMap({
        'id': rule.id, 'status': check.status, 'source': source_value(rule.source),
        'declaration': rule.declaration if isinstance(rule, RuleRecord) else None,
        'policy_action': check.policy_action, 'threshold_nm': check.threshold_nm,
        'issue': None if issue is None else {'code': issue.code, 'message': issue.message,
                                             'source': source_value(issue.source)},
        'pairs': tuple(_pair(pair) for pair in check.pairs),
        'operands': tuple(tuple(_shape(s) for s in pieces) for pieces in check.operands),
        'observations': tuple(item.to_value() for item in check.observations),
    })


def _issue(check: RuleCheck) -> AuditIssue | None:
    rule = check.rule
    if check.issue is not None:
        return AuditIssue(check.issue.code, f'{rule.id}: {check.issue.message}', (check.issue.source,))
    if isinstance(rule, MissingRule):
        return AuditIssue('MissingRule', f'{rule.id} is absent from the bound catalog', (rule.source,))
    violations = [source for item in check.observations if item.status == 'violation' for source in item.sources]
    for pair in check.violations:
        violations.extend((pair.first.source, pair.second.source))
    if check.status == 'pass':
        if not check.policy_action and not violations and not any(o.status == 'violation' for o in check.observations):
            return None
        return AuditIssue('InconsistentRuleResult', f'{rule.id}: reported pass conflicts with its evidence or policy',
                          tuple(dict.fromkeys((rule.source, *violations))))
    return AuditIssue('RuleViolation' if check.status == 'violation' else 'RequiredRuleNotPassed',
                      f'{rule.id}: {check.status}', tuple(dict.fromkeys((rule.source, *violations))))


def _spacing_pair_issues(check: RuleCheck) -> Iterator[AuditIssue]:
    """Match nearest-piece witnesses to the bound drawn objects or effective regions."""
    rule = check.rule
    if rule.id not in (LI_SPACING, M1_SPACING):
        return

    members: dict[ShapeWitness, str] = {}
    objects: dict[str, ShapeWitness] = {}
    for pieces in check.operands:
        for piece in pieces:
            object_id = piece.region_id if rule.id == LI_SPACING else piece.record_id
            if object_id is None:
                yield AuditIssue('UnboundSpacingOperand', f'{rule.id}: {piece.record_id} has no effective region',
                                 (rule.source, piece.source))
                continue
            members[piece] = object_id
            objects.setdefault(object_id, piece)

    def issue(code: str, detail: str, a: ShapeWitness, b: ShapeWitness) -> AuditIssue:
        sources = (rule.source, a.source, b.source, *(cut.source for cut in (*a.cuts, *b.cuts)))
        return AuditIssue(code, f'{rule.id}: {detail}', tuple(dict.fromkeys(sources)))

    counts: Counter[tuple[str, str]] = Counter()
    for pair in check.pairs:
        a, b = pair.first, pair.second
        left, right = members.get(a), members.get(b)
        if left is None or right is None or left == right:
            yield issue('UnexpectedSpacingPair',
                        f'{a.region_id or a.record_id}, {b.region_id or b.record_id} are not a bound distinct pair', a, b)
            continue
        key = (left, right) if left < right else (right, left)
        counts[key] += 1
        if counts[key] == 2:
            yield issue('DuplicateSpacingPair', f'repeated pair {key[0]}, {key[1]}', a, b)

    # Every counted key is a distinct unordered pair of bound objects. Enumerate
    # the expected keys only when the count proves some measurements are missing.
    n = len(objects)
    if len(counts) < n * (n - 1) // 2:
        for left, right in combinations(sorted(objects), 2):
            if (left, right) not in counts:
                yield issue('MissingSpacingPair', f'missing pair {left}, {right}', objects[left], objects[right])


def _external_audit_issue(item: FrozenMap) -> AuditIssue:
    return AuditIssue(text(item['code']), text(item['message']), (ref_from_location(mapping(item['source'])),))


def _exact_num(value: object) -> Fraction | None:
    if type(value) is int:
        return Fraction(value)
    if type(value) is Fraction:
        return value
    return None


def _exact_quad(value: object) -> tuple[Fraction, Fraction, Fraction, Fraction] | None:
    if type(value) is not tuple or len(value) != 4:
        return None
    n0, n1, n2, n3 = (_exact_num(v) for v in value)
    if n0 is None or n1 is None or n2 is None or n3 is None:
        return None
    return n0, n1, n2, n3


def _valid_box(box: tuple[Fraction, Fraction, Fraction, Fraction] | None) -> bool:
    return box is not None and box[0] < box[2] and box[1] < box[3]


def _matches_tap_enclosure_obs(
    obs: Observation,
    *,
    tap_id: str,
    req_side: str | None,
    side_candidates: dict[str, str],
    rule_threshold: int,
    rule_param_src: SourceRef,
    item_source: SourceRef,
    expected_status: str = 'violation',
    expected_margins: tuple[Fraction, Fraction, Fraction, Fraction] | None = None,
    expected_tap_layer: str | None = None,
    expected_tap_bbox: object = None,
    expected_cond_bbox_by_id: dict[str, object] | None = None,
    expected_cond_src_by_id: dict[str, SourceRef] | None = None,
    expected_pair_src: SourceRef | None = None,
    expected_op_src: SourceRef | None = None,
) -> bool:
    if obs.kind != 'external_enclosure' or obs.status != expected_status:
        return False
    facts = obs.facts
    side = facts.get('side')
    if type(side) is not str or side not in ('body', 'rail'):
        return False
    if req_side is not None and side != req_side:
        return False
    cand_id = side_candidates[side]
    if obs.object_ids != (tap_id, cand_id) or facts.get('candidate_ids') != (cand_id,):
        return False
    conn_layer = facts.get('connector_layer')
    if type(conn_layer) is not str or conn_layer not in ('BTAP_N', 'BTAP_P'):
        return False
    if expected_tap_layer is not None and conn_layer != expected_tap_layer:
        return False
    exp_side_layer = 'M1' if side == 'rail' else ('BODY_N' if conn_layer == 'BTAP_N' else 'BODY_P')
    if facts.get('side_layer') != exp_side_layer:
        return False
    obs_th = facts.get('threshold_nm')
    if type(obs_th) is not int or obs_th != rule_threshold:
        return False
    margins = _exact_quad(facts.get('margins_nm'))
    if margins is None:
        return False
    if expected_status == 'violation' and min(margins) >= rule_threshold:
        return False
    if expected_status == 'pass' and min(margins) < rule_threshold:
        return False
    if expected_margins is not None and margins != expected_margins:
        return False
    conn_box = _exact_quad(facts.get('connector_bbox_nm'))
    cond_box = _exact_quad(facts.get('conductor_bbox_nm'))
    if not _valid_box(conn_box) or not _valid_box(cond_box):
        return False
    assert conn_box is not None and cond_box is not None
    geom_margins = (
        conn_box[0] - cond_box[0],
        conn_box[1] - cond_box[1],
        cond_box[2] - conn_box[2],
        cond_box[3] - conn_box[3],
    )
    if margins != geom_margins:
        return False
    if expected_tap_bbox is not None and facts.get('connector_bbox_nm') != expected_tap_bbox:
        return False
    if expected_cond_bbox_by_id is not None and facts.get('conductor_bbox_nm') != expected_cond_bbox_by_id.get(cand_id):
        return False
    if len(obs.sources) != 5 or len(set(obs.sources)) != 5:
        return False
    tap_src, cond_src, pair_src, param_src, op_src = obs.sources
    if tap_src != item_source:
        return False
    if expected_cond_src_by_id is not None:
        if cond_src != expected_cond_src_by_id.get(cand_id):
            return False
    elif (cond_src.uri != item_source.uri or cond_src.sha256 != item_source.sha256
          or cond_src.field is None or not cond_src.field.startswith('/shapes/')
          or cond_src.field == item_source.field):
        return False
    if expected_pair_src is not None:
        if pair_src != expected_pair_src:
            return False
    elif pair_src.sha256 is None or pair_src.field is None or not pair_src.field.endswith('/electrical_connects'):
        return False
    if param_src != rule_param_src:
        return False
    if expected_op_src is not None:
        if op_src != expected_op_src:
            return False
    elif op_src.sha256 is None or op_src.field != '/operators/body_context~12':
        return False
    return True


def _expected_net_query_sources(annotation_state: FrozenMap, evidence_refs: object) -> tuple[SourceRef, ...]:
    ann_evidence_map = mapping(annotation_state['evidence'])
    sources: list[SourceRef] = []
    for ref_item in sequence(evidence_refs):
        ev_key = text(mapping(ref_item)['sha256'])
        record = mapping(mapping(ann_evidence_map[ev_key])['record'])
        retained = mapping(record['field_sources'])
        for field_name in ('bbox_nm', 'schematic_name'):
            for location in sequence(mapping(retained[field_name])['sources']):
                sources.append(ref_from_location(mapping(location)))
    return tuple(dict.fromkeys(sources))


def _drawn_connector_pair_sources(
    drawn: EvidenceRecord,
) -> dict[str, tuple[FrozenMap, SourceRef, SourceRef]]:
    if type(drawn) is not EvidenceRecord or drawn.kind != 'drawn' or len(drawn.sources) != 1:
        raise ValueError('expected single-source drawn owner')
    drawn_src = drawn.sources[0]
    result: dict[str, tuple[FrozenMap, SourceRef, SourceRef]] = {}
    for idx, raw_row in enumerate(sequence(drawn.payload['layers'])):
        row = mapping(raw_row)
        if row.get('enclosure_rule') != CONTACT_ENCLOSURE:
            continue
        name = text(row['name'])
        if name in result:
            raise ValueError(f'duplicate drawn connector layer: {name}')
        policy_src = SourceRef(drawn_src.uri, drawn_src.sha256, field=f'/layers/{idx}')
        pair_src = replace(policy_src, field=f'/layers/{idx}/electrical_connects')
        result[name] = (row, policy_src, pair_src)
    return result


def _enclosure_drawn_source_issues(
    check: RuleCheck,
    drawn: EvidenceRecord,
    snapshot_state: FrozenMap | None = None,
) -> Iterator[AuditIssue]:
    if check.rule.id != CONTACT_ENCLOSURE or check.issue is not None or not isinstance(check.rule, RuleRecord):
        return
    try:
        drawn_pairs = _drawn_connector_pair_sources(drawn)
        layers_map = None if snapshot_state is None else mapping(snapshot_state['layers'])
    except (KeyError, ValueError, TypeError):
        yield AuditIssue(
            'InconsistentRuleResult',
            f'{CONTACT_ENCLOSURE}: invalid bound drawn owner for connector source audit',
            (check.rule.source,),
        )
        return
    for obs in check.observations:
        if obs.kind not in ('local_enclosure', 'external_enclosure'):
            continue
        conn_layer = obs.facts.get('connector_layer')
        if type(conn_layer) is not str or conn_layer not in drawn_pairs:
            yield AuditIssue(
                'InconsistentRuleResult',
                f'{CONTACT_ENCLOSURE}: observation connector layer {conn_layer!r} is absent from bound drawn owner',
                tuple(dict.fromkeys((check.rule.source, *obs.sources))),
            )
            continue
        exp_decl, exp_policy_src, exp_pair_src = drawn_pairs[conn_layer]
        pair_mismatch = len(obs.sources) < 3 or obs.sources[2] != exp_pair_src
        layer_mismatch = False
        if layers_map is not None:
            try:
                policy_map = mapping(mapping(layers_map[conn_layer])['policy'])
                if (mapping(policy_map['declaration']) != exp_decl
                        or ref_from_location(mapping(policy_map['source'])) != exp_policy_src):
                    layer_mismatch = True
            except (KeyError, ValueError, TypeError):
                layer_mismatch = True
        if pair_mismatch or layer_mismatch:
            yield AuditIssue(
                'InconsistentRuleResult',
                f'{CONTACT_ENCLOSURE}: connector {conn_layer} source disagrees with bound drawn owner',
                tuple(dict.fromkeys((check.rule.source, exp_pair_src, *obs.sources))),
            )


def _matches_rule_evidence(
    item: FrozenMap,
    check: RuleCheck,
    body_state: FrozenMap | None = None,
    snapshot_state: FrozenMap | None = None,
    drawn: EvidenceRecord | None = None,
) -> bool:
    try:
        if snapshot_state is not None:
            snap_body = mapping(snapshot_state['body'])
            if body_state is not None and body_state != snap_body:
                return False
            body_state = snap_body

        check_kind = text(item['check'])
        item_source = ref_from_location(mapping(item['source']))
        if check_kind == 'external_rail_claim':
            if (check.rule.id != BODY or check.status != 'violation'
                    or check.issue is not None or not isinstance(check.rule, RuleRecord)):
                return False
            dev_ids = tuple(text(v) for v in sequence(item['device_ids']))
            path_objs = tuple(text(v) for v in sequence(item['path_objects']))
            if len(dev_ids) != 1 or len(path_objs) != 5:
                return False
            expected_ids = (*dev_ids, *path_objs)
            path_row: FrozenMap | None = None
            expected_assoc_src: SourceRef | None = None
            expected_ext_srcs: tuple[SourceRef, SourceRef, SourceRef] | None = None
            expected_gds_origin: SourceRef | None = None
            expected_t04_sources: tuple[SourceRef, ...] | None = None
            if body_state is not None:
                path_row = next(
                    (mapping(p) for p in sequence(body_state['paths'])
                     if text(mapping(mapping(p)['device_id'])['name']) == dev_ids[0]),
                    None,
                )
                if path_row is None:
                    return False
                if (
                    text(path_row['local_body_record_id']),
                    text(path_row['external_body_id']),
                    text(path_row['tap_id']),
                    text(path_row['external_rail_id']),
                    text(path_row['rail_record_id']),
                ) != path_objs:
                    return False
                expected_assoc_src = ref_from_location(mapping(path_row['association_source']))
                if item_source != replace(expected_assoc_src, field=f'{expected_assoc_src.field}/expected_semantic_rail'):
                    return False
                evidence = mapping(mapping(body_state['binding'])['body_evidence'])
                ev_sources = sequence(evidence['sources'])
                ext_origin = ref_from_location(mapping(ev_sources[0]))
                expected_gds_origin = ref_from_location(mapping(ev_sources[1]))
                shape_src_by_id = {
                    text(mapping(raw_shape)['id']): replace(ext_origin, field=f'/shapes/{idx}')
                    for idx, raw_shape in enumerate(sequence(mapping(evidence['payload'])['shapes']))
                }
                if any(ext_id not in shape_src_by_id for ext_id in path_objs[1:4]):
                    return False
                expected_ext_srcs = (
                    shape_src_by_id[path_objs[1]],
                    shape_src_by_id[path_objs[2]],
                    shape_src_by_id[path_objs[3]],
                )
                if snapshot_state is not None:
                    records_map = mapping(mapping(snapshot_state['geometry'])['records'])
                    local_body_src = ref_from_location(mapping(mapping(records_map[path_objs[0]])['source']))
                    local_rail_src = ref_from_location(mapping(mapping(records_map[path_objs[4]])['source']))
                    net_srcs = _expected_net_query_sources(
                        mapping(snapshot_state['annotation']), path_row['evidence_refs']
                    )
                    if not net_srcs:
                        return False
                    expected_t04_sources = tuple(dict.fromkeys((
                        expected_assoc_src,
                        local_body_src,
                        local_rail_src,
                        *expected_ext_srcs,
                        *net_srcs,
                    )))
            for obs in check.observations:
                if obs.kind != 'body_to_rail' or obs.status != 'violation' or obs.object_ids != expected_ids:
                    continue
                claim = obs.facts.get('claim')
                obs_nets = obs.facts.get('observed_nets')
                rail_comp = obs.facts.get('rail_component')
                be_len = _exact_num(obs.facts.get('body_edge_length_nm'))
                re_len = _exact_num(obs.facts.get('rail_edge_length_nm'))
                if (type(claim) is not str or not claim
                        or type(obs_nets) is not tuple or len(obs_nets) != 1
                        or type(obs_nets[0]) is not str or not obs_nets[0]
                        or obs_nets == (claim,)
                        or type(rail_comp) is not str or len(rail_comp) != 64
                        or be_len is None or be_len <= 0
                        or re_len is None or re_len <= 0
                        or obs.facts.get('body_candidates') != (path_objs[1],)
                        or obs.facts.get('rail_candidates') != (path_objs[4],)):
                    continue
                if len(obs.sources) < 7 or len(set(obs.sources)) != len(obs.sources):
                    continue
                if expected_t04_sources is not None:
                    if obs.sources != expected_t04_sources:
                        continue
                else:
                    assoc_src = obs.sources[0]
                    if (assoc_src.uri != item_source.uri or assoc_src.sha256 != item_source.sha256
                            or item_source.field != f'{assoc_src.field}/expected_semantic_rail'
                            or obs.sources[1] == obs.sources[2]
                            or obs.sources[1].record_index is None or obs.sources[1].byte_offset is None
                            or obs.sources[1].sha256 is None
                            or obs.sources[2].record_index is None or obs.sources[2].byte_offset is None
                            or obs.sources[2].sha256 is None
                            or not all(s.uri == item_source.uri and s.sha256 == item_source.sha256
                                       and s.field is not None and s.field.startswith('/shapes/')
                                       for s in obs.sources[3:6])
                            or len(set(obs.sources[3:6])) != 3
                            or not all(s.sha256 is not None and s.uri != item_source.uri for s in obs.sources[6:])):
                        continue
                    if expected_assoc_src is not None and expected_ext_srcs is not None and expected_gds_origin is not None:
                        if (assoc_src != expected_assoc_src
                                or obs.sources[3:6] != expected_ext_srcs
                                or obs.sources[1].uri != expected_gds_origin.uri
                                or obs.sources[1].sha256 != expected_gds_origin.sha256
                                or obs.sources[2].uri != expected_gds_origin.uri
                                or obs.sources[2].sha256 != expected_gds_origin.sha256):
                            continue
                if path_row is not None:
                    exp_obs_nets = tuple(text(mapping(n)['name']) for n in sequence(path_row['observed_net_ids']))
                    exp_rail_comp = text(mapping(path_row['rail_component_ref'])['sha256'])
                    if (claim != path_row['context_claim'] or obs_nets != exp_obs_nets
                            or rail_comp != exp_rail_comp
                            or be_len != _exact_num(path_row['body_edge_length_nm'])
                            or re_len != _exact_num(path_row['rail_edge_length_nm'])):
                        continue
                return True
            return False

        if check_kind == 'external_tap_enclosure':
            if (check.rule.id != CONTACT_ENCLOSURE or check.status != 'violation'
                    or check.issue is not None or not isinstance(check.rule, RuleRecord)):
                return False
            rule_threshold = integer(mapping(check.rule.declaration['parameters'])['enclosure_nm'])
            if rule_threshold <= 0 or (check.threshold_nm is not None and check.threshold_nm != rule_threshold):
                return False
            tap_id = text(item['tap_id'])
            item_objs = tuple(text(v) for v in sequence(item['object_ids']))
            if len(item_objs) != 3 or item_objs[0] != tap_id:
                return False
            side_candidates = {'body': item_objs[1], 'rail': item_objs[2]}
            rule_param_src = check.rule.location('parameters/enclosure_nm')
            if body_state is not None:
                tap_row = next(
                    (mapping(r) for r in sequence(body_state['tap_audits']) if text(mapping(r)['tap_id']) == tap_id),
                    None,
                )
                if tap_row is None or tap_row['threshold_nm'] != rule_threshold:
                    return False
                body_binding = mapping(body_state['binding'])
                evidence = mapping(body_binding['body_evidence'])
                ext_origin = ref_from_location(mapping(sequence(evidence['sources'])[0]))
                phys_origin = ref_from_location(mapping(sequence(mapping(body_binding['physical'])['sources'])[0]))
                expected_op_src = replace(phys_origin, field='/operators/body_context~12')
                shape_bbox_by_id: dict[str, object] = {}
                tap_shape_src_by_id: dict[str, SourceRef] = {}
                for idx, raw_shape in enumerate(sequence(mapping(evidence['payload'])['shapes'])):
                    s_map = mapping(raw_shape)
                    s_id = text(s_map['id'])
                    shape_bbox_by_id[s_id] = s_map['bbox']
                    tap_shape_src_by_id[s_id] = replace(ext_origin, field=f'/shapes/{idx}')
                if tap_shape_src_by_id.get(tap_id) != item_source:
                    return False
                tap_layer = text(tap_row['layer'])
                expected_body_layer = 'BODY_N' if tap_layer == 'BTAP_N' else 'BODY_P'
                expected_pair_src: SourceRef | None = None
                if drawn is not None:
                    drawn_pairs = _drawn_connector_pair_sources(drawn)
                    if tap_layer not in drawn_pairs:
                        return False
                    exp_decl, exp_policy_src, expected_pair_src = drawn_pairs[tap_layer]
                    if (exp_decl.get('role') != 'body_contact'
                            or sequence(exp_decl['electrical_connects']) != (expected_body_layer, 'M1')):
                        return False
                    if snapshot_state is not None:
                        layer_entry = mapping(mapping(snapshot_state['layers'])[tap_layer])
                        policy_map = mapping(layer_entry['policy'])
                        if (mapping(policy_map['declaration']) != exp_decl
                                or ref_from_location(mapping(policy_map['source'])) != exp_policy_src):
                            return False
                elif snapshot_state is not None:
                    layer_entry = mapping(mapping(snapshot_state['layers'])[tap_layer])
                    policy_map = mapping(layer_entry['policy'])
                    decl_map = mapping(policy_map['declaration'])
                    if (decl_map.get('enclosure_rule') != CONTACT_ENCLOSURE
                            or decl_map.get('role') != 'body_contact'
                            or sequence(decl_map['electrical_connects']) != (expected_body_layer, 'M1')):
                        return False
                    policy_src = ref_from_location(mapping(policy_map['source']))
                    expected_pair_src = replace(policy_src, field=f'{policy_src.field}/electrical_connects')
                side_quads: dict[str, tuple[Fraction, Fraction, Fraction, Fraction]] = {}
                violating_sides: list[tuple[str, tuple[Fraction, Fraction, Fraction, Fraction]]] = []
                for s in ('body', 'rail'):
                    side_q = _exact_quad(tap_row[f'{s}_margins_nm'])
                    if side_q is None:
                        return False
                    side_quads[s] = side_q
                    if min(side_q) < rule_threshold:
                        violating_sides.append((s, side_q))
                if not violating_sides:
                    return False
                tap_obs_rows = tuple(
                    obs for obs in check.observations
                    if obs.kind == 'external_enclosure' and bool(obs.object_ids) and obs.object_ids[0] == tap_id
                )
                for obs in tap_obs_rows:
                    side_val = obs.facts.get('side')
                    if type(side_val) is not str or side_val not in ('body', 'rail'):
                        return False
                    exp_q = side_quads[side_val]
                    exp_status = 'violation' if min(exp_q) < rule_threshold else 'pass'
                    if not _matches_tap_enclosure_obs(
                        obs,
                        tap_id=tap_id,
                        req_side=side_val,
                        side_candidates=side_candidates,
                        rule_threshold=rule_threshold,
                        rule_param_src=rule_param_src,
                        item_source=item_source,
                        expected_status=exp_status,
                        expected_margins=exp_q,
                        expected_tap_layer=tap_layer,
                        expected_tap_bbox=shape_bbox_by_id.get(tap_id),
                        expected_cond_bbox_by_id=shape_bbox_by_id,
                        expected_cond_src_by_id=tap_shape_src_by_id,
                        expected_pair_src=expected_pair_src,
                        expected_op_src=expected_op_src,
                    ):
                        return False
                return all(
                    any(
                        _matches_tap_enclosure_obs(
                            obs,
                            tap_id=tap_id,
                            req_side=req_s,
                            side_candidates=side_candidates,
                            rule_threshold=rule_threshold,
                            rule_param_src=rule_param_src,
                            item_source=item_source,
                            expected_status='violation',
                            expected_margins=exp_q,
                            expected_tap_layer=tap_layer,
                            expected_tap_bbox=shape_bbox_by_id.get(tap_id),
                            expected_cond_bbox_by_id=shape_bbox_by_id,
                            expected_cond_src_by_id=tap_shape_src_by_id,
                            expected_pair_src=expected_pair_src,
                            expected_op_src=expected_op_src,
                        )
                        for obs in tap_obs_rows
                    )
                    for req_s, exp_q in violating_sides
                )
            return any(
                _matches_tap_enclosure_obs(
                    obs,
                    tap_id=tap_id,
                    req_side=None,
                    side_candidates=side_candidates,
                    rule_threshold=rule_threshold,
                    rule_param_src=rule_param_src,
                    item_source=item_source,
                )
                for obs in check.observations
            )

        if check_kind == 'external_tap_unique_match':
            tap_id = text(item['tap_id'])
            return (
                check.rule.id == CONTACT_ENCLOSURE and check.status == 'indeterminate'
                and check.policy_action == 'indeterminate_then_reject'
                and check.issue is not None and check.issue.code == 'UnconfirmedConnectorMatch'
                and check.issue.source == item_source
                and tap_id in check.issue.message
            )
    except (KeyError, ValueError, TypeError):
        return False
    return False


def freeze_rule_audit(binding: AuditBinding, report: RuleReport, *,
                      external_body_issues: tuple[FrozenMap, ...] = (),
                      body_state: FrozenMap | None = None,
                      snapshot_state: FrozenMap | None = None,
                      drawn: EvidenceRecord | None = None) -> RuleAudit:
    validated_external: tuple[FrozenMap, ...] = ()
    if external_body_issues:
        validated_external = validate_external_body_issues_structure(
            FrozenMap({'external_body_issues': FrozenMap({
                'schema_version': EXTERNAL_BODY_ISSUES_VERSION,
                'items': external_body_issues,
            })})
        )
    matched_by_check: dict[int, list[int]] = {idx: [] for idx in range(len(report.checks))}
    matched_ordinals: set[int] = set()
    for check_idx, check in enumerate(report.checks):
        for ordinal, ext_item in enumerate(validated_external):
            if ordinal not in matched_ordinals and _matches_rule_evidence(
                ext_item, check, body_state=body_state, snapshot_state=snapshot_state, drawn=drawn
            ):
                matched_by_check[check_idx].append(ordinal)
                matched_ordinals.add(ordinal)

    counts = Counter(check.rule.id for check in report.checks)
    issues: list[AuditIssue] = []
    catalog = replace(report.catalog.source, field='/rules')
    declarations = {rule.id: rule for rule in report.catalog.rules}
    for check_idx, check in enumerate(report.checks):
        ordered_causes = order_external_body_issues(validated_external, tuple(matched_by_check[check_idx]))
        issues.extend(_external_audit_issue(entry) for entry in ordered_causes)
        issue = _issue(check)
        if issue is not None:
            issues.append(issue)
        issues.extend(_spacing_pair_issues(check))
        if drawn is not None:
            issues.extend(_enclosure_drawn_source_issues(check, drawn, snapshot_state=snapshot_state))
        rule = check.rule
        expected = declarations.get(rule.id, MissingRule(rule.id, catalog))
        if rule != expected:
            issues.append(AuditIssue('RuleDeclarationMismatch', f'{rule.id}: row differs from its catalog declaration',
                                     (rule.source, expected.source)))
        if rule.id not in REQUIRED_M1_RULES:
            issues.append(AuditIssue('UnexpectedRuleResult', f'{rule.id} is outside the bound M1 rule package',
                                     (rule.source,)))
    for rule_id in REQUIRED_M1_RULES:
        if counts[rule_id] != 1:
            issues.append(AuditIssue('IncompleteRuleReport', f'{rule_id}: expected one result, found {counts[rule_id]}',
                                     (catalog,)))
    unmatched = tuple(ordinal for ordinal in range(len(validated_external)) if ordinal not in matched_ordinals)
    if unmatched:
        ordered_unmatched = order_external_body_issues(validated_external, unmatched)
        issues.extend(_external_audit_issue(entry) for entry in ordered_unmatched)
        unmatched_sources = tuple(ref_from_location(mapping(entry['source'])) for entry in ordered_unmatched)
        issues.append(AuditIssue(
            'InconsistentExternalBodyAudit',
            'rule report lacks corresponding evidence for snapshot external body diagnostics',
            tuple(dict.fromkeys((
                SourceRef(binding.snapshot_ref.id, binding.snapshot_ref.digest, field='/checks/external_body_issues'),
                *unmatched_sources,
            ))),
        ))
    return RuleAudit(binding, tuple(_row(check) for check in report.checks), tuple(issues))
