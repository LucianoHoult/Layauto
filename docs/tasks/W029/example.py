"""Generate two published manifests and their ValidationResult records for one closed run.

    PYTHONPATH=.:tests/contracts python -B docs/tasks/W029/example.py <new-directory>

The two results are saved next to the staged site's outputs/ directory.
"""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
from time import perf_counter
from unittest.mock import patch

from docs.tasks.W027.example import publish_sample
from docs.tasks.W028.example import stage_normal
from docs.tasks.W028.pm_output_ticks import read_stream
from layauto_v2.pipeline import export_core_artifacts, run_stage5, validate_core_artifacts
from layauto_v2.validation import ValidationResult


def observe(site, manifest, nfin):
    """Reopen the marker and each object independently of the validation result."""
    disk = json.loads((site / manifest.uri).read_bytes())
    objects = {}
    payloads = {}
    for row in disk['objects']:
        data = (site / row['uri']).read_bytes()
        digest = sha256(data).hexdigest()
        assert (len(data), digest) == (row['size_bytes'], row['actual_byte_sha256'])
        payloads[row['type']] = data
        objects[row['type']] = {'bytes': len(data), 'sha256': digest}

    top, _, boundaries = read_stream(payloads['gds'])
    metal = (9, 0, (0, 48, 45, 48, 45, 58, 0, 58, 0, 48))
    assert top == 'INV_M1_SYNTH' and len(boundaries) == 40 and boundaries.count(metal) == 1
    lines = [line.split() for line in payloads['cdl'].decode('ascii').splitlines()]
    fins = {tokens[0]: int(token[5:]) for tokens in lines for token in tokens if token.startswith('NFIN=')}
    assert fins == {'MN0': nfin, 'MP0': 7}
    state = json.loads(payloads['json'])['state']
    end, = (f for f in state['occupancy'] if (f['layer'], f['view'], f['indices']) == ('M1', 'drawn', [2, 2]))
    x0, y0, x1, y1 = end['rect']
    area = (x1 - x0) * (y1 - y0)
    assert area == 130 and state['geometry']['records'][end['record_id']]['source']['byte_offset'] == 2352
    return {'objects': objects, 'boundaries': len(boundaries), 'top': top,
            'm1_end_xy': metal[2], 'm1_cell_2_2_area_dbu2': area, 'cdl_nfin': fins}


def generate(parent):
    start = perf_counter()
    parent.mkdir(parents=True, exist_ok=True)
    site = stage_normal(parent)
    repo, request = publish_sample(site, 'w029-demo')
    closure = run_stage5(repo, request)
    record = repo.read(closure.run_record_ref)
    assert record.status == 'no_change' and record.ordered_commit_ids == ()
    before = repo.snapshot()
    normal = export_core_artifacts(repo, request.run_id, 'normal')
    cdl, = (obj for obj in normal.objects if obj.type == 'cdl')
    original = (site / cdl.uri).read_bytes()
    field = b'MN0 Y A VSS VSS TOY_N NFIN=5 '
    assert original.count(field) == 1
    changed = original.replace(field, field.replace(b'NFIN=5', b'NFIN=6'))
    # Inject a wrong device value *before* W028 writes and hashes the output.
    with patch('layauto_v2.export.core.encode_cdl', return_value=changed):
        wrong = export_core_artifacts(repo, request.run_id, 'wrong-cdl')
    summary = {'run_record': closure.run_record_ref.id, 'final_snapshot': record.final_snapshot_ref.id,
               'ordered_commit_ids': record.ordered_commit_ids, 'cases': {}}
    for manifest, nfin, disposition in ((normal, 5, 'requires_review'), (wrong, 6, 'reject')):
        assert manifest.final_snapshot_ref == record.final_snapshot_ref
        assert manifest.run_record_ref == closure.run_record_ref
        observed = observe(site, manifest, nfin)
        result = validate_core_artifacts(repo, request.run_id, manifest.uri)
        assert result.aggregate_disposition == disposition, result.to_bytes().decode()
        statuses = {row.check_id: row.execution_status for row in result.checks}
        failures = {name for name, status in statuses.items() if status == 'fail'}
        assert failures == ({'cdl_semantics', 'fixture_oracle'} if nfin == 6 else set())
        assert Counter(statuses.values()) == Counter({'pass': 6 - len(failures), 'deferred': 5, 'fail': len(failures)})
        assert (result.stage_failure is None) == (nfin == 5)
        if nfin == 6:
            by_id = {row.check_id: row for row in result.checks}
            cdl_result = by_id['cdl_semantics']
            assert cdl_result.details['integrity']['matched']
            golden = by_id['fixture_oracle'].details['comparisons']['expected/output.cdl']
            for facts in (cdl_result.details, golden['details']):
                assert facts['field'] == 'INV_M1_SYNTH/MN0/parameters/NFIN'
                assert (facts['expected']['value'], facts['actual']['value']) == ('5', '6')
            assert cdl_result.localized_refs[0] == golden['location']
            assert golden['location'].endswith('/output.cdl:2:23')
        assert before == repo.snapshot()
        name = manifest.export_attempt_id
        output = site / f'{name}.validation.json'
        output.write_bytes(result.to_bytes())
        assert ValidationResult.from_bytes(output.read_bytes()) == result
        summary['cases'][name] = {**observed, 'manifest': manifest.uri, 'checks': statuses,
                                  'disposition': result.aggregate_disposition}
    return {**summary, 'repository_unchanged': True, 'elapsed_seconds': round(perf_counter() - start, 6)}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('parent', type=Path)
    args = parser.parse_args()
    print(json.dumps(generate(args.parent.resolve()), indent=2))
