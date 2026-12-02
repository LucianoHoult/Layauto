"""Public reporting consumes one frozen validation and preserves independently published files."""
from dataclasses import replace
from hashlib import sha256
import json
from pathlib import Path
from unittest.mock import patch

import pytest

from docs.tasks.W027.example import publish_sample
from docs.tasks.W028.example import stage_normal
from docs.tasks.W030.example import make_exports
from layauto_v2.pipeline import (
    export_core_artifacts, report_failure, report_success, run_stage5, validate_core_artifacts,
)
from layauto_v2.reporting import ReportingPrerequisiteError, ReportingResult
from layauto_v2.validation import ValidationResult
from w005_cases import read_json, rebind, write_json


NAMES = ('engineering.md', 'machine.json')


@pytest.fixture(scope='module')
def published(tmp_path_factory):
    site = stage_normal(tmp_path_factory.mktemp('w030'))
    config_path = site / 'site_config.yaml'
    config = read_json(config_path)
    config['outputs']['reports'] = list(NAMES)
    write_json(config_path, config)
    rebind(site)
    repo, request = publish_sample(site, 'w030')
    run_stage5(repo, request)
    cases = {}
    for manifest in make_exports(site, repo, request.run_id):
        validation = validate_core_artifacts(repo, request.run_id, manifest.uri)
        cases[manifest.export_attempt_id] = manifest, ValidationResult.from_bytes(validation.to_bytes())
    return site, repo, cases


def report_directory(manifest, validation, attempt):
    checksum = sha256(validation.to_bytes()).hexdigest()
    return Path(manifest.uri).parent / 'reports' / checksum / attempt


@pytest.mark.parametrize(('case', 'counts', 'disposition'), [
    ('normal', {'pass': 6, 'deferred': 5}, 'requires_review'),
    ('wrong-cdl', {'pass': 4, 'fail': 2, 'deferred': 5}, 'reject'),
])
def test_disk_reports_preserve_the_same_validation_and_frozen_evidence(published, case, counts, disposition):
    site, repo, cases = published
    manifest, validation = cases[case]
    frozen = validation.to_bytes()
    before = repo.snapshot()

    # Even if the artifact becomes unavailable after W029, report what W029 observed.
    cdl, = (obj for obj in manifest.objects if obj.type == 'cdl')
    path = site / cdl.uri
    hidden = path.with_name('held.cdl')
    path.rename(hidden)
    try:
        with patch('layauto_v2.validation.self_consistency.validate_core_artifacts',
                   side_effect=AssertionError('reporting must consume the prior result')):
            if case == 'normal':
                receipt = report_success(repo, manifest.run_id, manifest.uri, validation, 'paired')
            else:
                receipt = report_failure(repo, manifest.run_id, manifest.uri, validation,
                                         validation.stage_failure, 'paired')
    finally:
        hidden.rename(path)
    assert repo.snapshot() == before
    assert validation.to_bytes() == frozen
    assert (receipt.execution_status, receipt.stage_failure) == ('pass', None)
    assert (receipt.validation_disposition, receipt.validation_failure) == (disposition, validation.stage_failure)
    assert receipt.run_record_ref == manifest.run_record_ref
    assert receipt.final_snapshot_ref == manifest.final_snapshot_ref
    assert receipt.ordered_commit_ids == ()
    assert (receipt.manifest_ref, receipt.policy_ref) == (validation.manifest_ref, validation.policy_ref)
    assert receipt.validation_sha256 == sha256(frozen).hexdigest()
    assert ReportingResult.from_bytes(receipt.to_bytes()) == receipt

    directory = report_directory(manifest, validation, 'paired')
    assert [r.role for r in receipt.reports] == ['human_report', 'machine_report']
    for row, name in zip(receipt.reports, NAMES):
        assert row.uri == (directory / name).as_posix() and row.required
        data = (site / row.uri).read_bytes()
        assert (row.status, row.size_bytes, row.actual_byte_sha256) == ('written', len(data), sha256(data).hexdigest())
    human = (site / directory / NAMES[0]).read_text(encoding='utf-8')
    machine = read_json(site / directory / NAMES[1])
    assert machine['validation'] == json.loads(frozen)
    assert machine['validation_sha256'] == receipt.validation_sha256
    assert machine['manifest'] == json.loads((site / manifest.uri).read_bytes())
    assert machine['check_counts'] == counts
    assert [(d['name'], d['current_fin'], d['target_fin']) for d in machine['devices']] == [
        ('MN0', 5, 5), ('MP0', 7, 7)]
    assert (machine['run']['status'], machine['run']['version'], machine['run']['ordered_commit_ids']) == (
        'no_change', 0, [])
    gds = machine['inputs']['gds']
    assert gds['bbox_source_ticks'] == [0, 0, 160, 200] and gds['record_count'] == 40
    assert gds['nominal_tick_metres'] == '1/1000000000'
    assert gds['source']['uri'] == 'source.gds'
    assert gds['source']['sha256'] == sha256((site / 'source.gds').read_bytes()).hexdigest()
    assert gds['geometry_ref'].startswith(manifest.final_snapshot_ref.id)
    for fact in ('0, 0, 160, 200', gds['nominal_tick_metres'], gds['source']['sha256'], gds['geometry_ref']):
        assert fact in human
    cover = machine['coverage']
    assert (cover['local_drawn'], cover['local_connector_edges'], cover['local_physical_components']) == (40, 8, 6)
    assert (cover['body']['external_shapes'], cover['body']['context_associations']) == (6, 2)
    assert cover['body']['read_only'] and not cover['body']['exported'] and not cover['body']['local_graph_union']
    assert any((row['classification'], row['layer']) == ('marker', 'MARKER') for row in cover['annotation']['unannotated'])
    rule_audit = repo.read(repo.read(manifest.run_record_ref).rule_ref)
    assert [(row['id'], row['status']) for row in machine['rules']] == [
        (row['id'], row['status']) for row in rule_audit.checks]
    assert machine['planning']['candidate_selection'] is None
    assert set(machine['changes']['committed'].values()) == {0}
    for device in machine['devices']:
        assert device['current_source']['uri'] == 'source.cdl' and device['target_source']['uri'] == 'target.cdl'
    for row in validation.checks:
        assert row.check_id in human
    assert disposition in human and receipt.validation_sha256 in human
    for obj in manifest.objects:
        assert obj.uri in human and obj.actual_byte_sha256 in human
    if case == 'wrong-cdl':
        assert 'output.cdl:2:23' in human and validation.stage_failure.code in human
        checks = {row['check_id']: row for row in machine['validation']['checks']}
        details = checks['cdl_semantics']['details']
        assert (details['expected']['value'], details['actual']['value'], details['integrity']['matched']) == ('5', '6', True)
        assert checks['fixture_oracle']['localized_refs'] == checks['cdl_semantics']['localized_refs']


@pytest.mark.parametrize('field', ['manifest_uri', 'manifest_sha256', 'policy_ref', 'run_record_ref', 'snapshot_owner'])
def test_reject_mixed_source_before_writing_any_report(published, field):
    site, repo, cases = published
    manifest, validation = cases['normal']
    if field == 'manifest_uri':
        manifest, _ = cases['wrong-cdl']
    elif field == 'policy_ref':
        validation = replace(validation, policy_ref=replace(validation.policy_ref, sha256='a' * 64))
    elif field == 'run_record_ref':
        validation = replace(validation, run_record_ref=replace(validation.run_record_ref, digest='b' * 64))
    elif field == 'snapshot_owner':
        validation = replace(validation, final_snapshot_ref=replace(validation.final_snapshot_ref, run_id='stranger'))
    marker = site / manifest.uri
    original = marker.read_bytes()
    if field == 'manifest_sha256':
        # Change only the canonical marker bytes, retaining its exact address, run, objects, and snapshot.
        different = replace(manifest, objects=tuple(reversed(manifest.objects)))
        assert different.to_bytes() != original
        marker.unlink()
        marker.write_bytes(different.to_bytes())
    try:
        with pytest.raises(ReportingPrerequisiteError) as error:
            report_success(repo, manifest.run_id, manifest.uri, validation, field)
    finally:
        if field == 'manifest_sha256':
            marker.unlink()
            marker.write_bytes(original)
    location = error.value.location
    expected_field = {'snapshot_owner': 'final_snapshot_ref', 'manifest_uri': 'manifest',
                      'manifest_sha256': 'manifest'}.get(field, field)
    assert expected_field in location
    assert error.value.code and error.value.reason
    assert not (site / report_directory(manifest, validation, field)).exists()


def test_failure_entry_requires_the_original_failure(published):
    site, repo, cases = published
    manifest, value = cases['wrong-cdl']
    rejected = value.stage_failure
    with pytest.raises(ReportingPrerequisiteError):
        report_success(repo, manifest.run_id, manifest.uri, value, 'wrong-entry')
    with pytest.raises(ReportingPrerequisiteError):
        report_failure(repo, manifest.run_id, manifest.uri, value,
                       replace(rejected, reason='a different failure'), 'wrong-entry')
    assert not (site / report_directory(manifest, value, 'wrong-entry')).exists()
    normal, passed = cases['normal']
    with pytest.raises(ReportingPrerequisiteError):
        report_failure(repo, normal.run_id, normal.uri, passed, rejected, 'wrong-entry')
    assert not (site / report_directory(normal, passed, 'wrong-entry')).exists()


@pytest.mark.parametrize('blocked', NAMES)
def test_one_occupied_required_path_preserves_sibling_and_upstream(published, blocked):
    site, repo, cases = published
    manifest, validation = cases['normal']
    frozen = validation.to_bytes()
    marker_before = (site / manifest.uri).read_bytes()
    repo_before = repo.snapshot()
    attempt = 'blocked-' + Path(blocked).stem
    directory = report_directory(manifest, validation, attempt)
    (site / directory).mkdir(parents=True)
    occupied = site / directory / blocked
    occupied.write_bytes(b'previously published bytes')

    receipt = report_success(repo, manifest.run_id, manifest.uri, validation, attempt)
    assert receipt.execution_status == 'error' and receipt.disposition == 'reject'
    assert receipt.validation_disposition == 'requires_review' and receipt.validation_failure is None
    assert ReportingResult.from_bytes(receipt.to_bytes()) == receipt
    failure = receipt.stage_failure
    assert (failure.stage, failure.category, failure.code) == ('6.reporting', 'reporting', 'REQUIRED_REPORT_WRITE_FAILED')
    failed, = (row for row in receipt.reports if row.status == 'failed')
    assert failed.uri == (directory / blocked).as_posix()
    assert failed.uri in failure.localized_refs and failed.reason
    assert occupied.read_bytes() == b'previously published bytes'
    written, = (row for row in receipt.reports if row.status == 'written')
    actual = (site / written.uri).read_bytes()
    assert (written.size_bytes, written.actual_byte_sha256) == (len(actual), sha256(actual).hexdigest())
    assert any(written.uri in ref for ref in failure.completed_refs)

    # Reclaim only the path occupied by this test. The first successful publication survives the retry.
    inode = (site / written.uri).stat().st_ino
    occupied.unlink()
    retry = report_success(repo, manifest.run_id, manifest.uri, validation, attempt)
    assert retry.execution_status == 'pass' and written in retry.reports
    assert (site / written.uri).stat().st_ino == inode
    assert (frozen, marker_before, repo_before) == (
        validation.to_bytes(), (site / manifest.uri).read_bytes(), repo.snapshot())


def test_report_preserves_surrogate_diagnostic_and_literal_escape(published, tmp_path):
    site, repo, cases = published
    normal, _ = cases['normal']
    layout, = (row for row in normal.objects if row.type == 'json')
    doc = read_json(site / layout.uri)
    key = '📐-unit-' + chr(0xDCAB) + r'-literal-\udcab'
    doc['linkage'][key] = 'unexpected'
    payload = json.dumps(doc, ensure_ascii=True).encode('ascii')
    with patch('layauto_v2.export.core.encode_layout', return_value=payload):
        manifest = export_core_artifacts(repo, normal.run_id, 'text-diagnostic')
    validation = validate_core_artifacts(repo, normal.run_id, manifest.uri)
    frozen = validation.to_bytes()
    digest = sha256(frozen).hexdigest()
    obj, = (row for row in manifest.objects if row.type == 'json')
    location = f'{obj.uri}#/linkage/{key}'
    failure = validation.stage_failure
    assert failure is not None and failure.localized_refs == (location,)

    receipt = report_failure(repo, normal.run_id, manifest.uri, validation, failure, 'paired')
    receipt_path = tmp_path / 'reporting.json'
    receipt_path.write_bytes(receipt.to_bytes())
    restored = ReportingResult.from_bytes(receipt_path.read_bytes())
    assert restored == receipt
    assert restored.execution_status == 'pass'
    assert restored.validation_disposition == restored.disposition == 'reject'
    assert restored.validation_failure == failure and restored.validation_sha256 == digest

    for row in restored.reports:
        data = (site / row.uri).read_bytes()
        assert (row.status, row.size_bytes, row.actual_byte_sha256) == ('written', len(data), sha256(data).hexdigest())
    human, machine = restored.reports
    markdown = (site / human.uri).read_text(encoding='utf-8')
    assert f'{obj.uri}#/linkage/' + r'📐-unit-\udcab-literal-\u005cudcab' in markdown
    report = read_json(site / machine.uri)
    assert report['validation'] == json.loads(frozen) and report['validation_sha256'] == digest
    assert report['validation']['stage_failure']['localized_refs'] == [location]
