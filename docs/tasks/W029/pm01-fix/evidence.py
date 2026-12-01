"""Replay both published W029 probes and preserve the public check records.

PYTHONPATH=.:tests/contracts python -B docs/tasks/W029/pm01-fix/evidence.py WORK OUTPUT
Run from the tested checkout. WORK and OUTPUT are new directories. WORK retains
all published artifacts and both staged sites for further independent inspection.
"""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import platform
import subprocess
from time import perf_counter
from unittest.mock import patch

from docs.tasks.W029 import example, pm_terminal_components
from layauto_v2.domain.artifacts import ArtifactManifest
from layauto_v2.pipeline import validate_core_artifacts
from layauto_v2.validation import ValidationResult


LOCAL = ('geometry_readback', 'cdl_semantics', 'json_components', 'fixture_oracle',
         'audit_readiness', 'all_mandatory_toy_rules')
DEFERRED = ('calibre_drc', 'calibre_lvs', 'production_downstream_open_syntax',
            'virtuoso_dry_run', 'virtuoso_readback')
FIXTURES = ('expected/output.gds', 'expected/output.cdl', 'expected/layout.json', 'oracle.json')


def observed_files(site, result):
    raw = (site / result.manifest_ref.uri).read_bytes()
    assert sha256(raw).hexdigest() == result.manifest_ref.sha256
    marker = ArtifactManifest.from_bytes(raw)
    assert marker.final_snapshot_ref == result.final_snapshot_ref and marker.run_record_ref == result.run_record_ref
    files = {}
    for item in marker.objects:
        observed = {'uri': item.uri, 'declared_size': item.size_bytes, 'declared_sha256': item.actual_byte_sha256}
        try:
            data = (site / item.uri).read_bytes()
        except FileNotFoundError:
            assert marker.export_attempt_id == 'missing-gds' and item.type == 'gds'
            observed['observation'] = 'missing'
        else:
            digest = sha256(data).hexdigest()
            assert (len(data), digest) == (item.size_bytes, item.actual_byte_sha256)
            observed.update(observation='matched', actual_size=len(data), actual_sha256=digest)
        files[item.type] = observed
    return files


def verify_swaps(site, case, comparison):
    oracle = json.loads((site / 'oracle.json').read_bytes())
    components = {row['id']: set(row['regions']) for row in oracle['components']}
    sources = {row['device']: row for row in oracle['terminals'] if row['role'] == 'S'}
    diffs = {row['device']: row for row in comparison['details']['mismatches']}
    assert set(diffs) == set(sources) == {'MN0', 'MP0'}
    for name, other in (('MN0', 'MP0'), ('MP0', 'MN0')):
        delta = diffs[name]
        expected, actual = delta['expected'], delta['actual']
        assert delta['role'] == 'S'
        assert (expected['region'], expected['component']) == (sources[name]['region'], sources[name]['component'])
        assert set(expected['members']) == components[sources[name]['component']]
        assert actual['component'] == sources[other]['component']
        assert set(actual['members']) == components[sources[other]['component']]
        node_owner = other if case == 'swapped-node-and-component' else name
        assert actual['region'] == sources[node_owner]['region']
        assert actual['node_in_component'] == (node_owner == other)


def summarize(result, site, wire_path):
    wire = result.to_bytes()
    assert ValidationResult.from_bytes(wire) == result
    doc = json.loads(wire)
    checks = {row['check_id']: row for row in doc['checks']}
    assert len(doc['checks']) == 11 and set(checks) == set(LOCAL + DEFERRED)
    case = Path(result.manifest_ref.uri).parent.name
    terminal_swap = case in ('swapped', 'swapped-node-and-component')
    statuses = {key: 'pass' for key in LOCAL} | {key: 'deferred' for key in DEFERRED}
    expected_parts = dict.fromkeys(FIXTURES, 'pass')
    if terminal_swap:
        statuses.update(json_components='fail', fixture_oracle='fail')
        expected_parts['oracle.json'] = 'fail'
    elif case == 'missing-gds':
        statuses.update(geometry_readback='error', fixture_oracle='error')
        expected_parts['expected/output.gds'] = 'error'
    elif case == 'wrong-cdl':
        statuses.update(cdl_semantics='fail', fixture_oracle='fail')
        expected_parts['expected/output.cdl'] = 'fail'
    else:
        assert case == 'normal'
    actual_statuses = {k: v['execution_status'] for k, v in checks.items()}
    assert actual_statuses == statuses
    assert result.aggregate_disposition == ('requires_review' if case == 'normal' else 'reject')
    parts = checks['fixture_oracle']['details']['comparisons']
    assert {k: v['status'] for k, v in parts.items()} == expected_parts
    if terminal_swap:
        verify_swaps(site, case, parts['oracle.json'])
        wire_path.write_bytes(wire)
        assert ValidationResult.from_bytes(wire_path.read_bytes()) == result
    evidence = {
        'manifest': doc['manifest_ref'], 'run_record': result.run_record_ref.id,
        'snapshot': result.final_snapshot_ref.id, 'aggregate': result.aggregate_disposition,
        'record': 'records/' + wire_path.name if terminal_swap else None,
        'record_sha256': sha256(wire).hexdigest(),
        'objects': observed_files(site, result), 'checks': actual_statuses,
        'fixture_parts': {k: {key: value for key, value in v.items() if key != 'observed'} for k, v in parts.items()},
        'failure_locations': {k: v['localized_refs'] for k, v in checks.items() if v['execution_status'] in ('fail', 'error')},
    }
    if case == 'normal' and result.run_id == 'pm-w029-terminal':
        oracle = parts['oracle.json']['observed']
        evidence['normal_terminal_relations'] = oracle['terminal_relations']
        evidence['shape_source'] = oracle['shape_source']
    return evidence


def collect(work, output):
    started = perf_counter()
    source = subprocess.check_output(['git', 'rev-parse', 'HEAD'], text=True).strip()
    assert Path(validate_core_artifacts.__code__.co_filename).resolve() == Path('layauto_v2/pipeline.py').resolve()
    work.mkdir(parents=True)
    output.mkdir(parents=True)
    records = output / 'records'
    records.mkdir()
    evidence = {}
    for name, module, probe in (('pm', pm_terminal_components, pm_terminal_components.run),
                                ('cdl', example, example.generate)):
        parent = work / name
        parent.mkdir()
        cases = {}
        def retain(repo, run_id, uri):
            result = validate_core_artifacts(repo, run_id, uri)
            case = Path(uri).parent.name
            cases[case] = summarize(result, parent / 'input', records / f'{name}-{case}.json')
            return result

        start = perf_counter()
        with patch.object(module, 'validate_core_artifacts', retain):
            summary = probe(parent)
        assert summary['repository_unchanged'] and set(cases) == set(summary['cases'])
        if name == 'pm':
            for case, observations in cases.items():
                observations['terminal_sources'] = summary['cases'][case]['terminal_sources']
        evidence[name] = {'seconds': round(perf_counter() - start, 6), 'cases': cases, 'repository_unchanged': True}
    return {'source_commit': source,
            'python': platform.python_version(), 'command': __doc__.splitlines()[2],
            'seconds': round(perf_counter() - started, 6), 'probes': evidence}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('work', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    proof = collect(args.work.resolve(), args.output.resolve())
    (args.output / 'results.json').write_text(json.dumps(proof, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
