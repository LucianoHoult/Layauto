"""Build both Stage 6 report views from the same closed run and W029 check record."""
from __future__ import annotations

import json
from collections import Counter
from fractions import Fraction

from layauto_v2.closed_run import read_closed_ref
from layauto_v2.domain.codec import FrozenMap, rational
from layauto_v2.domain.geometry import integer, mapping, sequence, text
from layauto_v2.domain.publication import BaselineTarget, PlanningAudit, RuleAudit, StateHead, ToolRunResult
from layauto_v2.repository import PublicationRepository
from layauto_v2.validation.binding import ValidationInputs
from layauto_v2.validation.result import ValidationResult

from .markdown import render_markdown


def _rows(value: object) -> tuple[FrozenMap, ...]:
    return tuple(mapping(row) for row in sequence(value))


def _device_parameters(circuit: FrozenMap, cell: str) -> dict[str, FrozenMap]:
    selected, = (row for row in _rows(circuit['cells']) if mapping(row['id'])['name'] == cell)
    fins = {}
    for device in _rows(selected['devices']):
        parameter, = (row for row in _rows(device['parameters']) if row['axis'] == 'fins_per_finger')
        fins[text(mapping(device['id'])['name'])] = parameter
    return fins


def _fin_count(parameter: FrozenMap) -> int:
    exact = parameter['exact']
    if parameter['unit'] != 'count' or not isinstance(exact, Fraction) or exact.denominator != 1:
        raise ValueError('expected an integral fins_per_finger count')
    return exact.numerator


def _devices(ctx: ValidationInputs, target: BaselineTarget, planning: PlanningAudit,
             cell: str) -> list[dict[str, object]]:
    current = _device_parameters(mapping(ctx.snapshot.state['current']), cell)
    goals = _device_parameters(target.circuit, cell)
    references = {row['object_ids']: f'{ctx.record.planning_ref.id}#/observations/{i}'
                  for i, row in enumerate(planning.observations) if row['kind'] == 'parameter'}
    return [
        {'name': name, 'current_fin': _fin_count(param), 'target_fin': _fin_count(goals[name]),
         'current_source': param['source'], 'target_source': goals[name]['source'],
         'planning_observation_ref': references[(cell, name, 'fins_per_finger')]}
        for name, param in sorted(current.items())
    ]


def _exact(value: object) -> str:
    """Represent a frozen exact quantity, preserving its declared scale."""
    return str(value if isinstance(value, Fraction) else rational(value))


def _input_gds(ctx: ValidationInputs) -> dict[str, object]:
    geometry = mapping(ctx.snapshot.state['geometry'])
    records = mapping(geometry['records'])
    boxes = [sequence(mapping(mapping(row)['preservation'])['bbox']) for row in records.values()]
    bounds = [min(integer(box[0]) for box in boxes), min(integer(box[1]) for box in boxes),
              max(integer(box[2]) for box in boxes), max(integer(box[3]) for box in boxes)]
    # Every rectangle retains its actual source GDS reference.
    sources = {(text(source['uri']), text(source['sha256']))
               for row in records.values() for source in (mapping(mapping(row)['source']),)}
    (uri, checksum), = sources
    units = mapping(geometry['units'])
    metres = mapping(mapping(units['encoded'])['metres_per_tick'])
    return {
        'bbox_source_ticks': bounds, 'record_count': len(boxes),
        'source': {'uri': uri, 'sha256': checksum},
        'geometry_ref': ctx.record.final_snapshot_ref.id + '#/state/geometry',
        'nominal_tick_metres': _exact(mapping(units['contract'])['nominal_tick_m']),
        'encoded_tick_metres': _exact(metres['exact']), 'units_byte_offset': metres['byte_offset'],
        'units_source': units['source'],
    }


def _annotation(annotation: FrozenMap) -> dict[str, object]:
    classes = _rows(annotation['classifications'])
    fragments = tuple(mapping(value) for value in mapping(annotation['fragments']).values())
    by_layer = [
        {'layer': row['layer'], 'unit': row['unit'], 'covered_area': _exact(row['covered_area']),
         'uncovered_area': _exact(row['uncovered_area']), 'conflict_area': _exact(row['conflict_area']),
         'component_conflict_area': _exact(row['component_conflict_area'])}
        for row in _rows(annotation['coverage'])
    ]
    markers = [
        {'layer': row['layer'], 'classification': row['classification'], 'record_id': mapping(row['record_id'])['sha256']}
        for row in classes if row['classification'] in ('marker', 'auxiliary')
    ]
    return {
        'scope': annotation['scope'], 'validity': annotation['validity'],
        'unknown_conductor_policy': annotation['unknown_conductor_policy'],
        'classification_counts': Counter(text(row['classification']) for row in classes),
        'fragment_status_counts': Counter(text(row['status']) for row in fragments),
        'fragment_validity_counts': Counter(text(row['validity']) for row in fragments),
        'unannotated': markers, 'by_layer': by_layer, 'issue_count': len(sequence(annotation['issues'])),
    }


def _coverage(ctx: ValidationInputs) -> dict[str, object]:
    state = ctx.snapshot.state
    graph = mapping(state['connectivity'])
    body = mapping(state['body'])
    context = mapping(mapping(mapping(body['binding'])['body_evidence'])['payload'])
    paths = [
        {'device': mapping(row['device_id'])['name'], 'local_body_id': row['local_body_id'],
         'external_body_id': row['external_body_id'], 'tap_id': row['tap_id'],
         'external_rail_id': row['external_rail_id'], 'context_claim': row['context_claim'],
         'chain_status': row['chain_status'], 'association_source': row['association_source']}
        for row in _rows(body['paths'])
    ]
    query = mapping(ctx.inputs['query'])
    return {
        'local_drawn': len(mapping(mapping(state['geometry'])['records'])),
        'local_connector_edges': len(mapping(graph['edges'])),
        'local_physical_components': len(mapping(graph['components'])),
        'net_regions': len(sequence(mapping(query['net_regions'])['records'])),
        'device_regions': len(sequence(mapping(query['device_regions'])['records'])),
        'annotation': _annotation(mapping(state['annotation'])),
        'body': {
            'external_shapes': len(sequence(context['shapes'])), 'context_associations': len(sequence(context['associations'])),
            'paths': paths, 'read_only': context['read_only'], 'exported': context['exported'],
            'local_graph_union': body['local_graph_union'], 'production_matched_body_evidence': body['production_matched_body_evidence'],
            'lvs_status': body['lvs_status'],
        },
        'sources': [ctx.record.final_snapshot_ref.id + '#/state/' + key
                    for key in ('geometry', 'connectivity', 'annotation', 'body')] + [ctx.checkpoint_ref.id + '#/ready_value/query'],
    }


def build_reports(repository: PublicationRepository, ctx: ValidationInputs, validation: ValidationResult,
                  validation_bytes: bytes, validation_sha256: str) -> tuple[bytes, bytes]:
    """Render one bound validation, including its original failure and complete check evidence."""
    record = ctx.record
    target = read_closed_ref(repository, record.binding.target_ref, BaselineTarget)
    planning = read_closed_ref(repository, record.planning_ref, PlanningAudit)
    if record.rule_ref is None:
        raise ValueError('no_change RunRecord lacks its whole-cell rule audit')
    rules = read_closed_ref(repository, record.rule_ref, RuleAudit)
    head = read_closed_ref(repository, record.binding.head_ref, StateHead)
    tool = read_closed_ref(repository, ctx.checkpoint.tool_ref, ToolRunResult)
    if planning.binding != record.binding or rules.binding != record.binding:
        raise ValueError('audit binding differs from the frozen RunRecord')
    cell = text(mapping(ctx.snapshot.state['geometry'])['top'])
    coordinates = mapping(ctx.snapshot.state['coordinates'])
    policies = mapping(ctx.inputs['policies'])
    policy = mapping(policies['validation_policy'])
    limitations = mapping(policies['limitations'])
    header = mapping(ctx.inputs['header'])
    tech_bundle = mapping(ctx.inputs['tech_bundle'])
    header_tool = mapping(header['tool'])
    provenance = {
        'classification': header['classification'],
        'assurance': header['assurance'],
        'header_tool': {
            'executed': header_tool['executed'],
            'name': header_tool['name'],
            'version': header_tool['version'],
        },
        'lvs_completion_status': header['lvs_completion_status'],
        'lvs_match_status': header['lvs_match_status'],
        'tech_profile_id': tech_bundle['profile_id'],
        'tech_classification': tech_bundle['classification'],
        'limitations_ref': header['limitations_ref'],
        'limitations_summary': {
            'tool_captured': limitations['tool_captured'],
            'real_tool_executed': limitations['real_tool_executed'],
            'no_product_acceptance_claim': limitations['no_product_acceptance_claim'],
        },
    }
    report = FrozenMap({
        'schema_version': 'layauto-run-report/1', 'cell': cell,
        'run': {
            'id': record.run_id, 'status': record.status, 'version': ctx.snapshot.version,
            'ordered_commit_ids': [ref.id for ref in record.ordered_commit_ids], 'run_record_ref': ctx.record_ref.id,
            'closure_ref': ctx.closure_ref.id, 'final_snapshot_ref': record.final_snapshot_ref.id,
            'initialization_event_ref': head.event_ref.id, 'head_ref': record.binding.head_ref.id,
            'context_ref': record.binding.context_ref.id, 'checkpoint_ref': ctx.checkpoint_ref.id,
            'snapshot_checkpoint_ref': ctx.snapshot.checkpoint_ref.id, 'target_ref': record.binding.target_ref.id,
            'planning_ref': record.planning_ref.id, 'rule_ref': record.rule_ref.id,
        },
        'inputs': {
            'mode': tool.mode, 'tool_name': tool.tool_name, 'tool_ref': ctx.checkpoint.tool_ref.id,
            'files': [{'uri': source.uri, 'sha256': source.sha256} for source in tool.sources],
            'config': ctx.inputs['config'], 'gds': _input_gds(ctx), 'tech_bundle': coordinates['tech_bundle'],
            'coordinate_model': coordinates['model_id'], 'coordinate_unit': coordinates['unit_id'],
            'command': None, 'command_note': 'The fixture reader acquired the inputs in process.',
            'provenance': provenance,
        },
        'devices': _devices(ctx, target, planning, cell),
        'planning': {
            'policy': 'whole_intent', 'capability': ctx.snapshot.binding['capability'],
            'differences': target.differences, 'observations': len(planning.observations),
            'candidate_selection': None, 'repair_requirements': [],
            'propagation': 'No candidate selected. No propagation or rollback recorded.',
        },
        'changes': {
            'ordered_commit_ids': [ref.id for ref in record.ordered_commit_ids],
            'committed': dict.fromkeys(('geometry', 'current_semantic', 'occupancy', 'annotation', 'connectivity'), 0),
            'derived': [], 'view_refresh': 'Baseline construction only. The ECO chain is empty.',
        },
        'rules': [{'id': row['id'], 'status': row['status'], 'source': row['source'],
                   'audit_ref': f'{record.rule_ref.id}#/checks/{i}'} for i, row in enumerate(rules.checks)],
        'coverage': _coverage(ctx), 'manifest': json.loads(ctx.manifest.to_bytes()),
        'validation': json.loads(validation_bytes), 'validation_sha256': validation_sha256,
        'check_counts': Counter(row.execution_status for row in validation.checks),
        'policy': policy, 'artifact_generation_time': None, 'terminal_publication': 'pending',
    })
    encoded = json.dumps(report, default=lambda obj: dict(mapping(obj)), sort_keys=True, indent=2,
                         ensure_ascii=False, allow_nan=False) + '\n'
    # The JSON encoder has already quoted literal backslashes. Encoding a lone
    # surrogate as a JSON Unicode escape preserves its value on readback.
    return render_markdown(report), encoded.encode('utf-8', errors='backslashreplace')
