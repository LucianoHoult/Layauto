"""Interpret W003's named witnesses alongside the layout actually read from disk."""
from __future__ import annotations

from collections import Counter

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
        raise CheckProblem('fail', location, f'{field}: expected {expected}, observed {actual}', coverage='complete')


def read_sample(source: SourceFile) -> FrozenMap:
    """Locate unusable expectation fields at their fixture, before touching actual observations."""
    layout = source.uri == 'expected/layout.json'
    fields = (('geometry', 'id layer bbox'), ('occupancy_fragment_witnesses', 'id drawn_shape layer bbox component net'),
              ('connectivity/components', 'id regions')) if layout else (
              ('crossings', 'device count channel_bbox'), ('terminals', 'device role component net'),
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
        return sample
    except CheckProblem as exc:
        raise CheckProblem('error', exc.location, exc.reason) from exc
    except (KeyError, TypeError, ValueError) as exc:
        raise CheckProblem('error', location, f'invalid fixture expectation: {exc}') from exc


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
                           f'unexpected {list((actual-expected).elements())}', coverage='complete')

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
    # Join node IDs through their actual region geometry. Fixture labels are
    # interpreted only via the named layer/bounds pairs in the independent sample.
    shape_names = {(text(r['layer']), _rect(r['bbox']).bounds): text(r['id'])
                   for r in (*shape_rows, *_rows(sample['occupancy_fragment_witnesses']))}
    graph = mapping(state['connectivity'])
    node_names = {}
    node_regions = {}
    for node_id, node_value in mapping(graph['nodes']).items():
        node = mapping(node_value)
        rects = sequence(regions[text(node['region_id'])]['rectangles'])
        node_name = shape_names.get((text(node['layer']), _rect(rects[0]).bounds)) if len(rects) == 1 else None
        if node_name is None:
            raise CheckProblem('fail', uri + '#/state/connectivity/nodes/' + node_id,
                               'node geometry has no fixture counterpart')
        node_names[node_id] = node_name
        node_regions[node_id] = text(node['region_id'])
    members = {key: tuple(text(n) for n in sequence(nodes))
               for key, nodes in mapping(graph['components']).items()}
    component_shapes = {key: tuple(sorted(node_names[n] for n in nodes)) for key, nodes in members.items()}
    grouped = Counter(component_shapes.values())
    sample_graph = mapping(sample['connectivity'])
    names_by_members = {tuple(sorted(text(n) for n in sequence(row['regions']))): text(row['id'])
                        for row in _rows(sample_graph['components'])}
    _match(grouped, Counter(names_by_members.keys()), uri + '#/state/connectivity/components', 'physical component membership')
    annotations = _rows(mapping(state['annotation'])['components'])
    nets = {_sha(row['component_ref']): tuple(text(n['name']) for n in _rows(row['observed_net_ids']))
            for row in annotations}
    for region_id, (index, row) in witness_regions.items():
        owners = [c for c, nodes in members.items() if any(node_regions[n] == region_id for n in nodes)]
        if len(owners) != 1:
            raise CheckProblem('fail', uri + '#/state/connectivity/components',
                               f'expected one component for witness {index} region {region_id}, found {len(owners)}')
        component = owners[0]
        observed_name = names_by_members[component_shapes[component]]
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


def oracle_relations(state: FrozenMap, oracle: FrozenMap, uri: str) -> dict[str, object]:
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
    oracle_terminals = {(text(row['device']), text(row['role'])): row for row in _rows(oracle['terminals'])}
    members = mapping(mapping(state['connectivity'])['components'])
    labels: dict[str, str] = {}
    checked = []
    seen = set()
    for i, row in enumerate(terminals):
        location = uri + f'#/state/terminals/{i}'
        target = mapping(row['target'])
        key = (text(mapping(target['device_id'])['name']), text(target['role']))
        if key not in oracle_terminals or key in seen:
            raise CheckProblem('fail', location, f'unexpected or repeated terminal {key}')
        seen.add(key)
        wanted = oracle_terminals[key]
        nets = tuple(text(net['name']) for net in _rows(row['observed_net_ids']))
        _match(nets, (wanted['net'],), location + '/observed_net_ids', str(key))
        _match(row['context_path'] is not None, 'net_basis' in wanted, location + '/context_path', str(key))
        refs = tuple(_sha(ref) for ref in sequence(row['component_refs']))
        label = text(wanted['component'])
        if len(refs) != 1 or refs[0] not in members or labels.setdefault(label, refs[0]) != refs[0]:
            raise CheckProblem('fail', location + '/component_refs', f'{key} must belong to oracle component {label}')
        checked.append({'device': key[0], 'role': key[1], 'net': nets[0], 'component': label})
    _match(seen, set(oracle_terminals), uri + '#/state/terminals', 'terminal identities')
    components = _rows(oracle['components'])
    _match(set(labels), {text(row['id']) for row in components}, uri + '#/state/connectivity/components', 'components')
    _match(len(set(labels.values())), len(labels), uri + '#/state/connectivity/components', 'distinct components')
    _match(set(labels.values()), set(members), uri + '#/state/connectivity/components', 'observed components')
    for row in components:
        label = text(row['id'])
        _match(len(sequence(members[labels[label]])), len(sequence(row['regions'])),
               uri + '#/state/connectivity/components/' + labels[label], label + ' node count')
    return {'fin_counts': {device: count for device, (count, _) in observed.items()},
            'terminal_relations': checked, 'component_ids': labels}
