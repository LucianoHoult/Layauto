"""Read the delivered manifest and its three files using the Python standard library."""
import argparse
import hashlib
import json
from pathlib import Path


def readback(base: Path, manifest_uri: str, split_li: bool):
    manifest = json.loads((base / manifest_uri).read_bytes())
    assert manifest['uri'] == manifest_uri and len(manifest['objects']) == 3
    by_kind = {}
    summary = []
    for item in manifest['objects']:
        data = (base / item['uri']).read_bytes()
        size, sha = len(data), hashlib.sha256(data).hexdigest()
        assert item['required'] and (size, sha) == (item['size_bytes'], item['actual_byte_sha256'])
        by_kind[item['type']] = data
        summary.append({'type': item['type'], 'bytes': size, 'sha256': sha})
    assert set(by_kind) == {'gds', 'cdl', 'json'}
    layout = json.loads(by_kind['json'])
    assert layout['linkage']['final_snapshot_ref'] == manifest['final_snapshot_ref']
    state = layout['state']
    records = state['geometry']['records']
    end, = (f for f in state['occupancy'] if
            (f['layer'], f['view'], f['indices']) == ('M1', 'drawn', [2, 2]))
    x0, y0, x1, y1 = end['rect']
    area = (x1 - x0) * (y1 - y0)
    assert area == 130 and records[end['record_id']]['source']['byte_offset'] == 2352

    cell = [4, 1] if split_li else [0, 3]
    pieces = [f for f in state['occupancy'] if
              (f['layer'], f['view'], f['indices']) == ('LI', 'effective', cell)]
    pieces.sort(key=lambda f: f['rect'])
    li = []
    for f in pieces:
        owner = f['record_id']
        effective = state['geometry']['effective_by_record'][owner]
        li.append({'rect': f['rect'], 'record_id': owner, 'region_id': f['region_id'],
                   'piece_id': f['piece_id'], 'source': records[owner]['source'],
                   'contributors': [records[c]['source']['byte_offset']
                                    for c in effective['contributors']]})
        assert f['region_id'] in state['geometry']['regions'] and f['piece_id'] in state['geometry']['pieces']
    assert len({f['region_id'] for f in li}) == len({f['piece_id'] for f in li}) == len(li) == 2
    if split_li:
        assert [f['rect'] for f in li] == [[130, 20, 139, 24], [141, 20, 150, 24]]
        assert all(f['source']['byte_offset'] == 2672 and 2736 in f['contributors'] for f in li)
    else:
        assert {f['source']['byte_offset'] for f in li} == {1648, 1776}
    return {'manifest': manifest_uri, 'run': manifest['run_id'], 'snapshot': manifest['final_snapshot_ref'],
            'objects': summary, 'cdl': by_kind['cdl'].decode().splitlines(),
            'drawn_records': len(records), 'm1_end': end['rect'], 'm1_area_dbu2': area,
            'li_cell': cell, 'li_effective': li, 'lifecycle': layout['lifecycle']['status']}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('base', type=Path, help='site parent, or sample archive with the outputs directory')
    parser.add_argument('manifest_uri', help='manifest path relative to base')
    parser.add_argument('--split-li', action='store_true', help='inspect the W025 CUT variant')
    args = parser.parse_args()
    print(json.dumps(readback(args.base, args.manifest_uri, args.split_li), indent=2))
