"""Run all four W030 cases from one closed run. The parent/input directory must be new.

    PYTHONPATH=.:tests/contracts python -B docs/tasks/W030/example.py /tmp/w030-new

A portable bundle can be copied to a new directory with --bundle.
"""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import shutil
from unittest.mock import patch

from docs.tasks.W027.example import publish_sample
from docs.tasks.W028.example import stage_normal
from layauto_v2.domain.publication_codec import encode_record
from layauto_v2.pipeline import (
    export_core_artifacts, report_failure, report_success, run_stage5, validate_core_artifacts,
)
from layauto_v2.reporting import ReportingPrerequisiteError, ReportingResult
from layauto_v2.validation import ValidationResult
from w005_cases import FIXTURE


def byte_ref(data):
    return {'size_bytes': len(data), 'sha256': sha256(data).hexdigest()}


def write_json(path, value):
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')


def make_exports(site, repository, run_id):
    good = export_core_artifacts(repository, run_id, 'normal')
    cdl, = (obj for obj in good.objects if obj.type == 'cdl')
    original = (site / cdl.uri).read_bytes()
    field = b'MN0 Y A VSS VSS TOY_N NFIN=5 '
    assert original.count(field) == 1
    wrong_cdl = original.replace(field, field.replace(b'NFIN=5', b'NFIN=6'))
    with patch('layauto_v2.export.core.encode_cdl', return_value=wrong_cdl):
        bad = export_core_artifacts(repository, run_id, 'wrong-cdl')
    return good, bad


def store_validation(site, repository, manifest):
    validation = validate_core_artifacts(repository, manifest.run_id, manifest.uri)
    path = site / (manifest.export_attempt_id + '.validation.json')
    path.write_bytes(validation.to_bytes())
    return ValidationResult.from_bytes(path.read_bytes())


def check_receipt(site, case, result, validation, statuses):
    """Reopen the canonical receipt, compare its source, and read every written file."""
    path = site / (case + '.reporting.json')
    path.write_bytes(result.to_bytes())
    receipt = ReportingResult.from_bytes(path.read_bytes())
    assert receipt == result
    assert receipt.validation_sha256 == sha256(validation.to_bytes()).hexdigest()
    assert receipt.validation_disposition == validation.aggregate_disposition
    assert receipt.validation_failure == validation.stage_failure
    assert [row.status for row in receipt.reports] == statuses
    observed = {}
    for row in receipt.reports:
        assert row.required
        target = site / row.uri
        if row.status == 'failed':
            assert row.reason and target.is_dir()
            observed[row.role] = {'uri': row.uri, 'reason': row.reason}
            continue
        data = target.read_bytes()
        actual = byte_ref(data)
        assert (len(data), actual['sha256']) == (row.size_bytes, row.actual_byte_sha256)
        if row.role == 'machine_report':
            report = json.loads(data)
            assert report['validation'] == json.loads(validation.to_bytes())
            assert report['validation_sha256'] == receipt.validation_sha256
            assert Counter(r.execution_status for r in validation.checks) == report['check_counts']
        else:
            assert row.role == 'human_report'
            markdown = data.decode('utf-8')
            assert all(check.check_id in markdown for check in validation.checks)
            assert validation.aggregate_disposition in markdown
        observed[row.role] = {'uri': row.uri, **actual}
    return {'receipt': path.name, **byte_ref(path.read_bytes()), 'reports': observed,
            'write_status': receipt.execution_status, 'reporting_disposition': receipt.disposition,
            'validation_disposition': receipt.validation_disposition}


def freeze_files(site, repository, record_ref, manifests, validations):
    """Identify the exact upstream bytes at the report-writing boundary."""
    record = repository.read(record_ref)
    frozen = {}
    for ref in [record_ref, record.final_snapshot_ref]:
        raw = encode_record(repository.read(ref))
        assert sha256(raw).hexdigest() == ref.digest
        frozen[ref.id] = byte_ref(raw)
    for manifest, validation in zip(manifests, validations):
        disk = (site / manifest.uri).read_bytes()
        assert sha256(disk).hexdigest() == validation.manifest_ref.sha256
        frozen[manifest.uri] = byte_ref(disk)
        for row in manifest.objects:
            data = (site / row.uri).read_bytes()
            assert (len(data), sha256(data).hexdigest()) == (row.size_bytes, row.actual_byte_sha256)
            frozen[row.uri] = byte_ref(data)
        name = manifest.export_attempt_id + '.validation.json'
        raw = (site / name).read_bytes()
        assert raw == validation.to_bytes()
        frozen[name] = byte_ref(raw)
    return frozen


def generate(parent, bundle=None):
    parent.mkdir(parents=True, exist_ok=True)
    site = stage_normal(parent).resolve()
    repository, request = publish_sample(site, 'w030-demo')
    run_id = request.run_id
    closure = run_stage5(repository, request)
    record = repository.read(closure.run_record_ref)
    assert record.status == 'no_change' and record.ordered_commit_ids == ()
    root_before = repository.snapshot()
    good, bad = make_exports(site, repository, run_id)
    good_result, bad_result = (store_validation(site, repository, item) for item in (good, bad))
    assert good_result.manifest_ref.uri != bad_result.manifest_ref.uri
    assert good_result.manifest_ref.sha256 != bad_result.manifest_ref.sha256
    assert good_result.run_record_ref == bad_result.run_record_ref == closure.run_record_ref
    assert good_result.final_snapshot_ref == bad_result.final_snapshot_ref == record.final_snapshot_ref
    assert good_result.policy_ref == bad_result.policy_ref and good_result.ordered_commit_ids == bad_result.ordered_commit_ids
    assert Counter(c.execution_status for c in good_result.checks) == {'pass': 6, 'deferred': 5}
    assert Counter(c.execution_status for c in bad_result.checks) == {'pass': 4, 'fail': 2, 'deferred': 5}
    assert (good_result.aggregate_disposition, bad_result.aggregate_disposition) == ('requires_review', 'reject')
    expected_location = str(Path(bad.uri).with_name('output.cdl')) + ':2:23'
    bad_checks = {row.check_id: row for row in bad_result.checks if row.execution_status == 'fail'}
    assert set(bad_checks) == {'cdl_semantics', 'fixture_oracle'}
    semantic = bad_checks['cdl_semantics']
    golden = bad_checks['fixture_oracle'].details['comparisons']['expected/output.cdl']
    assert semantic.details['integrity']['matched'] is True
    for facts in (semantic.details, golden['details']):
        assert (facts['field'], facts['expected']['value'], facts['actual']['value']) == (
            'INV_M1_SYNTH/MN0/parameters/NFIN', '5', '6')
    assert semantic.localized_refs == (expected_location,) and golden['location'] == expected_location
    assert bad_result.stage_failure.code == 'SELF_CONSISTENCY_VIOLATION'

    cases = {}
    normal = report_success(repository, run_id, good.uri, good_result, 'complete')
    cases['normal'] = check_receipt(site, 'normal', normal, good_result, ['written', 'written'])
    rejected = report_failure(repository, run_id, bad.uri, bad_result, bad_result.stage_failure, 'complete')
    cases['wrong-cdl'] = check_receipt(site, 'wrong-cdl', rejected, bad_result, ['written', 'written'])
    assert all(receipt.execution_status == 'pass' and receipt.stage_failure is None for receipt in (normal, rejected))

    try:
        report_success(repository, run_id, bad.uri, good_result, 'mixed')
    except ReportingPrerequisiteError as exc:
        cases['crossed'] = {'manifest': bad.uri, 'validation': 'normal.validation.json',
                            'code': exc.code, 'location': exc.location, 'reason': exc.reason}
        assert 'manifest' in exc.location.lower()
    else:
        raise AssertionError('crossed manifest and ValidationResult were accepted')
    assert not list((site / 'outputs').rglob('mixed'))

    boundary = (site, repository, closure.run_record_ref, (good, bad), (good_result, bad_result))
    before = freeze_files(*boundary)
    good_machine, = (row for row in normal.reports if row.role == 'machine_report')
    blocked_uri = Path(good_machine.uri).parent.parent / 'blocked' / Path(good_machine.uri).name
    blocked_file = site / blocked_uri
    blocked_file.mkdir(parents=True)
    (blocked_file / 'obstruction.txt').write_text('Directory at the required machine report destination.\n', encoding='utf-8')
    partial = report_success(repository, run_id, good.uri, good_result, 'blocked')
    cases['write-failure'] = check_receipt(site, 'write-failure', partial, good_result, ['written', 'failed'])
    assert partial.execution_status == 'error' and partial.disposition == 'reject'
    assert partial.stage_failure.code == 'REQUIRED_REPORT_WRITE_FAILED'
    assert partial.stage_failure.stage == '6.reporting' and str(blocked_uri) in partial.stage_failure.localized_refs
    assert all((site / row.uri).is_file() for r in (normal, rejected) for row in r.reports)
    assert freeze_files(*boundary) == before and repository.snapshot() == root_before
    assert repository.read_terminal(run_id) is None

    # Keep the actual records supplying the report's frozen planning, rules, snapshot and target.
    records = site / 'records'
    records.mkdir()
    sources = {}
    head = repository.read(record.binding.head_ref)
    attempt = repository.load_attempt(run_id)
    for ref in (attempt.closure_ref, closure.run_record_ref, record.final_snapshot_ref, record.planning_ref,
                record.rule_ref, record.binding.target_ref, record.binding.head_ref, head.event_ref, record.binding.context_ref):
        path = records / (ref.kind + '.json')
        data = encode_record(repository.read(ref))
        assert sha256(data).hexdigest() == ref.digest
        path.write_bytes(data)
        sources[ref.id] = str(path.relative_to(site))
    # Point unchanged input bytes back to the checked-in fixture. Carry changed grid/query files.
    tool = repository.read(repository.load_checkpoint(run_id).tool_ref)
    inputs = {}
    staged = []
    for source in tool.sources:
        # The reader uses absolute URIs for normalized caches. Keep that captured
        # identity as the key, and resolve a portable location independently.
        relative = (site / source.uri).resolve().relative_to(site).as_posix()
        fixture_path = FIXTURE / relative
        if fixture_path.is_file() and fixture_path.read_bytes() == source.data:
            location = {'fixture': relative}
        else:
            assert (site / relative).read_bytes() == source.data
            staged.append(relative)
            location = {'sample': relative}
        inputs[source.uri] = {**location, **byte_ref(source.data)}
    summary = {'run_id': run_id, 'run_record': closure.run_record_ref.id,
               'final_snapshot': record.final_snapshot_ref.id, 'ordered_commit_ids': [],
               'cases': cases, 'source_files': sources, 'captured_inputs': inputs,
               'frozen_bytes_before_and_after': before,
               'repository_unchanged': True, 'terminal_published': False}
    write_json(site / 'cases.json', summary)
    if bundle is not None:
        bundle.mkdir(parents=True)
        for folder in ('outputs', 'records'):
            shutil.copytree(site / folder, bundle / folder)
        for name in ('cases.json', 'validation_policy.json', 'site_config.yaml', 'export_policy.json',
                     'normal.validation.json', 'wrong-cdl.validation.json', 'normal.reporting.json',
                     'wrong-cdl.reporting.json', 'write-failure.reporting.json', *staged):
            dest = bundle / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(site / name, dest)
        for entry in inputs.values():
            base, relative = (FIXTURE, entry['fixture']) if 'fixture' in entry else (bundle, entry['sample'])
            target = (base / relative).resolve()
            assert not Path(relative).is_absolute() and target.is_relative_to(base.resolve())
            assert sha256(target.read_bytes()).hexdigest() == entry['sha256']
    return summary


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('parent', type=Path)
    parser.add_argument('--bundle', type=Path, help='copy the actual files and evidence to this new directory')
    options = parser.parse_args()
    print(json.dumps(generate(options.parent.resolve(), options.bundle), indent=2, ensure_ascii=False))
