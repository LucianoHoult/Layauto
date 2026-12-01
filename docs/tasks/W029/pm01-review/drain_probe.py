"""Review MN0.D on the correct net/component but the other device's OD."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from docs.tasks.W027.example import publish_sample
from docs.tasks.W028.example import stage_normal
from layauto_v2.pipeline import export_core_artifacts, run_stage5, validate_core_artifacts
from layauto_v2.validation import ValidationResult


def terminals(state):
    return {(r['target']['device_id']['name'], r['target']['role']): (i, r)
            for i, r in enumerate(state['terminals'])}


def inspect_disk(site, uri):
    marker = (site / uri).read_bytes()
    manifest = json.loads(marker)
    for entry in manifest['objects']:
        raw = (site / entry['uri']).read_bytes()
        assert (len(raw), sha256(raw).hexdigest()) == (entry['size_bytes'], entry['actual_byte_sha256'])
        if entry['type'] == 'json':
            layout = json.loads(raw)
            layout_entry = entry
    return layout, {'manifest': uri, 'manifest_sha256': sha256(marker).hexdigest(),
                    'layout_bytes': layout_entry['size_bytes'], 'layout_sha256': layout_entry['actual_byte_sha256']}


def observe(state, spec, oracle):
    graph = state['connectivity']
    geo = state['geometry']['regions']
    named = {(row['layer'], tuple(row['bbox'])): row['id'] for row in spec['shapes'] + oracle['fragments']}

    def name_node(node_id):
        node = graph['nodes'][node_id]
        rect, = geo[node['region_id']]['rectangles']
        return named[node['layer'], tuple(rect)]

    expected = {tuple(sorted(row['regions'])): row['id'] for row in oracle['components']}
    by_members = {cid: expected[tuple(sorted(name_node(n) for n in members))]
                  for cid, members in graph['components'].items()}
    rows = terminals(state)
    facts = {}
    for relation in oracle['terminals']:
        key = relation['device'], relation['role']
        i, row = rows[key]
        node_id, = [r['sha256'] for r in row['node_refs']]
        component_id, = [r['sha256'] for r in row['component_refs']]
        net, = [r['name'] for r in row['observed_net_ids']]
        assert node_id in graph['components'][component_id]
        node = graph['nodes'][node_id]
        region = name_node(node_id)
        if key[1] == 'B':
            body = next(r for r in oracle['body_associations'] if r['device'] == key[0])
            path = row['context_path']
            assert component_id == path['local_body_component_ref']['sha256'] != path['rail_component_ref']['sha256']
            assert node_id == path['local_body_node_ref']['sha256']
            assert region == body['local_body'] and by_members[component_id] == body['local_component']
            assert [path['local_body_id'], path['external_body_id'], path['tap_id'],
                    path['external_rail_id'], path['local_rail_id']] == body['context_path']
            assert row['local_observed_net_ids'] == [] and body['semantic_rail'] == net
            assert state['body']['local_graph_union'] is False
        elif key != ('MN0', 'D'):
            assert region == relation['region']
        assert by_members[component_id] == relation['component'] and net == relation['net']
        if key in (('MN0', 'D'), ('MP0', 'D')) or key[1] == 'B':
            facts['.'.join(key)] = {'terminal_index': i, 'node': node_id, 'region': region,
                                    'expected_region': relation['region'], 'bbox': geo[node['region_id']]['rectangles'][0],
                                    'component': by_members[component_id], 'net': net,
                                    'local_nets': [n['name'] for n in row['local_observed_net_ids']]}
    return facts


def probe(parent, expected_verdict):
    site = stage_normal(parent)
    oracle_data, spec_data = [(site / name).read_bytes() for name in ('oracle.json', 'spec.json')]
    oracle, spec = json.loads(oracle_data), json.loads(spec_data)
    repo, req = publish_sample(site, 'pm01-review-drain')
    closure = run_stage5(repo, req)
    before = repo.snapshot()
    normal = export_core_artifacts(repo, req.run_id, 'normal')
    doc, _ = inspect_disk(site, normal.uri)
    rows = terminals(doc['state'])
    _, mn = rows['MN0', 'D']
    _, mp = rows['MP0', 'D']
    assert mn['component_refs'] == mp['component_refs'] and mn['node_refs'] != mp['node_refs']
    mn['node_refs'] = mp['node_refs']
    wrong = json.dumps(doc, sort_keys=True, ensure_ascii=False, separators=(',', ':')).encode()
    with patch('layauto_v2.export.core.encode_layout', return_value=wrong):
        other = export_core_artifacts(repo, req.run_id, 'wrong-drain-OD')

    evidence = {}
    for marker, expected_region in ((normal, 'ON.D'), (other, 'OP.D')):
        doc, identity = inspect_disk(site, marker.uri)
        facts = observe(doc['state'], spec, oracle)
        assert facts['MN0.D']['region'] == expected_region
        assert marker.run_record_ref == closure.run_record_ref and marker.final_snapshot_ref == normal.final_snapshot_ref
        result = validate_core_artifacts(repo, req.run_id, marker.uri)
        assert ValidationResult.from_bytes(result.to_bytes()) == result
        checks = {r.check_id: r for r in result.checks}
        fixture = checks['fixture_oracle']
        detail = json.loads(result.to_bytes())['checks']
        sub = next(r for r in detail if r['check_id'] == 'fixture_oracle')['details']['comparisons']['oracle.json']
        expected = 'pass' if marker == normal else expected_verdict
        assert sub['status'] == fixture.execution_status == expected
        if marker == other and expected == 'fail':
            item, = sub['details']['mismatches']
            assert (item['device'], item['role']) == ('MN0', 'D')
            for side, region in [('expected', 'ON.D'), ('actual', 'OP.D')]:
                assert (item[side]['region'], item[side]['component']) == (region, 'C_Y')
                assert set(item[side]['members']) == {'ON.D', 'OP.D', 'LY', 'MY'}
            assert item['actual']['node_in_component'] is True
            index = facts['MN0.D']['terminal_index']
            assert f'/terminals/{index}/' in sub['location']
            for path in ('oracle.json#/terminals/', '#/state/connectivity/nodes/',
                         '#/state/connectivity/components/', '#/state/geometry/regions/'):
                assert any(path in ref for ref in sub['evidence_refs'])
        assert all(checks[name].execution_status == 'pass' for name in
                   ('geometry_readback', 'cdl_semantics', 'audit_readiness', 'all_mandatory_toy_rules'))
        assert checks['json_components'].execution_status == ('pass' if marker == normal else 'fail')
        assert result.aggregate_disposition == ('requires_review' if marker == normal else 'reject')
        assert before == repo.snapshot()
        evidence[marker.export_attempt_id] = {**identity, 'observation': facts,
            'aggregate': result.aggregate_disposition, 'fixture': fixture.execution_status,
            'oracle': sub['status'], 'oracle_issue': {k: sub[k] for k in ('location', 'reason', 'details',
                                                                         'evidence_refs') if k in sub},
            'snapshot_locations': checks['json_components'].localized_refs}
    return {'oracle_sha256': sha256(oracle_data).hexdigest(), 'spec_sha256': sha256(spec_data).hexdigest(),
            'run_record': closure.run_record_ref.id, 'snapshot': normal.final_snapshot_ref.id,
            'repository_unchanged': repo.snapshot() == before, 'cases': evidence}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--expect-oracle', choices=('pass', 'fail'), default='fail')
    args = parser.parse_args()
    with TemporaryDirectory() as temp:
        print(json.dumps(probe(Path(temp), args.expect_oracle), indent=2))
