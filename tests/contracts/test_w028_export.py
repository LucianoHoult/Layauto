"""Stage 5 closure to immutable files. All expectations are read independently of export."""
from collections import Counter
from contextlib import contextmanager
from dataclasses import replace
from decimal import Decimal
from fractions import Fraction
from hashlib import sha256
import json
from pathlib import Path
import struct

import pytest

from docs.tasks.W022.review_probe import read_rectangles
from docs.tasks.W027.example import publish_sample, stage_sample
from docs.tasks.W028.example import stage_normal
from layauto_v2.domain.artifacts import ArtifactManifest, ExportError
from layauto_v2.domain.codec import FrozenMap
from layauto_v2.domain.evidence import SourceRef
from layauto_v2.domain.geometry import record_identity, source_value
from layauto_v2.domain.publication import RunRequest, Stage5Request
from layauto_v2.export.gds import encode_gds
from layauto_v2.export.json import encode_layout
from layauto_v2.export import store
from layauto_v2.pipeline import export_core_artifacts, publish_stage2, run_stage5
from layauto_v2.repository import PublicationRepository
from w005_cases import FIXTURE
from w008_geometry_cases import EXPECTED_RECTS, STREAM_LAYER
from w023_cases import capture


@pytest.fixture(scope='module')
def normal(tmp_path_factory):
    site = stage_normal(tmp_path_factory.mktemp('w028'))
    repo, request = publish_sample(site, 'origin')
    closure = run_stage5(repo, request)
    return site, repo, repo.read(closure.run_record_ref)


def read_json(path):
    return json.loads(path.read_bytes())


def gds_header(path):
    """Read both UNITS fields and the full list of cell names from the output stream."""
    data = path.read_bytes()
    cursor = 0
    names, units = [], []
    while cursor < len(data):
        size, kind, _ = struct.unpack_from('>HBB', data, cursor)
        assert size >= 4 and not size % 2 and cursor + size <= len(data)
        value = data[cursor + 4:cursor + size]
        if kind == 0x03:
            units.append(value.hex())
        elif kind == 0x06:
            names.append(value.rstrip(b'\0').decode('ascii'))
        cursor += size
    return names, units


def cdl_semantics(path):
    """Read the ordered terminals and explicit parameter assignments of the toy dialect."""
    lines = [line.split() for line in path.read_text().splitlines() if line.strip() and not line.lstrip().startswith('*')]
    directive, top, *ports = lines[0]
    assert directive == '.SUBCKT' and lines[-1] == ['.ENDS', top]
    devices = {}
    for name, d, g, s, b, model, *tokens in lines[1:-1]:
        parameters = dict(token.split('=') for token in tokens)
        assert len(parameters) == len(tokens) and name not in devices
        devices[name] = ((d, g, s, b), model, parameters)
    return top, ports, devices


def json_state(value):
    """Expand the frozen owners independently; compare every state field, count and exact value."""
    if isinstance(value, FrozenMap):
        return {k: json_state(item) for k, item in value.items()}
    if isinstance(value, tuple):
        return [json_state(item) for item in value]
    if isinstance(value, bytes):
        return {'$bytes': value.hex()}
    if isinstance(value, Fraction):
        return {'numerator': str(Decimal(value.numerator)), 'denominator': str(Decimal(value.denominator))}
    return value


def ref_value(ref):
    return {'kind': ref.kind, 'run_id': ref.run_id, 'digest': ref.digest}


def test_normal_objects_and_frozen_sources(normal, monkeypatch):
    site, repo, record = normal
    before = repo.snapshot()
    # The read-only consumer must still work after captured inputs become unavailable.
    originals = [site / name for name in ('source.gds', 'source.cdl', 'target.cdl', 'export_policy.json')]
    for path in originals:
        path.rename(path.with_suffix('.held-' + path.suffix[1:]))
    try:
        def no_live_head(*args):
            pytest.fail('export followed the mutable live head')
        monkeypatch.setattr(repo, 'load_head', no_live_head)
        manifest = export_core_artifacts(repo, record.run_id, 'normal')
    finally:
        for path in originals:
            path.with_suffix('.held-' + path.suffix[1:]).rename(path)

    assert repo.snapshot() == before
    assert manifest.run_id == 'origin' and manifest.final_snapshot_ref == record.final_snapshot_ref
    assert manifest.ordered_commit_ids == ()
    root = Path('outputs', 'origin', record.final_snapshot_ref.digest, 'normal')
    assert Path(manifest.uri) == root / 'manifest.json'
    assert ArtifactManifest.from_bytes((site / manifest.uri).read_bytes()) == manifest
    persisted = read_json(site / manifest.uri)
    assert persisted['run_id'] == 'origin' and persisted['final_snapshot_ref'] == ref_value(record.final_snapshot_ref)
    assert persisted['ordered_commit_ids'] == []
    objects = {item.type: item for item in manifest.objects}
    assert set(objects) == {'gds', 'cdl', 'json'} and len(manifest.objects) == 3
    for kind, name in [('gds', 'output.gds'), ('cdl', 'output.cdl'), ('json', 'layout.json')]:
        entry = objects[kind]
        assert entry.required and Path(entry.uri) == root / name
        data = (site / entry.uri).read_bytes()
        assert len(data) == entry.size_bytes and sha256(data).hexdigest() == entry.actual_byte_sha256
        row, = [row for row in persisted['objects'] if row['type'] == kind]
        assert row['uri'] == entry.uri and row['required'] is True
        assert (row['size_bytes'], row['actual_byte_sha256']) == (len(data), sha256(data).hexdigest())

    gds = site / objects['gds'].uri
    assert gds_header(gds) == (['INV_M1_SYNTH'], [read_json(FIXTURE / 'expected/unit-provenance.json')['normalized_units_hex']])
    shapes = Counter(read_rectangles(gds).values())
    expected = Counter((STREAM_LAYER[layer], 0, bbox) for layer, boxes in EXPECTED_RECTS.items() for bbox in boxes)
    assert shapes == expected and sum(shapes.values()) == 40
    assert shapes[(9, 0, (0, 48, 45, 58))] == 1
    top, pins, devices = cdl_semantics(site / objects['cdl'].uri)
    assert (top, pins) == ('INV_M1_SYNTH', ['A', 'Y', 'VSS', 'VDD'])
    common = {'M': '1', 'NF': '1', 'L': '4n', 'W': '2n', 'VT': 'toy'}
    assert devices == {
        'MN0': (('Y', 'A', 'VSS', 'VSS'), 'TOY_N', dict(common, NFIN='5')),
        'MP0': (('Y', 'A', 'VDD', 'VDD'), 'TOY_P', dict(common, NFIN='7')),
    }

    document = read_json(site / objects['json'].uri)
    state = document['state']
    assert state == json_state(repo.read(record.final_snapshot_ref).state)
    assert document['version'] == 0 and document['linkage']['final_snapshot_ref'] == ref_value(record.final_snapshot_ref)
    assert document['lifecycle']['id'] == 'T09.lifecycle' and document['lifecycle']['status'] == 'pass'
    assert state['body'] and state['body_sources'] and state['annotation']['targets'] and state['connectivity']['edges']
    fragments = state['occupancy']
    m1, = [f for f in fragments if (f['view'], f['layer'], f['indices']) == ('drawn', 'M1', [2, 2])]
    assert m1['rect'] == [32, 48, 45, 58] and (45 - 32) * (58 - 48) == 130
    records = state['geometry']['records']
    source = read_rectangles(site / 'source.gds')
    assert source[records[m1['record_id']]['source']['byte_offset']] == (9, 0, (0, 48, 45, 58))
    for view in ('drawn', 'effective'):
        li = [f for f in fragments if (f['view'], f['layer'], f['indices']) == (view, 'LI', [0, 3])]
        assert sorted(f['rect'] for f in li) == [[28, 30, 34, 40], [84, 30, 90, 40]]
        assert len({f['record_id'] for f in li}) == 2
        assert sorted(source[records[f['record_id']]['source']['byte_offset']] for f in li) == [
            (4, 0, (28, 30, 34, 55)), (4, 0, (84, 30, 90, 165))]
        if view == 'effective':
            assert len({f['region_id'] for f in li}) == len({f['piece_id'] for f in li}) == 2


def reuse(normal, run):
    site, repo, record = normal
    _, request = capture(repo, site, run, lineage=record.run_id, head=record.binding.head_ref.id, budget=400)
    context = publish_stage2(repo, request)
    return Stage5Request.from_sealed(repo.load_attempt(run), context, idempotency_key='close')


def test_new_run_uses_original_snapshot(normal):
    site, repo, origin = normal
    request = reuse(normal, 'reuse')
    assert_rejected(site, repo, 'reuse', 'RunNotClosed', 'reuse')
    closure = run_stage5(repo, request)
    current = repo.read(closure.run_record_ref)
    before = repo.snapshot()
    manifest = export_core_artifacts(repo, 'reuse', 'again')
    assert repo.snapshot() == before
    assert origin.final_snapshot_ref == current.final_snapshot_ref == manifest.final_snapshot_ref
    assert current.binding.context_ref != origin.binding.context_ref
    assert manifest.run_id == 'reuse' and Path(manifest.uri).parts[1:3] == ('reuse', origin.final_snapshot_ref.digest)
    layout, = [item for item in manifest.objects if item.type == 'json']
    linkage = read_json(site / layout.uri)['linkage']
    assert linkage['run_id'] == 'reuse' and linkage['snapshot_run_id'] == 'origin'
    assert linkage['context_ref'] == ref_value(current.binding.context_ref)
    assert linkage['final_snapshot_ref'] == ref_value(origin.final_snapshot_ref)
    assert linkage['run_record_ref'] == ref_value(closure.run_record_ref)


def assert_rejected(site, repo, run, code, location):
    before = repo.snapshot()
    with pytest.raises(ExportError) as caught:
        export_core_artifacts(repo, run, 'blocked')
    assert (caught.value.code, caught.value.location) == (code, location)
    assert not (site / 'outputs' / run).exists() and repo.snapshot() == before


def test_c14_cannot_export_its_stable_snapshot(tmp_path):
    site = stage_sample(tmp_path, 'c14')
    repo, request = publish_sample(site, 'c14')
    closure = run_stage5(repo, request)
    record = repo.read(closure.run_record_ref)
    assert record.status == 'sealed_no_publication' and record.final_snapshot_ref and record.ordered_commit_ids == ()
    assert_rejected(site, repo, request.run_id, 'RunNotExportable', closure.run_record_ref.id)


def test_open_attempt_cannot_export(tmp_path):
    repo = PublicationRepository()
    repo.create_attempt(RunRequest('open', 'open', 'create', str(tmp_path / 'site_config.yaml')))
    assert_rejected(tmp_path, repo, 'open', 'RunNotClosed', 'open')


def test_frozen_failure_without_record_cannot_export(normal, monkeypatch):
    site, repo, _ = normal
    request = reuse(normal, 'freeze')
    def fail(point):
        if point == 'close_stage5.freeze':
            raise ArithmeticError('exercise missing RunRecord')
    monkeypatch.setattr(repo, '_fault_injector', fail)
    closure = run_stage5(repo, request)
    assert closure.closure_kind == 'run_record_freeze_failure'
    assert_rejected(site, repo, request.run_id, 'MissingRunRecord', closure.freeze_failure_ref.id)


@pytest.mark.parametrize('existing', ['output.cdl', 'manifest.json'])
def test_existing_object_is_never_replaced(normal, existing):
    site, repo, record = normal
    attempt = 'exists-' + existing.split('.')[0]
    directory = site / 'outputs' / record.run_id / record.final_snapshot_ref.digest / attempt
    directory.mkdir(parents=True)
    path = directory / existing
    path.write_bytes(b'already owned')
    before = repo.snapshot()
    with pytest.raises(ExportError):
        export_core_artifacts(repo, record.run_id, attempt)
    assert path.read_bytes() == b'already owned'
    if existing != 'manifest.json':
        assert not (directory / 'manifest.json').exists()
    assert repo.snapshot() == before


def test_interruption_during_second_write_leaves_no_manifest(normal, monkeypatch):
    site, repo, record = normal
    before = repo.snapshot()
    open_fd = store.os.fdopen
    writes = []

    @contextmanager
    def interrupted(fd, mode):
        with open_fd(fd, mode) as stream:
            if mode == 'wb':
                writes.append(fd)
            if mode == 'wb' and len(writes) == 2:
                class FailingWriter:
                    def write(self, data):
                        stream.write(data[:7])
                        stream.flush()
                        raise OSError('injected partial second write')
                yield FailingWriter()
            else:
                yield stream

    with monkeypatch.context() as patch:
        patch.setattr(store.os, 'fdopen', interrupted)
        with pytest.raises(ExportError) as caught:
            export_core_artifacts(repo, record.run_id, 'interrupted')
    directory = site / 'outputs' / record.run_id / record.final_snapshot_ref.digest / 'interrupted'
    assert len(writes) == 2 and caught.value.code == 'ArtifactWriteFailure'
    closure = repo.read(repo.load_attempt(record.run_id).closure_ref)
    assert caught.value.run_record_ref == closure.run_record_ref
    assert caught.value.final_snapshot_ref == record.final_snapshot_ref
    assert caught.value.location.endswith('/output.cdl') and (directory / 'output.gds').is_file()
    assert not (directory / 'output.cdl').exists() and not (directory / 'manifest.json').exists()
    assert repo.snapshot() == before
    recovered = export_core_artifacts(repo, record.run_id, 'fresh')
    assert (site / recovered.uri).is_file() and repo.snapshot() == before


def test_destination_token_cannot_escape_policy_path(normal):
    site, repo, record = normal
    before = repo.snapshot()
    with pytest.raises(ExportError):
        export_core_artifacts(repo, record.run_id, '../outside')
    assert not (site / 'outputs' / record.run_id / 'outside').exists() and repo.snapshot() == before


def test_incomplete_layout_identifies_missing_fact(normal):
    _, repo, record = normal
    snapshot = repo.read(record.final_snapshot_ref)
    closure_ref = repo.load_attempt(record.run_id).closure_ref
    closure = repo.read(closure_ref)
    lifecycle, = [c for c in repo.read(record.rule_ref).checks if c['id'] == 'T09.lifecycle']
    annotation = dict(snapshot.state['annotation'])
    del annotation['validity']
    incomplete = replace(snapshot, state=FrozenMap(dict(snapshot.state, annotation=annotation)))
    with pytest.raises(ExportError) as caught:
        encode_layout(incomplete, record, closure_ref, closure.run_record_ref, lifecycle)
    assert caught.value.location == '/state/annotation/validity'


def encoder_inputs(normal):
    _, repo, record = normal
    ready = repo.read(repo.read(record.binding.context_ref).checkpoint_ref).ready_value
    return repo.read(record.final_snapshot_ref), ready['tech']['formats'], ready['policies']['export_policy']


@pytest.mark.parametrize(('denominator', 'numerator', 'code'), [
    ('1', '2', 'OutputCoordinateNotRepresentable'), ('1000000000', '1', 'OutputCoordinateOverflow')])
def test_output_tick_is_exact_and_in_range(normal, denominator, numerator, code):
    snapshot, formats, policy = encoder_inputs(normal)
    tick = {'numerator': numerator, 'denominator': denominator}
    with pytest.raises(ExportError) as caught:
        encode_gds(snapshot, formats, FrozenMap(dict(policy, gds_tick_nm=tick)))
    assert caught.value.code == code and '/records/' in caught.value.location


def test_gds_keeps_two_records_with_coincident_geometry(normal, tmp_path):
    snapshot, formats, policy = encoder_inputs(normal)
    geometry = snapshot.state['geometry']
    records = dict(geometry['records'])
    marker, = [r for r in records.values() if r['layer'] == 'MARKER']
    origin = SourceRef(**dict(marker['source']))
    duplicate = replace(origin, byte_offset=origin.byte_offset + 64, record_index=origin.record_index + 5)
    key = record_identity(duplicate, geometry['top']).sha256
    records[key] = FrozenMap(dict(marker, id=key, source=source_value(duplicate)))
    with_duplicate = replace(snapshot, state=FrozenMap(dict(snapshot.state, geometry=dict(geometry, records=records))))
    stream = tmp_path / 'duplicate.gds'
    stream.write_bytes(encode_gds(with_duplicate, formats, policy))
    result = Counter(read_rectangles(stream).values())
    assert sum(result.values()) == 41 and result[(101, 0, (145, 180, 150, 185))] == 2
