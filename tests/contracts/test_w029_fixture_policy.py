"""The independent fixture and W027 audit retain their own operands and findings."""
from dataclasses import replace

import pytest

from docs.tasks.W027.example import publish_sample
from docs.tasks.W028.example import stage_normal
from layauto_v2.pipeline import export_core_artifacts, run_stage5, validate_core_artifacts
from layauto_v2.validation.binding import open_validation
from layauto_v2.validation.policy import all_mandatory_toy_rules
from layauto_v2.validation.result import CheckProblem


@pytest.fixture(scope='module')
def published(tmp_path_factory):
    site = stage_normal(tmp_path_factory.mktemp('fixture-policy'))
    repo, request = publish_sample(site, 'fixture-policy')
    run_stage5(repo, request)
    manifest = export_core_artifacts(repo, request.run_id, 'test')
    return site, repo, open_validation(repo, request.run_id, manifest.uri)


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
    import json

    from layauto_v2.domain.evidence import SourceFile
    from layauto_v2.validation.golden import fixture_oracle

    site, _, ctx = published
    sources = {obj.type: SourceFile(obj.uri, (site / obj.uri).read_bytes()) for obj in ctx.manifest.objects}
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
    import json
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
