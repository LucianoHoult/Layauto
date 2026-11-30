"""Read back the same cell exported with two different, explicitly bound GDS ticks."""
import argparse
from collections import Counter
from fractions import Fraction
from hashlib import sha256
import json
from pathlib import Path
import struct
from tempfile import TemporaryDirectory

from docs.tasks.W027.example import stage_sample, publish_sample
from layauto_v2.domain.artifacts import ArtifactManifest, ExportError
from layauto_v2.pipeline import export_core_artifacts, run_stage5
from w005_cases import rebind, write_json


def read_stream(data):
    pos = 0
    shapes = []
    scale = name = None
    while pos < len(data):
        size, code, dtype = struct.unpack_from('>HBB', data, pos)
        assert size >= 4 and size % 2 == 0 and size <= len(data) - pos
        part = data[pos + 4:pos + size]
        if code == 3:
            assert dtype == 5 and len(part) == 16 and scale is None
            scale = [part[:8], part[8:]]
        elif code == 6:
            name = part.rstrip(b'\0').decode('ascii')
        elif code == 13:
            layer, = struct.unpack('>h', part)
        elif code == 14:
            datatype, = struct.unpack('>h', part)
        elif code == 16:
            shapes.append((layer, datatype, struct.unpack('>10i', part)))
        pos += size
    assert scale and name and shapes
    return name, scale, shapes


def check_scale(raw, nominal):
    exponent = (raw[0] & 127) - 64
    mantissa = int.from_bytes(raw[1:], 'big')
    step = Fraction(16) ** exponent / 2 ** 56
    assert raw[0] < 128 and 2**52 <= mantissa < 2**56
    assert Fraction(16)**(exponent-1) <= nominal < Fraction(16)**exponent
    assert abs(mantissa * step - nominal) <= step / 2


def probe(parent, numerator):
    tick = Fraction(numerator, 3)
    root = stage_sample(parent, 'normal')
    path = root / 'export_policy.json'
    policy = json.loads(path.read_bytes())
    policy['gds_tick_nm'] = {'numerator': str(tick.numerator), 'denominator': str(tick.denominator)}
    write_json(path, policy)
    rebind(root)
    source_name, _, source = read_stream((root / 'source.gds').read_bytes())
    source_cdl = (root / 'source.cdl').read_text()
    repo, request = publish_sample(root, 'pm-ticks-' + str(numerator))
    closure = run_stage5(repo, request)
    record = repo.read(closure.run_record_ref)
    assert record.status == 'no_change'
    before = repo.snapshot()
    try:
        manifest = export_core_artifacts(repo, request.run_id, 'trial')
    except ExportError as exc:
        assert numerator == 2 and exc.code == 'OutputCoordinateNotRepresentable'
        assert exc.run_record_ref == closure.run_record_ref and exc.final_snapshot_ref == record.final_snapshot_ref
        assert '/geometry/records/' in exc.location
        assert not list((root / 'outputs').rglob('manifest.json'))
        assert repo.snapshot() == before
        return {'tick_nm': str(tick), 'error': exc.code, 'location': exc.location, 'manifest_visible': False}
    assert numerator == 1
    assert manifest.run_record_ref == closure.run_record_ref and manifest.final_snapshot_ref == record.final_snapshot_ref
    assert ArtifactManifest.from_bytes((root / manifest.uri).read_bytes()) == manifest
    files = {}
    for obj in manifest.objects:
        data = (root / obj.uri).read_bytes()
        assert (len(data), sha256(data).hexdigest()) == (obj.size_bytes, obj.actual_byte_sha256)
        files[obj.type] = data
    name, scales, written = read_stream(files['gds'])
    assert name == source_name
    for raw, nominal in zip(scales, [tick / 1000, tick / 10**9]):
        check_scale(raw, nominal)
    expected = Counter((l, d, tuple(v * 3 for v in points)) for l, d, points in source)
    assert len(source) == 40 and Counter(written) == expected
    assert b'NFIN=5' in files['cdl'] and b'NFIN=7' in files['cdl'] and name in source_cdl
    layout = json.loads(files['json'])
    assert layout['linkage']['final_snapshot_ref']['digest'] == record.final_snapshot_ref.digest
    assert repo.snapshot() == before
    return {'tick_nm': str(tick), 'boundaries': len(source), 'vertex_multiplier': 3,
            'units_hex': [value.hex() for value in scales], 'checked_file_hashes': len(files),
            'manifest_visible': True, 'repository_unchanged': True}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('numerator', type=int, choices=(1, 2))
    args = parser.parse_args()
    with TemporaryDirectory() as temporary:
        print(json.dumps(probe(Path(temporary), args.numerator)), flush=True)
