"""W029 geometry contracts using real published files and independent stream observations."""
from collections import Counter
from fractions import Fraction
from hashlib import sha256
import struct

import pytest

from docs.tasks.W027.example import publish_sample, stage_sample
from docs.tasks.W028.pm_output_ticks import check_scale, read_stream
from layauto_v2.domain.evidence import SourceFile
from layauto_v2.pipeline import export_core_artifacts, run_stage5
from layauto_v2.validation.binding import open_validation
from layauto_v2.validation.gds import fixture_geometry, geometry_readback
from layauto_v2.validation.result import CheckProblem
from w005_cases import read_json, rebind, write_json


@pytest.fixture(scope='module')
def fractional(tmp_path_factory):
    site = stage_sample(tmp_path_factory.mktemp('w029-gds'), 'normal')
    path = site / 'export_policy.json'
    policy = read_json(path)
    policy['gds_tick_nm'] = {'numerator': '1', 'denominator': '3'}
    write_json(path, policy)
    rebind(site)
    repo, request = publish_sample(site, 'fractional')
    run_stage5(repo, request)
    manifest = export_core_artifacts(repo, request.run_id, 'normal')
    ctx = open_validation(repo, request.run_id, manifest.uri)
    obj, = [item for item in manifest.objects if item.type == 'gds']
    return site, repo, ctx, SourceFile(obj.uri, (site / obj.uri).read_bytes())


def test_one_third_nm_preserves_all_physical_coordinates(fractional):
    from layauto_v2.pipeline import validate_core_artifacts

    site, repo, ctx, source = fractional
    before = repo.snapshot()
    result = validate_core_artifacts(repo, ctx.record.run_id, ctx.manifest.uri)
    assert result.aggregate_disposition == 'requires_review'
    assert all(check.execution_status == 'pass' for check in result.checks
               if check.check_id in ('geometry_readback', 'fixture_oracle'))
    source_top, _, original = read_stream((site / 'source.gds').read_bytes())
    top, units, actual = read_stream(source.data)
    assert top == source_top == 'INV_M1_SYNTH' and len(actual) == len(original) == 40
    check_scale(units[0], Fraction(1, 3000))
    check_scale(units[1], Fraction(1, 3_000_000_000))
    physical = Counter((layer, datatype, tuple(Fraction(v, 3) for v in xy)) for layer, datatype, xy in actual)
    assert physical == Counter(original)
    assert physical[9, 0, (0, 48, 45, 48, 45, 58, 0, 58, 0, 48)] == 1
    assert before == repo.snapshot()


def test_shorter_m1_with_published_digest_is_located(fractional, monkeypatch):
    from layauto_v2.pipeline import validate_core_artifacts

    site, repo, ctx, source = fractional
    # The format profile represents 1 nm with three output ticks.
    correct = struct.pack('>10i', 0, 144, 135, 144, 135, 174, 0, 174, 0, 144)
    wrong = struct.pack('>10i', 0, 144, 132, 144, 132, 174, 0, 174, 0, 144)
    assert source.data.count(correct) == 1
    changed = source.data.replace(correct, wrong)
    before = repo.snapshot()
    monkeypatch.setattr('layauto_v2.export.core.encode_gds', lambda *_: changed)
    manifest = export_core_artifacts(repo, ctx.record.run_id, 'short-metal')
    obj, = [item for item in manifest.objects if item.type == 'gds']
    disk = (site / obj.uri).read_bytes()
    assert disk == changed and (len(disk), sha256(disk).hexdigest()) == (obj.size_bytes, obj.actual_byte_sha256)
    result = validate_core_artifacts(repo, ctx.record.run_id, manifest.uri)
    checks = {item.check_id: item for item in result.checks}
    assert result.aggregate_disposition == 'reject' and result.stage_failure
    assert checks['geometry_readback'].execution_status == checks['fixture_oracle'].execution_status == 'fail'
    assert checks['geometry_readback'].reason == 'GDS boundary multiset differs'
    # Verify that the saved record explains both the actual XY and the lost frozen shape.
    description = result.to_bytes().decode()
    assert obj.uri + '#byte=' + str(disk.index(wrong)) in description
    assert ctx.record.final_snapshot_ref.id + '#/state/geometry/records/' in description
    assert all(checks[key].execution_status == 'pass'
               for key in ('cdl_semantics', 'json_components', 'audit_readiness', 'all_mandatory_toy_rules'))
    assert before == repo.snapshot()


@pytest.mark.parametrize('unit', (0, 1))
def test_one_ulp_difference_fails_each_unit_binding(fractional, unit):
    _, _, ctx, source = fractional
    _, units, _ = read_stream(source.data)
    payload = source.data.index(b''.join(units))
    data = bytearray(source.data)
    data[payload + unit * 8 + 7] ^= 1
    with pytest.raises(CheckProblem) as info:
        geometry_readback(ctx, SourceFile(source.uri, bytes(data)))
    assert info.value.status == 'fail' and info.value.details['parser_code'] == 'UnitScaleMismatch'
    assert ('metres_per_tick' if unit else 'user_units_per_tick') in info.value.reason


def test_multiplicity_top_datatype_and_order_are_independent_observations(fractional):
    site, _, ctx, source = fractional
    correct = struct.pack('>10i', 0, 144, 135, 144, 135, 174, 0, 174, 0, 144)
    xy_offset = source.data.index(correct)
    boundary = source.data[xy_offset - 20:xy_offset + 44]
    assert len(boundary) == 64 and boundary[:4] == bytes.fromhex('00040800')
    reversed_points = struct.pack('>10i', 0, 144, 0, 174, 135, 174, 135, 144, 0, 144)
    variants = [
        (source.data.replace(b'INV_M1_SYNTH', b'INV_M1_OTHER'), 'GDS top differs'),
        (source.data.replace(boundary, boundary * 2), 'GDS boundary multiset differs'),
        (source.data.replace(boundary, boundary[:14] + b'\x00\x01' + boundary[16:]), 'undeclared BOUNDARY'),
        (source.data.replace(correct, reversed_points), 'GDS boundary multiset differs'),
    ]
    for data, reason in variants:
        with pytest.raises(CheckProblem) as info:
            geometry_readback(ctx, SourceFile(source.uri, data))
        assert info.value.status == 'fail' and reason in info.value.reason
    # Golden comparison ignores winding after the reader proves each closed rectangle.
    golden = SourceFile('expected/output.gds', (site / 'expected/output.gds').read_bytes())
    assert fixture_geometry(ctx, SourceFile(source.uri, variants[-1][0]), golden)
