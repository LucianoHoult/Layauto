"""Independently inspect W029's two published markers with the standard library."""
import argparse
from collections import Counter
from fractions import Fraction
from hashlib import sha256
import json
from pathlib import Path
import struct


def rectangles(data):
    """Read the fixture's closed five-vertex GDS rectangles and both raw UNITS."""
    offset = 0
    rectangles = []
    units = cell = None
    while offset < len(data):
        size, kind, dtype = struct.unpack_from('>HBB', data, offset)
        assert 4 <= size <= len(data) - offset and not size % 2
        payload = data[offset + 4:offset + size]
        if kind == 3:
            assert dtype == 5 and len(payload) == 16 and units is None
            units = payload
        elif kind == 6:
            cell = payload.rstrip(b'\0').decode('ascii')
        elif kind == 13:
            layer, = struct.unpack('>h', payload)
        elif kind == 14:
            datatype, = struct.unpack('>h', payload)
        elif kind == 16:
            xy = struct.unpack('>10i', payload)
            points = list(zip(xy[::2], xy[1::2]))
            assert points[0] == points[-1] and len(set(points)) == 4
            x, y = set(xy[::2]), set(xy[1::2])
            assert len(x) == len(y) == 2
            assert all(a == c or b == d for (a, b), (c, d) in zip(points, points[1:]))
            rectangles.append((layer, datatype, min(x), min(y), max(x), max(y)))
        offset += size
    assert cell and units
    return cell, units, Counter(rectangles)


def prove_units(encoded, expected):
    exponent = encoded[0] - 64
    step = Fraction(16)**exponent / 2**56
    exact = int.from_bytes(encoded[1:], 'big') * step
    assert Fraction(16)**(exponent - 1) <= expected < Fraction(16)**exponent
    assert abs(exact - expected) <= step / 2


def device(data):
    number, row = next((number, line.split()) for number, line in
                       enumerate(data.decode().splitlines(), 1) if line.startswith('MN0 '))
    return number, dict(param.split('=', 1) for param in row[6:])['NFIN']


def inspect(marker, golden, expected_fin):
    raw = marker.read_bytes()
    manifest = json.loads(raw)
    root = marker.parents[len(Path(manifest['uri']).parts) - 1]
    assert (root / manifest['uri']).resolve() == marker.resolve()
    data = {}
    files = {}
    for row in manifest['objects']:
        kind, uri = row['type'], row['uri']
        material = (root / uri).read_bytes()
        sha = sha256(material).hexdigest()
        assert (len(material), sha) == (row['size_bytes'], row['actual_byte_sha256'])
        data[kind] = material
        files[kind] = {'size': len(material), 'sha256': sha}
    top, units, shapes = rectangles(data['gds'])
    oracle_top, _, oracle_shapes = rectangles((golden / 'output.gds').read_bytes())
    assert top == oracle_top and shapes == oracle_shapes and sum(shapes.values()) == 40
    prove_units(units[:8], Fraction(1, 1000))
    prove_units(units[8:], Fraction(1, 10**9))
    assert shapes[9, 0, 0, 48, 45, 58] == 1
    layout = json.loads(data['json'])
    assert layout['linkage']['final_snapshot_ref'] == manifest['final_snapshot_ref']
    assert layout['linkage']['run_record_ref'] == manifest['run_record_ref']
    fragments = [f for f in layout['state']['occupancy'] if
                 (f['layer'], f['view'], f['indices']) == ('M1', 'drawn', [2, 2])]
    x0, y0, x1, y1 = fragments[0]['rect']
    assert len(fragments) == 1 and (x1 - x0) * (y1 - y0) == 130
    src = layout['state']['geometry']['records'][fragments[0]['record_id']]['source']
    assert src['uri'] == 'source.gds' and src['byte_offset'] == 2352
    cell, = layout['state']['current']['cells']
    mn, = (d for d in cell['devices'] if d['id']['name'] == 'MN0')
    captured, = (p['lexeme'] for p in mn['parameters'] if p['token'] == 'NFIN')
    _, fixture_fin = device((golden / 'output.cdl').read_bytes())
    line, actual = device(data['cdl'])
    assert captured == fixture_fin == '5' and actual == expected_fin
    report = json.loads((root / (manifest['export_attempt_id'] + '.validation.json')).read_bytes())
    rows = {row['check_id']: row for row in report['checks']}
    assert len(rows) == len(report['checks']) == 11
    failures = {name for name, row in rows.items() if row['execution_status'] == 'fail'}
    assert failures == (set() if actual == captured else {'cdl_semantics', 'fixture_oracle'})
    assert report['aggregate_disposition'] == ('requires_review' if actual == captured else 'reject')
    assert report['manifest_ref']['sha256'] == sha256(raw).hexdigest()
    assert report['run_record_ref'] == manifest['run_record_ref'] and report['ordered_commit_ids'] == []
    cdl = rows['cdl_semantics']
    assert cdl['details']['integrity']['actual_sha256'] == files['cdl']['sha256']
    assert cdl['details']['integrity']['matched'] is True
    if failures:
        assert cdl['coverage'] == rows['fixture_oracle']['coverage'] == 'degraded'
        assert cdl['details']['actual']['value'] == actual and cdl['details']['expected']['value'] == captured
        assert cdl['localized_refs'][0].endswith(f'output.cdl:{line}:23')
    return {'manifest': manifest['uri'], 'marker_sha256': sha256(raw).hexdigest(),
            'run_record': manifest['run_record_ref'], 'snapshot': manifest['final_snapshot_ref'],
            'files': files, 'golden_matching_gds_rectangles': sum(shapes.values()),
            'm1_end': [x0, y0, x1, y1], 'm1_end_area_dbu2': 130,
            'cdl': {'line': line, 'field': 'MN0.NFIN', 'actual': actual,
                    'json_current': captured, 'fixture': fixture_fin}}


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('normal', type=Path)
    cli.add_argument('negative', type=Path)
    args = cli.parse_args()
    golden = Path(__file__).resolve().parents[3] / 'tests/fixtures/w003_m1/expected'
    normal = inspect(args.normal, golden, '5')
    negative = inspect(args.negative, golden, '6')
    assert normal['run_record'] == negative['run_record'] and normal['snapshot'] == negative['snapshot']
    print(json.dumps([normal, negative], indent=2))
