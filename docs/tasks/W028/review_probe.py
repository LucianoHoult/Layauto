"""Run the independent W028 readback and publication fault probe on temporary inputs."""
from collections import Counter
from contextlib import contextmanager
from hashlib import sha256
import json
import os
from pathlib import Path
from shutil import copytree
from tempfile import TemporaryDirectory
from unittest.mock import patch

import gdstk

from docs.tasks.W027.example import publish_sample, stage_sample
from layauto_v2.domain.artifacts import ArtifactManifest, ExportError
from layauto_v2.domain.publication import Stage5Request
from layauto_v2.pipeline import export_core_artifacts, publish_stage2, run_stage5
from w005_cases import FIXTURE
from w023_cases import capture


def inspect_files(site, receipt):
    raw = (site / receipt.uri).read_bytes()
    assert ArtifactManifest.from_bytes(raw) == receipt
    manifest = json.loads(raw)
    wrong_ref = dict(manifest, final_snapshot_ref=dict(manifest['final_snapshot_ref'], kind='state_head'))
    for invalid in (raw.replace(b'"run_id":', b'"run_id":"wrong","run_id":', 1),
                    json.dumps(wrong_ref, sort_keys=True, separators=(',', ':')).encode()):
        try:
            ArtifactManifest.from_bytes(invalid)
        except ValueError:
            pass
        else:
            raise AssertionError('malformed manifest accepted')
    files = {}
    for entry in manifest['objects']:
        path = site / entry['uri']
        data = path.read_bytes()
        assert (len(data), sha256(data).hexdigest()) == (entry['size_bytes'], entry['actual_byte_sha256'])
        files[entry['type']] = path
    lib = gdstk.read_gds(files['gds'])
    top, = lib.top_level()
    assert top.name == 'INV_M1_SYNTH' and len(lib.cells) == 1 and lib.unit == 1e-6 and lib.precision == 1e-9
    actual = Counter()
    for polygon in top.polygons:
        points = [tuple(round(coord * 1000) for coord in point) for point in polygon.points]
        x, y = zip(*points)
        bounds = (min(x), min(y), max(x), max(y))
        assert len(points) == 4 and set(points) == {(a, b) for a in set(x) for b in set(y)}
        actual[polygon.layer, polygon.datatype, bounds] += 1
    declarations = json.loads((FIXTURE / 'tech/drawn.json').read_text())['layers']
    keys = {d['name']: (d['stream_key']['layer'], d['stream_key']['datatype']) for d in declarations}
    shapes = json.loads((FIXTURE / 'spec.json').read_text())['shapes']
    assert actual == Counter((*keys[s['layer']], tuple(s['bbox'])) for s in shapes)
    assert len(top.polygons) == 40 and actual[9, 0, (0, 48, 45, 58)] == 1
    lines = [line.split() for line in files['cdl'].read_text().splitlines() if not line.startswith('*')]
    assert lines[0] == ['.SUBCKT', top.name, 'A', 'Y', 'VSS', 'VDD'] and lines[-1] == ['.ENDS', top.name]
    common = {'NF=1', 'M=1', 'L=4n', 'W=2n', 'VT=toy'}
    assert len(lines) == 4
    devices = {}
    for row in lines[1:-1]:
        assert len(row) == 12
        devices[row[0]] = (row[1:6], set(row[6:]))
    assert devices == {'MN0': (['Y', 'A', 'VSS', 'VSS', 'TOY_N'], common | {'NFIN=5'}),
                       'MP0': (['Y', 'A', 'VDD', 'VDD', 'TOY_P'], common | {'NFIN=7'})}
    layout = json.loads(files['json'].read_bytes())
    end, = [f for f in layout['state']['occupancy'] if (f['view'], f['layer'], f['indices']) == ('drawn', 'M1', [2, 2])]
    x0, y0, x1, y1 = end['rect']
    assert (x1 - x0) * (y1 - y0) == 130 and layout['linkage']['snapshot_run_id'] == receipt.final_snapshot_ref.run_id
    assert layout['linkage']['run_id'] == receipt.run_id and layout['lifecycle']['status'] == 'pass'
    return [(e['type'], e['size_bytes'], e['actual_byte_sha256']) for e in manifest['objects']]


def manifest_short_write(repository, site, record):
    fdopen = os.fdopen
    directory = site / 'outputs' / record.run_id / record.final_snapshot_ref.digest / 'short'
    attempts = []
    @contextmanager
    def shorten_last(fd, mode):
        with fdopen(fd, mode) as stream:
            if mode == 'wb':
                attempts.append(len(attempts) + 1)
            if mode == 'wb' and attempts == [1, 2, 3, 4]:
                assert {p.name for p in directory.iterdir() if not p.name.startswith('.')} == {
                    'output.gds', 'output.cdl', 'layout.json'}
                class ShortManifest:
                    def write(self, data):
                        return stream.write(data[:19])
                yield ShortManifest()
            else:
                yield stream
    before = repository.snapshot()
    try:
        with patch('os.fdopen', shorten_last):
            export_core_artifacts(repository, record.run_id, 'short')
    except ExportError as exc:
        assert exc.code == 'ArtifactWriteFailure' and exc.location.endswith('/manifest.json')
        assert exc.final_snapshot_ref == record.final_snapshot_ref
    else:
        raise AssertionError('partial manifest became visible')
    assert repository.snapshot() == before and attempts == [1, 2, 3, 4]
    assert sorted(p.name for p in directory.iterdir()) == ['layout.json', 'output.cdl', 'output.gds']


def main():
    with TemporaryDirectory() as temp:
        parent = Path(temp)
        site = stage_sample(parent, 'normal')
        other = copytree(site, parent / 'other_site')
        repo, request = publish_sample(site, 'review-origin')
        closure = run_stage5(repo, request)
        record = repo.read(closure.run_record_ref)
        before = repo.snapshot()
        manifest_short_write(repo, site, record)
        receipt = export_core_artifacts(repo, record.run_id, 'fresh')
        originals = inspect_files(site, receipt)
        assert repo.snapshot() == before
        _, baseline = capture(repo, other, 'review-reuse', lineage=record.run_id,
                              head=record.binding.head_ref.id, budget=400)
        context = publish_stage2(repo, baseline)
        second = Stage5Request.from_sealed(repo.load_attempt('review-reuse'), context, idempotency_key='close2')
        closure2 = run_stage5(repo, second)
        before = repo.snapshot()
        reused = export_core_artifacts(repo, second.run_id, 'fresh')
        again = inspect_files(other, reused)
        assert repo.snapshot() == before and receipt.final_snapshot_ref == reused.final_snapshot_ref
        assert reused.run_record_ref == closure2.run_record_ref and reused.run_id == 'review-reuse'
        assert not (site / reused.uri).exists() and originals[:2] == again[:2]
        print(json.dumps({'snapshot': receipt.final_snapshot_ref.id, 'manifest_short_write': 19,
                          'gdstk': gdstk.__version__, 'geometry': 40, 'original': originals,
                          'reuse': again, 'reuse_owner': reused.run_id}))
    with TemporaryDirectory() as temp:
        site = stage_sample(Path(temp), 'c14')
        repo, request = publish_sample(site, 'review-c14')
        closure = run_stage5(repo, request)
        failed = repo.read(closure.run_record_ref)
        before = repo.snapshot()
        try:
            export_core_artifacts(repo, request.run_id, 'fresh')
        except ExportError as exc:
            assert exc.run_record_ref == closure.run_record_ref and exc.final_snapshot_ref == failed.final_snapshot_ref
            assert exc.code == 'RunNotExportable'
        else:
            raise AssertionError('C14 exported')
        assert not (site / 'outputs').exists() and repo.snapshot() == before
        print(json.dumps({'c14': failed.status, 'snapshot': failed.final_snapshot_ref.id}))


if __name__ == '__main__':
    main()
