"""The same published set remains actionable after one object becomes unavailable or corrupt."""
import json
from hashlib import sha256

import pytest

from docs.tasks.W027.example import publish_sample, stage_sample
from layauto_v2.pipeline import export_core_artifacts, run_stage5, validate_core_artifacts
from layauto_v2.validation import ValidationResult


@pytest.fixture(scope='module')
def closed(tmp_path_factory):
    site = stage_sample(tmp_path_factory.mktemp('w029-readback'), 'normal')
    repo, request = publish_sample(site, 'readback')
    run_stage5(repo, request)
    return site, repo, request.run_id


@pytest.mark.parametrize(('damage', 'status', 'matched'), [
    ('missing', 'error', None), ('changed', 'fail', False), ('short', 'fail', False),
    ('unparseable', 'error', True),
])
def test_post_publication_failure_is_local(closed, monkeypatch, damage, status, matched):
    site, repo, run_id = closed
    if damage == 'unparseable':
        monkeypatch.setattr('layauto_v2.export.core.encode_gds', lambda *_: b'\x00\x06')
    manifest = export_core_artifacts(repo, run_id, damage)
    obj, = (o for o in manifest.objects if o.type == 'gds')
    path = site / obj.uri
    if damage == 'missing':
        path.unlink()
    elif damage in ('short', 'changed'):
        data = path.read_bytes()
        path.unlink()
        path.write_bytes(data[:-1] if damage == 'short' else b'\xff' + data[1:])
    before = repo.snapshot()
    record = validate_core_artifacts(repo, run_id, manifest.uri)
    checks = {r.check_id: r for r in record.checks}
    result = checks['geometry_readback']
    assert result.execution_status == status and result.localized_refs[0].startswith(obj.uri)
    integrity = result.details['integrity']
    assert integrity['matched'] is matched and integrity['declared_bytes'] == obj.size_bytes
    assert integrity['actual_sha256'] == (sha256(path.read_bytes()).hexdigest() if path.exists() else None)
    assert checks['fixture_oracle'].execution_status == 'error'
    assert checks['fixture_oracle'].details['comparisons']['expected/output.cdl']['status'] == 'pass'
    assert all(checks[k].execution_status == 'pass' for k in
               ('cdl_semantics', 'json_components', 'all_mandatory_toy_rules', 'audit_readiness'))
    assert record.aggregate_disposition == 'reject' and record.stage_failure
    assert record.run_record_ref == manifest.run_record_ref and record.final_snapshot_ref == manifest.final_snapshot_ref
    assert ValidationResult.from_bytes(record.to_bytes()) == record
    assert before == repo.snapshot()


def test_frozen_policy_and_typed_result(closed):
    site, repo, run_id = closed
    manifest = export_core_artifacts(repo, run_id, 'policy')
    # Once captured, the policy identity is independent of the live config file.
    path = site / 'validation_policy.json'
    original = path.read_bytes()
    path.rename(path.with_suffix('.held'))
    try:
        value = validate_core_artifacts(repo, run_id, manifest.uri)
    finally:
        path.with_suffix('.held').rename(path)
    assert value.policy_ref.sha256 == sha256(original).hexdigest()
    assert value.manifest_ref.sha256 == sha256((site / manifest.uri).read_bytes()).hexdigest()
    policy = json.loads(original)
    assert [r.check_id for r in value.checks if r.execution_status == 'deferred'] == policy['deferred']
    assert all(r.coverage == 'none' and r.finding_severity == 'warning' and r.policy_disposition == 'requires_review'
               and r.runtime_ms is None and r.return_code is None for r in value.checks if r.execution_status == 'deferred')
    assert all(r.runtime_ms >= 0 and r.coverage == 'complete' for r in value.checks if r.execution_status == 'pass')
    assert value.stage_failure is None and value.aggregate_disposition == 'requires_review'
    assert ValidationResult.from_bytes(value.to_bytes()) == value

    for key, bad in [('aggregate_disposition', 'accept'), ('checks', json.loads(value.to_bytes())['checks'][:-1]),
                     ('schema_version', 'unknown')]:
        document = {**json.loads(value.to_bytes()), key: bad}
        with pytest.raises(ValueError):
            ValidationResult.from_bytes(json.dumps(document, sort_keys=True, separators=(',', ':')).encode())
