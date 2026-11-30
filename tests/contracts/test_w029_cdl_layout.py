"""Exercise independent CDL and JSON readers with parseable, localized differences."""
from hashlib import sha256
import json

import pytest

from docs.tasks.W027.example import publish_sample
from docs.tasks.W028.example import stage_normal
from layauto_v2.domain.evidence import SourceFile
from layauto_v2.pipeline import export_core_artifacts, run_stage5, validate_core_artifacts
from layauto_v2.validation.binding import open_validation
from layauto_v2.validation.cdl import cdl_semantics, fixture_cdl
from layauto_v2.validation.layout import json_components, read_layout
from layauto_v2.validation.result import CheckProblem


@pytest.fixture(scope='module')
def exported(tmp_path_factory):
    site = stage_normal(tmp_path_factory.mktemp('w029-cdl-layout'))
    repo, request = publish_sample(site, 'cdl-layout-readback')
    run_stage5(repo, request)
    marker = export_core_artifacts(repo, request.run_id, 'reader-tests')
    ctx = open_validation(repo, request.run_id, marker.uri)
    sources = {row.type: SourceFile(row.uri, (site / row.uri).read_bytes()) for row in marker.objects}
    return ctx, sources, repo


@pytest.mark.parametrize(('before', 'after', 'field'), [
    (b'A Y VSS VDD', b'Y A VSS VDD', '/pins'),
    (b'MN0 Y A VSS VSS', b'MN0 Y A VSS VDD', '/MN0/terminals/B'),
    (b'TOY_N', b'TOY_P', '/MN0/model'),
    (b'NFIN=5', b'NFIN=6', '/MN0/parameters/NFIN'),
    (b'M=1', b'M=2', '/MN0/parameters/M'),
    (b'W=2n', b'W=3n', '/MN0/parameters/W'),
])
def test_cdl_semantic_fail_has_file_and_frozen_operand(exported, before, after, field):
    ctx, sources, _ = exported
    raw = sources['cdl']
    changed = SourceFile(raw.uri, raw.data.replace(before, after, 1))
    with pytest.raises(CheckProblem) as failed:
        cdl_semantics(ctx, changed)
    problem = failed.value
    assert problem.status == 'fail' and problem.details['field'].endswith(field)
    assert problem.location.startswith(raw.uri + ':')
    assert problem.evidence_refs[0].startswith(ctx.record.final_snapshot_ref.id + '#/state/current/cells/0/')
    with pytest.raises(CheckProblem) as golden:
        fixture_cdl(ctx, changed, SourceFile('golden.cdl', raw.data))
    assert golden.value.evidence_refs[0].startswith('golden.cdl:')


def test_cdl_ignores_format_and_reads_all_parameters(exported):
    ctx, sources, _ = exported
    raw = sources['cdl']
    changed = SourceFile(raw.uri, b'* test comment\n' + raw.data.replace(b'M=1 L=4n', b'L=4n    M=1'))
    fields = cdl_semantics(ctx, changed)['fields']
    for device, expected_count in (('MN0', '5'), ('MP0', '7')):
        params = {field.split('/')[-1]: value for field, value in fields.items() if f'/{device}/parameters/' in field}
        assert set(params) == {'NFIN', 'NF', 'M', 'W', 'L', 'VT'}
        assert params['NFIN']['value'] == expected_count


@pytest.mark.parametrize(('path', 'new'), [
    (('version',), False),
    (('state', 'occupancy', 0, 'record_id'), 'dangling-record'),
    (('state', 'occupancy', 0, 'rect', 0), 987),
    (('linkage', 'snapshot_run_id'), 'wrong-owner'),
    (('linkage', 'run_record_ref', 'digest'), '0' * 64),
    (('binding', 'sources', 'source.cdl'), '0' * 64),
    (('lifecycle', 'status'), 'violation'),
])
def test_json_mismatch_points_to_exact_value(exported, path, new):
    ctx, sources, repo = exported
    audit = repo.read(ctx.record.rule_ref)
    raw = sources['json']
    layout = json.loads(raw.data)
    node = layout
    for key in path[:-1]:
        node = node[key]
    node[path[-1]] = new
    changed = SourceFile(raw.uri, json.dumps(layout).encode())
    with pytest.raises(CheckProblem) as failed:
        json_components(ctx, changed, audit)
    assert failed.value.status == 'fail'
    assert failed.value.location == raw.uri + '#/' + '/'.join(map(str, path))
    assert failed.value.evidence_refs


def test_json_components_and_last_fragment_read_from_disk(exported):
    ctx, sources, repo = exported
    audit = repo.read(ctx.record.rule_ref)
    raw = sources['json']
    result = json_components(ctx, raw, audit)
    layout = read_layout(raw)
    assert set(result['components']) == set(ctx.snapshot.state) == set(layout['state'])
    fragment, = (row for row in layout['state']['occupancy']
                 if (row['layer'], row['view'], row['indices']) == ('M1', 'drawn', [2, 2]))
    x0, y0, x1, y1 = fragment['rect']
    assert (x1-x0) * (y1-y0) == 130
    assert layout['state']['geometry']['records'][fragment['record_id']]['source']['byte_offset'] == 2352


@pytest.mark.parametrize('raw', [b'{"k":1,"k":1}', b'{"v":NaN}', b'{"z":', bytes([255])])
def test_json_parse_failures_are_errors(raw):
    with pytest.raises(CheckProblem) as failed:
        read_layout(SourceFile('bad.json', raw))
    assert failed.value.status == 'error' and failed.value.location.startswith('bad.json')

def test_json_with_matching_digest_but_wrong_version_reaches_public_validation(exported, monkeypatch):
    ctx, sources, repo = exported
    doc = json.loads(sources['json'].data)
    expected = ctx.snapshot.version
    doc['version'] = expected + 1
    changed = json.dumps(doc, separators=(',', ':')).encode()
    before = repo.snapshot()
    with monkeypatch.context() as patch:
        patch.setattr('layauto_v2.export.core.encode_layout', lambda *args: changed)
        published = export_core_artifacts(repo, ctx.record.run_id, 'wrong-version')
    obj, = (r for r in published.objects if r.type == 'json')
    actual = (ctx.site_parent / obj.uri).read_bytes()
    assert (len(actual), sha256(actual).hexdigest()) == (obj.size_bytes, obj.actual_byte_sha256)
    result = validate_core_artifacts(repo, ctx.record.run_id, published.uri)
    rows = {r.check_id: r for r in result.checks}
    failed = rows['json_components']
    assert failed.execution_status == 'fail' and failed.policy_disposition == 'reject'
    assert failed.localized_refs == (obj.uri + '#/version',)
    assert failed.details['integrity']['matched'] is True
    assert (failed.details['expected'], failed.details['actual']) == (expected, expected + 1)
    assert result.aggregate_disposition == 'reject' and result.stage_failure
    # The fixture layout only specifies selected physical/semantic witnesses;
    # the product's snapshot version belongs to the full JSON component check.
    assert all(rows[key].execution_status == 'pass' for key in (
        'fixture_oracle', 'geometry_readback', 'cdl_semantics', 'audit_readiness', 'all_mandatory_toy_rules'))
    assert repo.snapshot() == before
