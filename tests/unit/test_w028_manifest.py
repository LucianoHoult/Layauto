"""Downstream readers can load the manifest without an in-process receipt."""
from dataclasses import asdict
import json

import pytest

from layauto_v2.domain.artifacts import ArtifactManifest, ArtifactObject
from layauto_v2.domain.publication import ContentRef


def receipt():
    snapshot = ContentRef('snapshot', 'creator', 'a' * 64)
    prefix = f'outputs/checking-run/{snapshot.digest}/export-1'
    objects = tuple(ArtifactObject(kind, f'{prefix}/{name}', 123, 'b' * 64)
                    for kind, name in [('gds', 'output.gds'), ('cdl', 'output.cdl'), ('json', 'layout.json')])
    return ArtifactManifest('checking-run', snapshot, (), objects, prefix + '/manifest.json',
                            ContentRef('run_record', 'checking-run', 'c' * 64), 'export-1')


def test_manifest_wire_preserves_separate_run_identities():
    original = receipt()
    loaded = ArtifactManifest.from_bytes(original.to_bytes())
    assert loaded == original and loaded.final_snapshot_ref.run_id == 'creator'


@pytest.mark.parametrize('change', [
    lambda m: m.update(schema_version='future'),
    lambda m: m['objects'].pop(),
    lambda m: m['objects'][1].update(uri=m['objects'][0]['uri']),
    lambda m: m['objects'][1].update(type='gds'),
    lambda m: m['objects'][0].update(uri='../output.gds'),
    lambda m: m['objects'][0].update(size_bytes=True),
    lambda m: m['objects'][0].update(actual_byte_sha256='x' * 64),
    lambda m: m['objects'][0].update(required=False),
    lambda m: m['run_record_ref'].update(run_id='creator'),
    lambda m: m.update(ordered_commit_ids=[m['final_snapshot_ref']]),
])
def test_manifest_wire_refuses_inconsistent_or_incomplete_set(change):
    wire = json.loads(json.dumps(asdict(receipt())))
    change(wire)
    with pytest.raises(ValueError):
        ArtifactManifest.from_bytes(json.dumps(wire, sort_keys=True, separators=(',', ':')).encode())
