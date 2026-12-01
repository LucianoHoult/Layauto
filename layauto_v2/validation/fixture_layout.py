"""Interpret W003's named witnesses alongside the layout actually read from disk."""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass

from layauto_v2.domain.codec import FrozenMap, Value, freeze_map
from layauto_v2.domain.geometry import Rect, integer, mapping, sequence, text
from layauto_v2.domain.regions import canonical_cover
from layauto_v2.domain.evidence import SourceFile

from .layout import read_layout

from .result import CheckProblem


def _rows(value: Value) -> tuple[FrozenMap, ...]:
    return tuple(mapping(row) for row in sequence(value))


def _rect(value: Value) -> Rect:
    x0, y0, x1, y1 = sequence(value)
    return Rect(integer(x0), integer(y0), integer(x1), integer(y1))


def _sha(value: Value) -> str:
    return text(mapping(value)['sha256'])


def _match(actual: object, expected: object, location: str, field: str) -> None:
    if actual != expected:
        raise CheckProblem('fail', location, f'{field}: expected {expected}, observed {actual}')


def read_sample(source: SourceFile) -> FrozenMap:
    """Locate unusable expectation fields at their fixture, before touching actual observations."""
    layout = source.uri == 'expected/layout.json'
    fields = (('geometry', 'id layer bbox'), ('occupancy_fragment_witnesses', 'id drawn_shape layer bbox component net'),
              ('connectivity/components', 'id regions')) if layout else (
              ('crossings', 'device count channel_bbox'), ('fragments', 'id layer bbox'),
              ('terminals', 'device role region component net'),
              ('components', 'id regions'))
    location = source.uri
    try:
        sample = freeze_map(read_layout(source))
        for name in ('cell', 'canonical_tick_nm' if layout else 'drawn_shape_count'):
            location = source.uri + '#/' + name
            if name == 'cell':
                text(sample[name])
            else:
                integer(sample[name])
        for path, columns in fields:
            value: Value = sample
            location = source.uri + '#'
            for key in path.split('/'):
                location += '/' + key
                value = mapping(value)[key]
            if not sequence(value):
                raise ValueError('empty witness list')
            for index, item in enumerate(sequence(value)):
                location = f'{source.uri}#/{path}/{index}'
                row = mapping(item)
                for key in columns.split():
                    location = f'{source.uri}#/{path}/{index}/{key}'
                    field = row[key]
                    if key in ('bbox', 'channel_bbox'):
                        _rect(field)
                    elif key == 'regions':
                        tuple(text(member) for member in sequence(field))
                    elif key == 'count':
                        integer(field)
                    else:
                        text(field)
        if not layout:
            components = {text(row['id']): sequence(row['regions']) for row in _rows(sample['components'])}
            for i, terminal in enumerate(_rows(sample['terminals'])):
                location = f'{source.uri}#/terminals/{i}/component'
                members = components.get(text(terminal['component']))
                if members is None:
                    raise ValueError('terminal references an undeclared component')
                location = f'{source.uri}#/terminals/{i}/region'
                if terminal['region'] not in members:
                    raise ValueError('terminal region is absent from its declared component')
        return sample
    except CheckProblem as exc:
        raise CheckProblem('error', exc.location, exc.reason) from exc
    except (KeyError, TypeError, ValueError) as exc:
        raise CheckProblem('error', location, f'invalid fixture expectation: {exc}') from exc


def read_named_shapes(source: SourceFile, cell: str) -> tuple[FrozenMap, ...]:
    """Read just the named drawn rectangles used to identify the oracle's graph members."""
    key = 'shapes' if source.uri == 'spec.json' else 'geometry'
    pointer = f'{source.uri}#/{key}'
    try:
        document = freeze_map(read_layout(source))
        rows = _rows(document[key])
        if not rows:
            raise ValueError('empty named geometry')
        for i, row in enumerate(rows):
            pointer = f'{source.uri}#/{key}/{i}'
            text(row['id'])
            text(row['layer'])
            _rect(row['bbox'])
        pointer = source.uri + '#/cell'
        if text(document['cell']) != cell:
            raise ValueError('shape names belong to a different cell')
        if source.uri == 'spec.json':
            pointer = source.uri + '#/tick_unit'
            if document['tick_unit'] != 'nm':
                raise ValueError('expected W003 shape coordinates in nm')
        else:
            pointer = source.uri + '#/canonical_tick_nm'
            if integer(document['canonical_tick_nm']) != 1:
                raise ValueError('expected W003 shape coordinates in nm')
        return rows
    except CheckProblem as exc:
        raise CheckProblem('error', exc.location, exc.reason) from exc
    except (KeyError, TypeError, ValueError) as exc:
        raise CheckProblem('error', pointer, f'invalid named fixture geometry: {exc}') from exc


@dataclass
class _NamedGraph:
    region_ids: dict[str, str]              # node id -> exported region id
    node_names: dict[str, str]                # node id -> fixture region name
    members: dict[str, tuple[str, ...]]  # component id -> exported node ids
    member_names: dict[str, tuple[str, ...]]
    component_names: dict[str, str]           # component id -> fixture component name


def _named_graph(state: FrozenMap, shapes: tuple[FrozenMap, ...],
                 components: tuple[FrozenMap, ...], uri: str) -> _NamedGraph:
    """Join by layer and exact rectangle, then by the complete multiset of member names."""
    names = {(text(row['layer']), _rect(row['bbox']).bounds): text(row['id']) for row in shapes}
    graph = mapping(state['connectivity'])
    geometry = mapping(state['geometry'])
    regions = mapping(geometry['regions'])
    records = mapping(geometry['records'])
    node_regions: dict[str, str] = {}
    node_names: dict[str, str] = {}
    for node_id, value in mapping(graph['nodes']).items():
        node = mapping(value)
        region_id = text(node['region_id'])
        region = mapping(regions[region_id])
        layer = text(mapping(records[text(region['owner_id'])])['layer'])
        location = uri + '#/state/connectivity/nodes/' + node_id
        _match(node['layer'], layer, location + '/layer', 'node and owning geometry layer')
        rects = sequence(region['rectangles'])
        name = names.get((layer, _rect(rects[0]).bounds)) if len(rects) == 1 else None
        if name is None:
            raise CheckProblem('fail', location, 'node geometry has no fixture counterpart',
                               evidence_refs=(uri + '#/state/geometry/regions/' + region_id,))
        node_names[node_id] = name
        node_regions[node_id] = region_id
    members = {key: tuple(text(n) for n in sequence(nodes))
               for key, nodes in mapping(graph['components']).items()}
    member_names = {key: tuple(sorted(node_names[n] for n in nodes)) for key, nodes in members.items()}
    by_members = {tuple(sorted(text(n) for n in sequence(row['regions']))): text(row['id'])
                  for row in components}
    _match(Counter(member_names.values()), Counter(by_members.keys()),
           uri + '#/state/connectivity/components', 'physical component membership')
    return _NamedGraph(node_regions, node_names, members, member_names,
                       {key: by_members[group] for key, group in member_names.items()})


def layout_witnesses(state: FrozenMap, sample: FrozenMap, uri: str) -> dict[str, object]:
    geometry = mapping(state['geometry'])
    shape_rows = _rows(sample['geometry'])
    names = {text(row['id']): row for row in shape_rows}
    expected = Counter((text(row['layer']), _rect(row['bbox']).bounds) for row in shape_rows)
    records = {key: mapping(row) for key, row in mapping(geometry['records']).items()}
    actual = Counter((text(row['layer']), _rect(row['rect']).bounds) for row in records.values())
    _match(geometry['top'], sample['cell'], uri + '#/state/geometry/top', 'cell')
    tick = mapping(mapping(geometry['units'])['contract'])['canonical_tick_nm']
    _match(tick, sample['canonical_tick_nm'], uri + '#/state/geometry/units', 'canonical tick in nm')
    if actual != expected:
        raise CheckProblem('fail', uri + '#/state/geometry/records',
                           f'layer and bounds multiplicities: missing {list((expected-actual).elements())}, '
                           f'unexpected {list((actual-expected).elements())}')

    regions = {key: mapping(row) for key, row in mapping(geometry['regions']).items()}
    fragments = _rows(state['occupancy'])
    witnesses: list[dict[str, object]] = []
    witness_regions = {}
    for index, row in enumerate(_rows(sample['occupancy_fragment_witnesses'])):
        name = text(row['id'])
        layer = text(row['layer'])
        drawn_shape = text(row['drawn_shape'])
        if drawn_shape not in names:
            raise CheckProblem('error', f'expected/layout.json#/occupancy_fragment_witnesses/{index}/drawn_shape',
                               f'{drawn_shape} is missing from the fixture geometry')
        owner_rect = _rect(names[drawn_shape]['bbox'])
        bbox = _rect(row['bbox'])
        # Witnesses describe whole effective portions. Reassemble the exported
        # grid pieces per owning region, preserving the source record identity.
        matches = []
        for region_id, region in regions.items():
            owner_id = text(region['owner_id'])
            owner = records[owner_id]
            if owner['layer'] != layer or _rect(owner['rect']) != owner_rect:
                continue
            pieces = tuple(_rect(f['rect']) for f in fragments if f['view'] == 'effective'
                           and f['region_id'] == region_id and f['record_id'] == owner_id and f['layer'] == layer)
            if (canonical_cover(pieces) == (bbox,) and sum(p.area for p in pieces) == bbox.area
                    and canonical_cover(tuple(_rect(r) for r in sequence(region['rectangles']))) == (bbox,)):
                matches.append(region_id)
        if len(matches) != 1:
            raise CheckProblem('fail', uri + '#/state/occupancy', f'{name}: expected one effective {layer} region '
                               f'covering {bbox.bounds}, found {len(matches)}',
                               evidence_refs=(f'expected/layout.json#/occupancy_fragment_witnesses/{index}',))
        witness_regions[matches[0]] = index, row
        witnesses.append({'id': name, 'region_id': matches[0], 'bounds': bbox.bounds, 'area': bbox.area})
    graph = _named_graph(state, shape_rows + _rows(sample['occupancy_fragment_witnesses']),
                         _rows(mapping(sample['connectivity'])['components']), uri)
    annotations = _rows(mapping(state['annotation'])['components'])
    nets = {_sha(row['component_ref']): tuple(text(n['name']) for n in _rows(row['observed_net_ids']))
            for row in annotations}
    for region_id, (index, row) in witness_regions.items():
        owners = [c for c, nodes in graph.members.items() if any(graph.region_ids[n] == region_id for n in nodes)]
        if len(owners) != 1:
            raise CheckProblem('fail', uri + '#/state/connectivity/components',
                               f'expected one component for witness {index} region {region_id}, found {len(owners)}')
        component = owners[0]
        observed_name = graph.component_names[component]
        observed_nets = nets.get(component, ())
        for field, wanted, observed in (('component', row['component'], observed_name),
                                        ('net', (row['net'],), observed_nets)):
            pointer = f'expected/layout.json#/occupancy_fragment_witnesses/{index}/{field}'
            if wanted != observed:
                raise CheckProblem('fail', pointer, f'witness {index} {field}: expected {wanted!r}, observed {observed!r}',
                                   evidence_refs=(uri + '#/state/connectivity/components/' + component,
                                                  uri + '#/state/annotation/components'),
                                   details={'expected': wanted, 'actual': observed, 'region_id': region_id})
        witnesses[index].update(component=observed_name, component_id=component, nets=observed_nets)
    return {'cell': geometry['top'], 'drawn_count': sum(actual.values()), 'occupancy_sample': witnesses,
            'occupancy_scope': 'only the listed effective OD witnesses'}


def oracle_relations(state: FrozenMap, oracle: FrozenMap, uri: str,
                     shapes: tuple[FrozenMap, ...], shape_source: str) -> dict[str, object]:
    geometry = mapping(state['geometry'])
    _match(geometry['top'], oracle['cell'], uri + '#/state/geometry/top', 'oracle cell')
    _match(len(mapping(geometry['records'])), integer(oracle['drawn_shape_count']),
           uri + '#/state/geometry/records', 'drawn shape count')
    channels = mapping(state['channels'])
    associations = [mapping(row['fields']) for row in _rows(channels['associations'])]
    devices = {_sha(row['channel_ref']): text(mapping(row['device_id'])['name']) for row in associations}
    regions = mapping(geometry['regions'])
    observed = {}
    for row in _rows(channels['measurements']):
        fields = mapping(row['fields'])
        ref = _sha(fields['channel_ref'])
        device = devices[ref]
        rects = tuple(_rect(r).bounds for r in sequence(mapping(regions[ref])['rectangles']))
        if device in observed:
            raise CheckProblem('fail', uri + '#/state/channels/measurements', f'duplicate channel for {device}')
        observed[device] = (integer(fields['count']), rects)
    expected = {text(row['device']): (integer(row['count']), (_rect(row['channel_bbox']).bounds,))
                for row in _rows(oracle['crossings'])}
    _match(observed, expected, uri + '#/state/channels/measurements', 'device, fin count and channel bounds')

    terminals = _rows(state['terminals'])
    oracle_terminals = {(text(row['device']), text(row['role'])): (i, row)
                        for i, row in enumerate(_rows(oracle['terminals']))}
    components = _rows(oracle['components'])
    expected_members = {text(row['id']): tuple(sorted(text(n) for n in sequence(row['regions'])))
                        for row in components}
    fragments = _rows(oracle['fragments'])
    graph = _named_graph(state, shapes + fragments, components, uri)
    shape_refs = {text(row['id']): f'{shape_source}/{i}' for i, row in enumerate(shapes)}
    shape_refs.update({text(row['id']): f'oracle.json#/fragments/{i}' for i, row in enumerate(fragments)})
    component_refs = {text(row['id']): f'oracle.json#/components/{i}' for i, row in enumerate(components)}
    checked = []
    mismatches = []
    evidence: list[str] = []
    reasons = []
    seen = set()
    for i, row in enumerate(terminals):
        location = uri + f'#/state/terminals/{i}'
        target = mapping(row['target'])
        key = (text(mapping(target['device_id'])['name']), text(target['role']))
        if key not in oracle_terminals or key in seen:
            raise CheckProblem('fail', location, f'unexpected or repeated terminal {key}')
        seen.add(key)
        oracle_index, wanted = oracle_terminals[key]
        nets = tuple(text(net['name']) for net in _rows(row['observed_net_ids']))
        _match(nets, (wanted['net'],), location + '/observed_net_ids', str(key))
        _match(row['context_path'] is not None, 'net_basis' in wanted, location + '/context_path', str(key))
        node_id = _terminal_ref(row, 'node', graph.node_names, location)
        component_id = _terminal_ref(row, 'component', graph.component_names, location)
        region, component = graph.node_names[node_id], graph.component_names[component_id]
        in_component = node_id in graph.members[component_id]
        expected_region, expected_component = text(wanted['region']), text(wanted['component'])
        checked.append({'device': key[0], 'role': key[1], 'net': nets[0], 'region': region, 'component': component})
        if region == expected_region and component == expected_component and in_component:
            continue
        pointer = location + ('/node_refs/0' if region != expected_region else '/component_refs/0')
        evidence.extend((f'oracle.json#/terminals/{oracle_index}', shape_refs[expected_region],
                         component_refs[expected_component], shape_refs[region], pointer,
                         uri + '#/state/connectivity/nodes/' + node_id,
                         uri + '#/state/geometry/regions/' + graph.region_ids[node_id],
                         uri + '#/state/connectivity/components/' + component_id))
        for member in graph.members[component_id]:
            evidence.extend((uri + '#/state/connectivity/nodes/' + member,
                             uri + '#/state/geometry/regions/' + graph.region_ids[member]))
        mismatches.append({'device': key[0], 'role': key[1], 'location': pointer,
                           'expected': {'region': expected_region, 'component': expected_component,
                                        'members': expected_members[expected_component]},
                           'actual': {'region': region, 'region_id': graph.region_ids[node_id], 'node_id': node_id,
                                      'rectangles': mapping(regions[graph.region_ids[node_id]])['rectangles'],
                                      'component': component, 'component_id': component_id,
                                      'members': graph.member_names[component_id], 'node_in_component': in_component}})
        reasons.append(f'{key[0]}.{key[1]} expected {expected_region} in {expected_component}, '
                       f'observed node {region}, referenced component {component}')
    if mismatches:
        raise CheckProblem('fail', str(mismatches[0]['location']), '. '.join(reasons),
                           evidence_refs=tuple(dict.fromkeys(evidence)), details={'mismatches': mismatches})
    _match(seen, set(oracle_terminals), uri + '#/state/terminals', 'terminal identities')
    return {'fin_counts': {device: count for device, (count, _) in observed.items()},
            'terminal_relations': checked, 'shape_source': shape_source, 'component_ids': {name: key for key, name in graph.component_names.items()}}


def _terminal_ref(terminal: FrozenMap, kind: str, names: dict[str, str], location: str) -> str:
    field = kind + '_refs'
    refs = _rows(terminal[field])
    if len(refs) != 1 or refs[0].get('kind') != kind or refs[0].get('sha256') not in names:
        raise CheckProblem('fail', location + '/' + field, f'expected one local {kind} reference resolving in the graph')
    return text(refs[0]['sha256'])
