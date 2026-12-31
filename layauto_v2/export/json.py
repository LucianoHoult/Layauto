"""Versioned JSON artifact of the checked snapshot and its closing run."""
from __future__ import annotations

import json
from decimal import Decimal
from fractions import Fraction

from layauto_v2.domain.artifacts import ExportError, ref_value
from layauto_v2.domain.codec import FrozenMap
from layauto_v2.domain.geometry import mapping, sequence, text
from layauto_v2.domain.policy import LIFECYCLE
from layauto_v2.domain.publication import BaselineSnapshot, ContentRef, Stage5RunRecord

from .facts import at


def _json_value(value: object) -> object:
    # FrozenMap already enforces string keys. Preserve field names, including
    # record identities, and the order of the snapshot's sequence values.
    if isinstance(value, FrozenMap):
        return dict(value.items())
    if isinstance(value, Fraction):
        # Snapshot track centres can have more digits than CPython's int->str
        # limit. Conversion from an integer to Decimal is exact at any precision.
        return {'numerator': str(Decimal(value.numerator)),
                'denominator': str(Decimal(value.denominator))}
    if isinstance(value, bytes):
        return {'$bytes': value.hex()}
    raise TypeError(f'unsupported layout JSON value {type(value).__name__}')


def _required_map(value: object, path: str, fields: tuple[str, ...]) -> FrozenMap:
    if not isinstance(value, FrozenMap):
        raise ExportError('MissingLayoutFact', path, 'expected a frozen record')
    for field in fields:
        if value.get(field) is None:
            raise ExportError('MissingLayoutFact', f'{path}/{field}', 'required layout fact is missing')
    return value


def _check_fragments(state: FrozenMap) -> None:
    geometry = mapping(state['geometry'])
    tables = {}
    for name in ('records', 'regions', 'pieces'):
        with at('/state/geometry/' + name):
            tables[name] = frozenset(mapping(geometry[name]))
    for i, item in enumerate(sequence(state['occupancy'])):
        path = f'/state/occupancy/{i}'
        fragment = _required_map(item, path, ('layer', 'view', 'indices', 'rect', 'record_id'))
        if fragment['view'] not in ('drawn', 'effective'):
            raise ExportError('InvalidLayoutFact', path + '/view', 'unknown occupancy view')
        for field, table in (('record_id', 'records'), ('region_id', 'regions'), ('piece_id', 'pieces')):
            with at(path):
                value = fragment[field]
            with at(f'{path}/{field}'):
                if value is None and field != 'record_id' and fragment['view'] == 'drawn':
                    continue
                if text(value) not in tables[table]:
                    raise ValueError(f'no matching geometry {table} entry')


def _check_state(state: FrozenMap) -> None:
    # BaselineSnapshot owns the top-level schema. Check the nested owners this
    # format promises readers, including empty collections for available layers.
    sections = {
        'geometry': ('top', 'units', 'records', 'effective_by_record', 'regions', 'pieces'),
        'coordinates': ('model_id', 'unit_id', 'tech_bundle', 'tech_owners', 'origin_nm', 'axes'),
        'checks': ('comparator', 'frame_rule', 'lifecycle_operator'),
        'annotation': ('validity', 'scope', 'binding_id', 'rules_source', 'unknown_conductor_policy',
                       'targets', 'fragments', 'evidence', 'matches', 'coverage', 'classifications',
                       'components', 'issues'),
        'connectivity': ('scope', 'binding_id', 'operators', 'nodes', 'edges', 'components', 'enclosure'),
        'body': ('binding', 'paths', 'local_graph_union', 'production_matched_body_evidence', 'lvs_status'),
    }
    for name, fields in sections.items():
        _required_map(state[name], f'/state/{name}', fields)
    layers = _required_map(state['layers'], '/state/layers', ())
    for name, layer in layers.items():
        path = f'/state/layers/{name}'
        row = _required_map(layer, path, ('policy', 'projection', 'availability', 'drawn_reconstructed',
                                          'effective_reconstructed'))
        policy = _required_map(row['policy'], path + '/policy', ('declaration',))
        _required_map(policy['declaration'], path + '/policy/declaration', ('lifecycle',))
    for name in ('occupancy', 'terminals', 'body_sources'):
        if not isinstance(state[name], tuple):
            raise ExportError('MissingLayoutFact', f'/state/{name}', 'expected a frozen sequence')
    _check_fragments(state)
    if not isinstance(state['channels'], FrozenMap) or not state['channels']:
        raise ExportError('MissingLayoutFact', '/state/channels', 'expected channel observations')
    if not isinstance(state['semantic_assurance'], str) or not state['semantic_assurance']:
        raise ExportError('MissingLayoutFact', '/state/semantic_assurance', 'expected a semantic assurance')


def encode_layout(snapshot: BaselineSnapshot, record: Stage5RunRecord, closure_ref: ContentRef,
                  run_record_ref: ContentRef, lifecycle_check: FrozenMap) -> bytes:
    """Serialize every frozen state owner; keep externally supported body paths in their scope."""
    _check_state(snapshot.state)
    _required_map(lifecycle_check, '/lifecycle', ('id', 'status', 'source', 'observations'))
    is_lifecycle = lifecycle_check['id'] == LIFECYCLE
    if not is_lifecycle:
        from layauto_v2.domain.tech_roles import rule_evaluator_family
        decl = lifecycle_check.get('declaration')
        if isinstance(decl, FrozenMap) and rule_evaluator_family(decl.get('exact_evaluator_ref')) == 'no_change_lifecycle':
            is_lifecycle = True
        elif 'evaluator_ref' in lifecycle_check and rule_evaluator_family(str(lifecycle_check['evaluator_ref'])) == 'no_change_lifecycle':
            is_lifecycle = True
    if not is_lifecycle or lifecycle_check['status'] != 'pass':
        raise ExportError('MissingLayoutFact', '/lifecycle', 'expected the passing bound lifecycle check')
    linkage = {
        'run_id': record.run_id,
        'snapshot_run_id': snapshot.run_id,
        'closure_ref': ref_value(closure_ref),
        'run_record_ref': ref_value(run_record_ref),
        'head_ref': ref_value(record.binding.head_ref),
        'context_ref': ref_value(record.binding.context_ref),
        'final_snapshot_ref': ref_value(record.final_snapshot_ref),
        'snapshot_checkpoint_ref': ref_value(snapshot.checkpoint_ref),
        'ordered_commit_ids': [ref_value(ref) for ref in record.ordered_commit_ids],
        'rule_ref': ref_value(record.rule_ref) if record.rule_ref is not None else None,
    }
    artifact = {'schema_version': 'layauto-layout-export/1', 'snapshot_schema': snapshot.schema_version,
                'version': snapshot.version, 'linkage': linkage, 'binding': snapshot.binding,
                'state': snapshot.state, 'lifecycle': lifecycle_check}
    return json.dumps(artifact, default=_json_value, ensure_ascii=False, sort_keys=True,
                      separators=(',', ':'), allow_nan=False).encode('utf-8')
