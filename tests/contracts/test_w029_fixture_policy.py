"""The independent fixture and W027 audit retain their own operands and findings."""
from dataclasses import replace
from hashlib import sha256
import json

import pytest

from docs.tasks.W027.example import publish_sample
from docs.tasks.W028.example import stage_normal
from docs.tasks.W029.pm_terminal_components import source_rows
from layauto_v2.domain.evidence import SourceFile
from layauto_v2.pipeline import export_core_artifacts, run_stage5, validate_core_artifacts
from layauto_v2.validation.binding import open_validation
from layauto_v2.validation.golden import fixture_oracle
from layauto_v2.validation.policy import all_mandatory_toy_rules
from layauto_v2.validation.result import CheckProblem


@pytest.fixture(scope='module')
def published(tmp_path_factory):
    site = stage_normal(tmp_path_factory.mktemp('fixture-policy'))
    repo, request = publish_sample(site, 'fixture-policy')
    run_stage5(repo, request)
    manifest = export_core_artifacts(repo, request.run_id, 'test')
    return site, repo, open_validation(repo, request.run_id, manifest.uri)


def emitted_sources(site, ctx):
    return {obj.type: SourceFile(obj.uri, (site / obj.uri).read_bytes()) for obj in ctx.manifest.objects}


def test_independent_fixtures_preserve_local_failure_and_partial_coverage(published):
    site, repo, ctx = published
    cdl = site / 'expected/output.cdl'
    layout = site / 'expected/layout.json'
    initial, layout_bytes = cdl.read_bytes(), layout.read_bytes()
    assert initial.count(b'NFIN=5') == 1
    try:
        cdl.write_bytes(initial.replace(b'NFIN=5', b'NFIN=6'))
        layout.unlink()
        result = validate_core_artifacts(repo, ctx.record.run_id, ctx.manifest.uri)
    finally:
        cdl.write_bytes(initial)
        layout.write_bytes(layout_bytes)
    checks = {row.check_id: row for row in result.checks}
    row = checks['fixture_oracle']
    assert (result.aggregate_disposition, row.execution_status, row.coverage) == ('reject', 'fail', 'degraded')
    comparisons = row.details['comparisons']
    assert comparisons['expected/layout.json']['status'] == 'error'
    assert (comparisons['expected/output.cdl']['status'], comparisons['expected/output.cdl']['coverage']) == (
        'fail', 'degraded')
    assert row.coverage == 'degraded'
    assert comparisons['expected/layout.json']['coverage'] == 'none'
    assert comparisons['expected/output.gds']['coverage'] == 'complete'
    assert 'NFIN' in comparisons['expected/output.cdl']['reason']
    assert comparisons['expected/output.gds']['status'] == 'pass'
    assert comparisons['oracle.json']['observed']['fin_counts'] == {'MN0': 5, 'MP0': 7}
    assert all(checks[name].execution_status == 'pass' for name in (
        'geometry_readback', 'cdl_semantics', 'json_components', 'audit_readiness', 'all_mandatory_toy_rules'))


@pytest.mark.parametrize('change', ['duplicate', 'foreign_snapshot', 'unavailable'])
def test_formal_rule_audit_ref_and_coverage(published, monkeypatch, change):
    _, repo, ctx = published
    ref = ctx.record.rule_ref
    audit = repo.read(ref)
    other = replace(audit.binding.snapshot_ref, digest='0' * 64)
    from layauto_v2.repository import RepositoryConflict

    def read(selected):
        assert selected == ref
        if change == 'unavailable':
            raise RepositoryConflict('RefConflict', 'unavailable audit')
        if change == 'foreign_snapshot':
            return replace(audit, binding=replace(audit.binding, snapshot_ref=other))
        return replace(audit, checks=audit.checks[:-1] + (audit.checks[0],))

    monkeypatch.setattr(repo, 'read', read)
    with pytest.raises(CheckProblem) as failure:
        all_mandatory_toy_rules(ctx, repo)
    assert failure.value.location.startswith(ref.id)
    assert failure.value.status == ('error' if change == 'unavailable' else 'fail')


def test_fixture_error_and_output_difference_have_separate_locations(published):
    site, _, ctx = published
    sources = emitted_sources(site, ctx)
    path = site / 'expected/layout.json'
    original = path.read_bytes()
    sample = json.loads(original)
    del sample['geometry']
    try:
        path.write_text(json.dumps(sample))
        with pytest.raises(CheckProblem) as fixture:
            fixture_oracle(ctx, sources)
    finally:
        path.write_bytes(original)
    assert (fixture.value.status, fixture.value.location) == ('error', 'expected/layout.json#/geometry')
    assert fixture.value.details['comparisons']['oracle.json']['status'] == 'pass'

    actual = sources['json']
    layout = json.loads(actual.data)
    del layout['state']
    sources['json'] = SourceFile(actual.uri, json.dumps(layout).encode())
    with pytest.raises(CheckProblem) as output:
        fixture_oracle(ctx, sources)
    assert (output.value.status, output.value.location) == ('fail', actual.uri + '#/state')


@pytest.mark.parametrize(('field', 'wrong'), [('net', 'UNRELATED'), ('component', 'C_Y')])
def test_fragment_witness_checks_region_component_and_observed_net(field, wrong):
    from pathlib import Path

    from layauto_v2.domain.codec import freeze_map
    from layauto_v2.validation.fixture_layout import layout_witnesses

    sample = json.loads(Path('tests/fixtures/w003_m1/expected/layout.json').read_bytes())
    sample['occupancy_fragment_witnesses'][0][field] = wrong
    published_layout, = Path('docs/tasks/W028/sample').rglob('layout.json')
    state = freeze_map(json.loads(published_layout.read_bytes())['state'])
    with pytest.raises(CheckProblem) as problem:
        layout_witnesses(state, freeze_map(sample), 'layout.json')
    assert (problem.value.status, problem.value.location) == (
        'fail', f'expected/layout.json#/occupancy_fragment_witnesses/0/{field}')
    assert problem.value.details['actual'] == (('VSS',) if field == 'net' else 'C_VSS')
    assert any('connectivity/components/' in loc for loc in problem.value.evidence_refs)


@pytest.mark.parametrize('change', ['source-components', 'source-components-and-nodes', 'same-component-node'])
def test_oracle_reads_terminal_region_and_component_members(published, monkeypatch, change):
    site, repo, ctx = published
    original = next(obj for obj in ctx.manifest.objects if obj.type == 'json')
    document = json.loads((site / original.uri).read_bytes())
    state = document['state']
    source = source_rows(state)
    mn, mp = (source[device][1] for device in ('MN0', 'MP0'))
    if change == 'same-component-node':
        graph = state['connectivity']
        members = graph['components'][mn['component_refs'][0]['sha256']]
        li, = [node for node in members if graph['nodes'][node]['layer'] == 'LI']
        mn['node_refs'][0]['sha256'] = li
    else:
        mn['component_refs'], mp['component_refs'] = mp['component_refs'], mn['component_refs']
        if change == 'source-components-and-nodes':
            mn['node_refs'], mp['node_refs'] = mp['node_refs'], mn['node_refs']

    altered = json.dumps(document, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode()
    before = repo.snapshot()
    monkeypatch.setattr('layauto_v2.export.core.encode_layout', lambda *args: altered)
    manifest = export_core_artifacts(repo, ctx.record.run_id, change)
    obj = next(row for row in manifest.objects if row.type == 'json')
    actual = (site / obj.uri).read_bytes()
    assert actual == altered and len(actual) == original.size_bytes == obj.size_bytes
    assert sha256(actual).hexdigest() == obj.actual_byte_sha256 != original.actual_byte_sha256

    result = validate_core_artifacts(repo, ctx.record.run_id, manifest.uri)
    assert repo.snapshot() == before and result.aggregate_disposition == 'reject'
    checks = {row.check_id: row for row in result.checks}
    assert checks['json_components'].execution_status == 'fail'
    assert checks['json_components'].details['integrity']['matched'] is True
    assert all(checks[name].execution_status == 'pass' for name in (
        'geometry_readback', 'cdl_semantics', 'audit_readiness', 'all_mandatory_toy_rules'))
    assert sum(row.execution_status == 'deferred' for row in result.checks) == 5
    fixture = checks['fixture_oracle']
    assert fixture.execution_status == 'fail' and fixture.policy_disposition == 'reject'
    parts = fixture.details['comparisons']
    assert all(parts[path]['status'] == 'pass' for path in (
        'expected/output.gds', 'expected/output.cdl', 'expected/layout.json'))
    oracle = parts['oracle.json']
    assert oracle['status'] == 'fail'
    pointer = f"{obj.uri}#/state/terminals/{source['MN0'][0]}"
    assert oracle['location'] == pointer or oracle['location'].startswith(pointer + '/')
    diffs = {(row['device'], row['role']): row for row in oracle['details']['mismatches']}
    affected = ('MN0',) if change == 'same-component-node' else ('MN0', 'MP0')
    assert set(diffs) == {(device, 'S') for device in affected}

    regions = {'MN0': 'ON.S', 'MP0': 'OP.S'}
    components = {'MN0': 'C_VSS', 'MP0': 'C_VDD'}
    member_names = {'MN0': {'ON.S', 'LN', 'MN'}, 'MP0': {'OP.S', 'LP', 'MP'}}
    for device in affected:
        expected = diffs[device, 'S']['expected']
        observed = diffs[device, 'S']['actual']
        assert (expected['region'], expected['component']) == (regions[device], components[device])
        assert set(expected['members']) == member_names[device]
        other = 'MP0' if device == 'MN0' else 'MN0'
        owner = device if change == 'same-component-node' else other
        actual_region = {'source-components': regions[device], 'source-components-and-nodes': regions[other],
                         'same-component-node': 'LN'}[change]
        assert (observed['region'], observed['component']) == (actual_region, components[owner])
        assert set(observed['members']) == member_names[owner]
        assert observed['node_in_component'] is (change != 'source-components')
    for path in ('oracle.json#/terminals/', obj.uri + '#/state/connectivity/components/',
                 obj.uri + '#/state/connectivity/nodes/', obj.uri + '#/state/geometry/regions/'):
        assert any(path in ref for ref in oracle['evidence_refs'])


def test_oracle_terminal_expectation_is_independent_of_the_snapshot(published):
    site, repo, ctx = published
    path = site / 'oracle.json'
    original = path.read_bytes()
    oracle = json.loads(original)
    drains = {row['device']: row for row in oracle['terminals'] if row['role'] == 'D'}
    mn, mp = drains['MN0'], drains['MP0']
    assert mn['component'] == mp['component'] == 'C_Y' and mn['net'] == mp['net'] == 'Y'
    mn['region'], mp['region'] = mp['region'], mn['region']
    before = repo.snapshot()
    try:
        path.write_text(json.dumps(oracle), encoding='utf-8')
        result = validate_core_artifacts(repo, ctx.record.run_id, ctx.manifest.uri)
    finally:
        path.write_bytes(original)
    checks = {row.check_id: row for row in result.checks}
    assert result.aggregate_disposition == 'reject' and repo.snapshot() == before
    assert checks['json_components'].execution_status == 'pass'
    fixture = checks['fixture_oracle']
    comparison = fixture.details['comparisons']['oracle.json']
    assert fixture.execution_status == comparison['status'] == 'fail'
    diffs = {(row['device'], row['role']): row for row in comparison['details']['mismatches']}
    assert set(diffs) == {('MN0', 'D'), ('MP0', 'D')}
    for device, expected, actual in [('MN0', 'OP.D', 'ON.D'), ('MP0', 'ON.D', 'OP.D')]:
        diff = diffs[device, 'D']
        assert (diff['expected']['region'], diff['actual']['region']) == (expected, actual)
        assert diff['expected']['component'] == diff['actual']['component'] == 'C_Y'
        assert diff['actual']['node_in_component'] is True


def test_optional_recipe_and_invalid_recipe_preserve_comparison_sources(published):
    site, _, ctx = published
    sources = emitted_sources(site, ctx)
    recipe = site / 'spec.json'
    original = recipe.read_bytes()
    try:
        recipe.unlink()
        four_files = fixture_oracle(ctx, sources)
        comparison = four_files['comparisons']['oracle.json']
        assert comparison['status'] == 'pass' and comparison['coverage'] == 'complete'
        observed = comparison['observed']
        assert observed['shape_source'] == 'expected/layout.json#/geometry'
        layout_digest = sha256((site / 'expected/layout.json').read_bytes()).hexdigest()
        assert f'expected/layout.json@sha256:{layout_digest}' in four_files['source_refs']
        assert {(row['device'], row['region'], row['component'], row['net'])
                for row in observed['terminal_relations'] if row['role'] == 'B'} == {
                    ('MN0', 'BN', 'C_BN', 'VSS'), ('MP0', 'BP', 'C_BP', 'VDD')}

        malformed = b'{"shapes":[{"id":"LN","bbox":[28,30,34,55]}]}'
        recipe.write_bytes(malformed)
        with pytest.raises(CheckProblem) as failed:
            fixture_oracle(ctx, sources)
    finally:
        recipe.write_bytes(original)
    assert (failed.value.status, failed.value.coverage) == ('error', 'degraded')
    details = failed.value.details
    assert f'spec.json@sha256:{sha256(malformed).hexdigest()}' in details['source_refs']
    parts = details['comparisons']
    assert parts['oracle.json']['status'] == 'error' and parts['oracle.json']['coverage'] == 'none'
    assert parts['oracle.json']['location'].startswith('spec.json#/shapes/0')
    assert all(parts[name]['status'] == 'pass' for name in ('expected/layout.json', 'expected/output.gds',
                                                           'expected/output.cdl'))


def test_same_sized_components_compare_their_li_members(published):
    site, _, ctx = published
    sources = emitted_sources(site, ctx)
    actual = sources['json']
    document = json.loads(actual.data)
    state = document['state']
    terminals = source_rows(state)
    graph = state['connectivity']
    li = []
    for device in ('MN0', 'MP0'):
        row = terminals[device][1]
        members = graph['components'][row['component_refs'][0]['sha256']]
        assert len(members) == 3 and row['node_refs'][0]['sha256'] in members
        index, = [i for i, node in enumerate(members) if graph['nodes'][node]['layer'] == 'LI']
        li.append((members, index))
    (mn, i), (mp, j) = li
    mn[i], mp[j] = mp[j], mn[i]
    sources['json'] = SourceFile(actual.uri, json.dumps(document).encode())
    with pytest.raises(CheckProblem) as failed:
        fixture_oracle(ctx, sources)
    oracle = failed.value.details['comparisons']['oracle.json']
    assert oracle['status'] == 'fail'
    assert oracle['location'] == actual.uri + '#/state/connectivity/components'


def test_unknown_oracle_component_points_to_the_expectation(published):
    site, _, ctx = published
    sources = emitted_sources(site, ctx)
    path = site / 'oracle.json'
    original = path.read_bytes()
    oracle = json.loads(original)
    index, = [i for i, terminal in enumerate(oracle['terminals'])
              if (terminal['device'], terminal['role']) == ('MN0', 'S')]
    oracle['terminals'][index]['component'] = 'C_UNKNOWN'
    try:
        path.write_text(json.dumps(oracle), encoding='utf-8')
        with pytest.raises(CheckProblem) as failed:
            fixture_oracle(ctx, sources)
    finally:
        path.write_bytes(original)
    parts = failed.value.details['comparisons']
    assert (parts['oracle.json']['status'], parts['oracle.json']['location']) == (
        'error', f'oracle.json#/terminals/{index}/component')
    assert all(parts[name]['status'] == 'pass' for name in ('expected/output.gds', 'expected/output.cdl',
                                                           'expected/layout.json'))
