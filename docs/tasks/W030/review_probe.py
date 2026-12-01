"""Inspect the delivered files; optionally exercise independent public API counterexamples."""
import argparse
from collections import Counter
from dataclasses import replace
from fractions import Fraction
from hashlib import sha256
import json
from pathlib import Path
import struct
from tempfile import TemporaryDirectory


def digest(data):
    return sha256(data).hexdigest()


def read_json(path):
    return json.loads(path.read_bytes())


def table(text):
    return [line[2:-2].split(' | ') for line in text.splitlines() if line.startswith('| ') and line.endswith(' |')]


def observed_files(site, receipt):
    observed = {}
    for file in receipt['reports']:
        path = site / file['uri']
        assert file['required'] is True
        if file['status'] == 'written':
            raw = path.read_bytes()
            assert (len(raw), digest(raw)) == (file['size_bytes'], file['actual_byte_sha256'])
            observed[file['role']] = {'size_bytes': len(raw), 'sha256': digest(raw)}
        else:
            assert file['status'] == 'failed' and path.is_dir() and file['reason']
            observed[file['role']] = {'reason': file['reason'], 'uri': file['uri']}
    return observed


def captured(site, summary):
    fixture = Path(__file__).resolve().parents[3] / 'tests/fixtures/w003_m1'
    paths = {}
    for uri, info in summary['captured_inputs'].items():
        key = 'fixture' if 'fixture' in info else 'sample'
        relative = Path(info[key])
        assert not relative.is_absolute() and '..' not in relative.parts, (uri, relative)
        path = (fixture if key == 'fixture' else site) / relative
        data = path.read_bytes()
        assert (len(data), digest(data)) == (info['size_bytes'], info['sha256'])
        paths[uri] = path
    return paths


def wire_ref(ref):
    return ':'.join(ref[k] for k in ('kind', 'run_id', 'digest'))


def source_geometry(path):
    stream = path.read_bytes()
    xs, ys = [], []
    offset = count = 0
    while offset < len(stream):
        length, kind = struct.unpack_from('>HH', stream, offset)
        assert length >= 4 and offset + length <= len(stream)
        if kind == 0x1003:  # XY (signed 32-bit integers)
            xy = list(struct.iter_unpack('>ii', stream[offset + 4:offset + length]))
            xs.extend(x for x, y in xy)
            ys.extend(y for x, y in xy)
            count += 1
        elif kind == 0x0305:  # UNITS, second REAL8 is metres/DBU
            unit_word = stream[offset + 12:offset + 20]
            mantissa = int.from_bytes(unit_word[1:], 'big')
            tick = Fraction(mantissa, 2**56) * Fraction(16) ** ((unit_word[0] & 127) - 64)
            assert unit_word[0] < 128 and tick > 0
        offset += length
    return [min(xs), min(ys), max(xs), max(ys)], count, tick


def compare_views(site, name, paths, sources):
    from layauto_v2.domain.publication_codec import decode_record

    receipt = read_json(site / f'{name}.reporting.json')
    files = observed_files(site, receipt)
    human, machine = (site / file['uri'] for file in receipt['reports'])
    md, report = human.read_text(encoding='utf-8'), read_json(machine)
    rows = table(md)
    val_path = site / f'{name}.validation.json'
    val = read_json(val_path)
    identity = digest(val_path.read_bytes())
    assert identity == receipt['validation_sha256'] == report['validation_sha256'] and identity in md
    assert report['validation'] == val and receipt['validation_failure'] == val['stage_failure']
    assert receipt['execution_status'] == 'pass' and receipt['stage_failure'] is None
    assert receipt['validation_disposition'] == val['aggregate_disposition']
    assert f"**{val['aggregate_disposition']}**" in md
    marker = val['manifest_ref']
    disk_marker = site / marker['uri']
    manifest = read_json(disk_marker)
    assert report['manifest'] == manifest and digest(disk_marker.read_bytes()) == marker['sha256']
    assert marker['sha256'] in md and marker['uri'] in md
    by_kind = {}
    for obj in manifest['objects']:
        assert [obj['type'], obj['uri'], str(obj['size_bytes']), obj['actual_byte_sha256']] in rows
        data = (site / obj['uri']).read_bytes()
        assert (len(data), digest(data)) == (obj['size_bytes'], obj['actual_byte_sha256'])
        by_kind[obj['type']] = data
    layout = json.loads(by_kind['json'])
    run = report['run']
    assert run['version'] == layout['version'] == 0 and run['ordered_commit_ids'] == []
    assert all(ref in run.values() and ref in md for ref in sources)
    record = decode_record(sources[run['run_record_ref']].read_bytes())
    planning = decode_record(sources[run['planning_ref']].read_bytes())
    rules = decode_record(sources[run['rule_ref']].read_bytes())
    assert run['status'] == record.status == 'no_change' and list(record.ordered_commit_ids) == []
    assert run['final_snapshot_ref'] == wire_ref(manifest['final_snapshot_ref']) == wire_ref(val['final_snapshot_ref'])
    assert run['run_record_ref'] == wire_ref(manifest['run_record_ref']) == wire_ref(val['run_record_ref'])
    assert len(planning.observations) == report['planning']['observations']
    for dev in report['devices']:
        idx = int(dev['planning_observation_ref'].rsplit('/', 1)[1])
        observation = planning.observations[idx]
        assert dev['name'] == observation['object_ids'][1]
        assert (dev['current_fin'], dev['target_fin']) == tuple(observation['facts'][k]['exact'] for k in ('current', 'target'))
        assert [dev['name'], str(dev['current_fin']), str(dev['target_fin'])] in [row[:3] for row in rows]
        for key in ('current', 'target'):
            source = dev[key + '_source']
            token = paths[source['uri']].read_text().splitlines()[source['line'] - 1][source['column'] - 1:].split()[0]
            assert token == f"NFIN={dev[key + '_fin']}"
    assert report['planning']['candidate_selection'] is None and report['planning']['differences'] == []
    assert all(v == 0 and f'{k}=0' in md for k, v in report['changes']['committed'].items())
    assert len(report['rules']) == len(rules.checks) == 10
    for row, check in zip(report['rules'], rules.checks):
        assert (row['id'], row['status']) == (check['id'], check['status'])
        assert [check['id'], check['status'], check['source']['uri'] + '#' + check['source']['field']] in rows
    counts = Counter(check['execution_status'] for check in val['checks'])
    assert counts == report['check_counts']
    for check in val['checks']:
        values = [check[k] for k in ('check_id', 'execution_status', 'coverage', 'finding_severity',
                                      'policy_disposition', 'runtime_ms', 'return_code', 'reason')]
        assert [('—' if v is None else str(v)) for v in values] in rows
    input_shas = {row['uri']: row['sha256'] for row in report['inputs']['files']}
    assert input_shas == {uri: digest(p.read_bytes()) for uri, p in paths.items()}
    assert all([uri, h] in rows for uri, h in input_shas.items())
    gds = report['inputs']['gds']
    bounds, count, tick = source_geometry(paths[gds['source']['uri']])
    assert gds['bbox_source_ticks'] == bounds == [0, 0, 160, 200] and gds['record_count'] == count == 40
    assert gds['encoded_tick_metres'] == str(tick) and gds['source']['sha256'] == input_shas[gds['source']['uri']]
    assert '(0, 0, 160, 200)' in md and str(tick) in md and gds['geometry_ref'] in md
    assert input_shas[val['policy_ref']['uri']] == val['policy_ref']['sha256']
    assert report['inputs']['command'] is None and report['artifact_generation_time'] is None
    assert report['terminal_publication'] == 'pending' and '`pending`' in md
    coverage = report['coverage']
    state = layout['state']
    assert coverage['local_drawn'] == len(state['geometry']['records']) == 40
    assert coverage['local_connector_edges'] == len(state['connectivity']['edges']) == 8
    assert coverage['local_physical_components'] == len(state['connectivity']['components']) == 6
    assert (coverage['net_regions'], coverage['device_regions']) == (8, 2)
    body = coverage['body']
    assert body['local_graph_union'] == state['body']['local_graph_union'] is False
    assert body['production_matched_body_evidence'] is False and body['lvs_status'] == 'not_run'
    assert body['read_only'] is True and body['exported'] is False
    ctx = read_json(paths['body/context.json'])
    assert body['context_associations'] == len(ctx['associations']) == 2
    assert body['external_shapes'] == len(ctx['shapes']) == 6
    for p in body['paths']:
        assert any(row[:5] == [p[k] for k in ('device', 'local_body_id', 'external_body_id', 'tap_id', 'external_rail_id')]
                   for row in rows)
    ann = state['annotation']
    assert coverage['annotation']['classification_counts'] == Counter(r['classification'] for r in ann['classifications'])
    for r in ann['coverage']:
        areas = [str(Fraction(int(r[k]['numerator']), int(r[k]['denominator'])))
                 for k in ('covered_area', 'uncovered_area', 'conflict_area')]
        assert [r['layer'], *areas, r['unit']] in rows
    opts = {'reports': files, 'checks': dict(counts), 'validation': identity,
            'manifest': digest(disk_marker.read_bytes()), 'body_associations': body['context_associations'],
            'gds_source_bbox_ticks': bounds, 'gds_encoded_metres_per_tick': str(tick)}
    if name == 'wrong-cdl':
        fields = next(c for c in val['checks'] if c['check_id'] == 'cdl_semantics')
        golden = next(c for c in val['checks'] if c['check_id'] == 'fixture_oracle')
        assert (fields['execution_status'], golden['execution_status']) == ('fail', 'fail')
        assert by_kind['cdl'].splitlines()[1][22:].startswith(b'NFIN=6 ')
        assert fields['details']['expected']['value'] == '5' and fields['details']['actual']['value'] == '6'
        where, = fields['localized_refs']
        assert where.endswith('/output.cdl:2:23') and where in md
        assert where == golden['details']['comparisons']['expected/output.cdl']['location']
        assert val['stage_failure']['code'] in md
        assert any('期望 5' in line and '实读 6' in line for line in md.splitlines())
        opts['original_failure'] = val['stage_failure']['code']
        opts['where'] = where
    return opts


def from_disk(site):
    summary = read_json(site / 'cases.json')
    paths = captured(site, summary)
    sources = {ref: site / path for ref, path in summary['source_files'].items()}
    for ref, path in sources.items():
        assert digest(path.read_bytes()) == ref.rsplit(':', 1)[1]
    output = {name: compare_views(site, name, paths, sources) for name in ('normal', 'wrong-cdl')}
    partial = read_json(site / 'write-failure.reporting.json')
    files = observed_files(site, partial)
    assert files['human_report'] == output['normal']['reports']['human_report']
    assert partial['validation_sha256'] == output['normal']['validation']
    assert partial['validation_disposition'] == 'requires_review' and partial['disposition'] == 'reject'
    assert partial['execution_status'] == 'error' and partial['validation_failure'] is None
    err = partial['stage_failure']
    assert err['stage'] == '6.reporting' and err['localized_refs'] == [files['machine_report']['uri']]
    assert err['completed_refs'][-1].endswith(files['human_report']['sha256'])
    for key, before in summary['frozen_bytes_before_and_after'].items():
        path = sources.get(key, site / key)
        data = path.read_bytes()
        assert (len(data), digest(data)) == (before['size_bytes'], before['sha256'])
    return {**output, 'partial': {'reports': files, 'failure': err['code']}, 'input_files': len(paths),
            'frozen_records': len(sources)}


def public_probe(parent):
    from docs.tasks.W027.example import publish_sample
    from docs.tasks.W028.example import stage_normal
    from layauto_v2.pipeline import export_core_artifacts, report_failure, run_stage5, validate_core_artifacts
    from layauto_v2.reporting import ReportingPrerequisiteError

    site = stage_normal(parent)
    repo, request = publish_sample(site, 'independent-w030')
    run_stage5(repo, request)
    before = repo.snapshot()
    manifest = export_core_artifacts(repo, request.run_id, 'reader-error')
    gds, = (obj for obj in manifest.objects if obj.type == 'gds')
    missing = site / gds.uri
    missing.rename(missing.with_suffix('.held'))
    val = validate_core_artifacts(repo, request.run_id, manifest.uri)
    row, = (r for r in val.checks if r.check_id == 'geometry_readback')
    assert row.execution_status == 'error' and 'expected' not in row.details and 'actual' not in row.details
    assert val.stage_failure.code == 'REQUIRED_READER_ERROR'
    receipt = report_failure(repo, request.run_id, manifest.uri, val, val.stage_failure, 'missing')
    assert receipt.execution_status == 'pass' and receipt.validation_disposition == 'reject'
    human, machine = (site / f.uri for f in receipt.reports)
    assert read_json(machine)['validation'] == json.loads(val.to_bytes())
    assert row.localized_refs[0] in human.read_text() and val.stage_failure.code in human.read_text()

    # Same run, manifest, policy URI and policy SHA. Point the policy to an in-document field.
    localized = replace(val, policy_ref=replace(val.policy_ref, field='/deferred/0'))
    try:
        report_failure(repo, request.run_id, manifest.uri, localized, localized.stage_failure, 'wrong-policy')
    except ReportingPrerequisiteError as exc:
        assert exc.location == '/validation/policy_ref'
        refusal = {'code': exc.code, 'field': exc.location}
    else:
        raise AssertionError('different policy reference accepted')
    assert not list(site.rglob('wrong-policy'))
    assert repo.snapshot() == before
    return {'validation_failure': val.stage_failure.code, 'location': row.localized_refs[0],
            'checks': dict(Counter(r.execution_status for r in val.checks)),
            'report_status': receipt.execution_status, 'policy_ref_refusal': refusal}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('sample', type=Path, nargs='?')
    parser.add_argument('--public', action='store_true')
    opts = parser.parse_args()
    result = {}
    if opts.sample:
        result['disk'] = from_disk(opts.sample)
    if opts.public:
        with TemporaryDirectory() as temp:
            result['public'] = public_probe(Path(temp))
    if not result:
        parser.error('supply a sample directory and/or --public')
    print(json.dumps(result, indent=2, ensure_ascii=False))
