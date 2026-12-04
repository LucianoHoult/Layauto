"""Two independent file-level witnesses for the W032 normal run."""
from fractions import Fraction
from hashlib import sha256
import json
from struct import unpack_from

from docs.tasks.W028.pm_output_ticks import check_scale, read_stream


def read_facts(site, manifest):
    uris = {item.type: item.uri for item in manifest.objects}
    layout = json.loads((site / uris['json']).read_bytes())
    assert layout['linkage']['final_snapshot_ref']['digest'] == manifest.final_snapshot_ref.digest
    state = layout['state']
    oracle = json.loads((site / 'oracle.json').read_bytes())
    answer = json.loads((site / 'independent-design-answer.json').read_bytes())

    # The investigator's rectangle is in nominal nm. Read BOUNDARY/XY and both
    # UNITS fields from each GDS with the independent Stage 6 byte reader.
    metal = answer['local_scope']['coordinates']['MN']
    assert metal == {'layer': 'M1', 'bbox': [0, 48, 45, 58]}
    x0, y0, x1, y1 = metal['bbox']
    corners = {(x0, y0), (x1, y0), (x1, y1), (x0, y1)}
    streams = {}
    for uri in ('source.gds', uris['gds']):
        top, units, shapes = read_stream((site / uri).read_bytes())
        assert top == 'INV_M1_SYNTH'
        check_scale(units[0], Fraction(1, 1000))
        check_scale(units[1], Fraction(1, 10**9))
        matches = [xy for layer, datatype, xy in shapes if (layer, datatype) == (9, 0)
                   and xy[:2] == xy[-2:] and set(zip(xy[::2], xy[1::2])) == corners]
        xy, = matches
        points = list(zip(xy[::2], xy[1::2]))
        area2 = abs(sum(xa * yb - xb * ya for (xa, ya), (xb, yb) in zip(points, points[1:])))
        assert area2 == 2 * (x1 - x0) * (y1 - y0)
        streams[uri] = {'xy_dbu': list(xy), 'units_hex': [unit.hex() for unit in units]}

    record, = (r for r in state['geometry']['records'].values()
               if r['layer'] == 'M1' and r['rect'] == metal['bbox'])
    source = record['source']
    raw = (site / source['uri']).read_bytes()
    assert source['uri'] == 'source.gds' and sha256(raw).hexdigest() == source['sha256']
    start = source['byte_offset']
    assert raw[start:start + 4] == bytes.fromhex('00040800')  # BOUNDARY
    xy_offset = record['preservation']['xy_byte_offset']
    assert unpack_from('>HBB', raw, xy_offset - 4) == (44, 16, 3)
    assert list(unpack_from('>10i', raw, xy_offset)) == streams['source.gds']['xy_dbu']
    geometry = {'shape': 'MN', 'top': top, 'stream_key': [9, 0], 'dbu_nm': 1,
                'bbox_nm': metal['bbox'], 'area_nm2': (x1 - x0) * (y1 - y0), 'streams': streams,
                'json_pointer': '/state/geometry/records/' + record['id'], 'source': source,
                'independent_answer': 'independent-design-answer.json#/local_scope/coordinates/MN'}

    # Match the device across the different CDL token orders and the raw iXref.
    hand = next(d for d in oracle['semantic']['devices'] if d['id'] == 'MN0')
    fins = hand['parameters']['fins_per_finger']
    assert fins == 5
    cdl = {}
    for uri in ('source.cdl', 'target.cdl', uris['cdl']):
        lines = (site / uri).read_text(encoding='ascii').splitlines()
        line_number, row = next((i, line.split()) for i, line in enumerate(lines, 1)
                                if line.split()[:1] == ['MN0'])
        assert row[1:5] == [hand['terminals'][role] for role in ('D', 'G', 'S', 'B')]
        assert row[5] == hand['model']
        nfin, = (token for token in row[6:] if token.startswith('NFIN='))
        assert nfin == f'NFIN={fins}'
        cdl[uri] = {'line': line_number, 'nfin_column': lines[line_number - 1].index(nfin) + 1}
    xref = 'query/raw/iXref.temp'
    rows = (site / xref).read_text(encoding='ascii').splitlines()
    xref_line, = (i for i, row in enumerate(rows, 1) if row.split() == ['0', 'Q17', '0', 'MN0'])
    index, comparison = next((i, row['fields']) for i, row in enumerate(state['channels']['comparisons'])
                             if row['fields']['device_id']['name'] == 'MN0'
                             and row['fields']['axis'] == 'fins_per_finger')
    assert comparison['measured'] == comparison['declared']['exact'] == {'numerator': '5', 'denominator': '1'}
    source = comparison['declared']['field_evidence']
    assert (source['uri'], source['line'], source['column']) == ('source.cdl', cdl['source.cdl']['line'],
                                                                cdl['source.cdl']['nfin_column'])
    assert sha256((site / source['uri']).read_bytes()).hexdigest() == source['sha256']
    device = {'instance': 'MN0', 'raw_identity': f'{xref}:{xref_line} Q17 → MN0', 'cdl': cdl,
              'model': hand['model'], 'terminals': hand['terminals'], 'nfin': fins,
              'json_pointer': f'/state/channels/comparisons/{index}/fields',
              'independent_answer': 'oracle.json#/semantic/devices/0'}
    return {'geometry': geometry, 'device': device}
