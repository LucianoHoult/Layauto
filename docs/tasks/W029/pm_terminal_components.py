"""Compare the snapshot and independent oracle on a controlled terminal swap.

From the repository root, with development dependencies installed:
PYTHONPATH=.:tests/contracts python -B docs/tasks/W029/pm_terminal_components.py
"""
import json
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from docs.tasks.W027.example import publish_sample
from docs.tasks.W028.example import stage_normal
from layauto_v2.pipeline import export_core_artifacts, run_stage5, validate_core_artifacts
from layauto_v2.validation import ValidationResult


def source_rows(state):
    return {row['target']['device_id']['name']: (i, row)
            for i, row in enumerate(state['terminals']) if row['target']['role'] == 'S'}


def component_witnesses(state):
    graph = state['connectivity']
    facts = {}
    for device, (i, row) in source_rows(state).items():
        component, = row['component_refs']
        terminal_node, = row['node_refs']
        members = graph['components'][component['sha256']]
        regions = []
        for member in members:
            node = graph['nodes'][member]
            if node['layer'] == 'OD':
                regions.extend(state['geometry']['regions'][node['region_id']]['rectangles'])
        facts[device] = {
            'terminal_index': i, 'observed_net': row['observed_net_ids'][0]['name'],
            'component': component['sha256'], 'member_count': len(members),
            'component_OD_rects': regions, 'contains_terminal_node': terminal_node['sha256'] in members,
        }
    return facts


def run(parent):
    site = stage_normal(parent)
    repo, request = publish_sample(site, 'pm-w029-terminal')
    closure = run_stage5(repo, request)
    before = repo.snapshot()
    normal = export_core_artifacts(repo, request.run_id, 'normal')
    normal_layout = next(obj for obj in normal.objects if obj.type == 'json')
    data = (site / normal_layout.uri).read_bytes()
    doc = json.loads(data)
    rows = source_rows(doc['state'])
    assert set(rows) == {'MN0', 'MP0'}
    mn, mp = rows['MN0'][1], rows['MP0'][1]
    mn['component_refs'], mp['component_refs'] = mp['component_refs'], mn['component_refs']
    changed = json.dumps(doc, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode()
    assert len(data) == len(changed) and data != changed
    with patch('layauto_v2.export.core.encode_layout', return_value=changed):
        swapped = export_core_artifacts(repo, request.run_id, 'swapped')
    # Both references now agree with each other, but point to the other device's OD.
    mn['node_refs'], mp['node_refs'] = mp['node_refs'], mn['node_refs']
    changed_both = json.dumps(doc, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode()
    assert len(changed_both) == len(data) and changed_both != changed
    with patch('layauto_v2.export.core.encode_layout', return_value=changed_both):
        swapped_both = export_core_artifacts(repo, request.run_id, 'swapped-node-and-component')
    missing = export_core_artifacts(repo, request.run_id, 'missing-gds')
    (site / next(obj for obj in missing.objects if obj.type == 'gds').uri).unlink()
    observations = {}
    for manifest in (normal, swapped, swapped_both, missing):
        assert manifest.run_record_ref == closure.run_record_ref
        assert manifest.final_snapshot_ref == normal.final_snapshot_ref
        layout = next(obj for obj in manifest.objects if obj.type == 'json')
        actual = (site / layout.uri).read_bytes()
        assert (len(actual), sha256(actual).hexdigest()) == (layout.size_bytes, layout.actual_byte_sha256)
        facts = component_witnesses(json.loads(actual)['state'])
        assert all(f['member_count'] == 3 for f in facts.values())
        assert all(f['contains_terminal_node'] == (manifest is not swapped) for f in facts.values())
        expected_od = {'MN0': [[20, 20, 58, 70]], 'MP0': [[20, 110, 58, 180]]}
        if manifest is swapped or manifest is swapped_both:
            expected_od['MN0'], expected_od['MP0'] = expected_od['MP0'], expected_od['MN0']
        assert all(facts[name]['component_OD_rects'] == rects for name, rects in expected_od.items())
        result = validate_core_artifacts(repo, request.run_id, manifest.uri)
        assert ValidationResult.from_bytes(result.to_bytes()) == result
        assert repo.snapshot() == before
        checks = {r.check_id: r for r in result.checks}
        oracle = checks['fixture_oracle']
        details = json.loads(result.to_bytes())
        fixture = next(r for r in details['checks'] if r['check_id'] == 'fixture_oracle')
        comparison = fixture['details']['comparisons']['oracle.json']
        statuses = {k: v.execution_status for k, v in checks.items()}
        if manifest is normal:
            assert result.aggregate_disposition == 'requires_review' and list(statuses.values()).count('pass') == 6
        elif manifest is swapped or manifest is swapped_both:
            assert result.aggregate_disposition == 'reject' and statuses['json_components'] == 'fail'
        else:
            assert result.aggregate_disposition == 'reject' and statuses['geometry_readback'] == 'error'
            assert all(statuses[k] == 'pass' for k in ('cdl_semantics', 'json_components', 'audit_readiness',
                                                      'all_mandatory_toy_rules'))
        observations[manifest.export_attempt_id] = {
            'manifest': manifest.uri, 'layout_bytes': len(actual), 'layout_sha256': layout.actual_byte_sha256,
            'terminal_sources': facts, 'checks': statuses, 'aggregate': result.aggregate_disposition,
            'fixture_coverage': oracle.coverage, 'fixture_locations': oracle.localized_refs,
            'fixture_parts': {name: item['status'] for name, item in fixture['details']['comparisons'].items()},
            'oracle_claims': comparison.get('observed', {}).get('component_ids'),
            'json_locations': checks['json_components'].localized_refs,
        }
    return {'run_record': normal.run_record_ref.id, 'snapshot': normal.final_snapshot_ref.id,
            'repository_unchanged': True, 'cases': observations}


if __name__ == '__main__':
    with TemporaryDirectory() as directory:
        print(json.dumps(run(Path(directory)), indent=2))
