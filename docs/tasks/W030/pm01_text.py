"""Read W029 text diagnostics through W030. Run from the repo root with development dependencies."""
import argparse
import json
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from docs.tasks.W027.example import publish_sample
from docs.tasks.W028.example import stage_normal
from layauto_v2.pipeline import export_core_artifacts, report_failure, run_stage5, validate_core_artifacts
from layauto_v2.reporting import ReportingResult
from layauto_v2.validation import ValidationResult


def probe(parent):
    site = stage_normal(parent)
    repo, request = publish_sample(site, 'w030-pm-text')
    run_stage5(repo, request)
    before = repo.snapshot()
    normal = export_core_artifacts(repo, request.run_id, 'original')
    layout = next(o for o in normal.objects if o.type == 'json')
    original = (site / layout.uri).read_bytes()
    cases = {}
    for case in ('scalar-value', 'unpaired-value', 'unpaired-key'):
        doc = json.loads(original)
        if case == 'unpaired-key':
            doc['label-' + chr(0xd800)] = 'sample'
        else:
            doc['schema_version'] = 'label-' + chr(0x1f4d0 if case == 'scalar-value' else 0xd800)
        raw = json.dumps(doc, sort_keys=True, ensure_ascii=True, separators=(',', ':')).encode('ascii')
        with patch('layauto_v2.export.core.encode_layout', return_value=raw):
            marker = export_core_artifacts(repo, request.run_id, case)
        obj = next(o for o in marker.objects if o.type == 'json')
        disk = (site / obj.uri).read_bytes()
        assert raw == disk and (len(raw), sha256(raw).hexdigest()) == (obj.size_bytes, obj.actual_byte_sha256)
        v = validate_core_artifacts(repo, request.run_id, marker.uri)
        v = ValidationResult.from_bytes(v.to_bytes())
        rows = {r.check_id: r for r in v.checks}
        check = rows['json_components']
        assert v.aggregate_disposition == 'reject' and check.execution_status == 'fail'
        assert v.stage_failure is not None
        assert check.details['integrity']['matched'] and rows['fixture_oracle'].execution_status == 'pass'
        attempt = 'readback'
        digest = sha256(v.to_bytes()).hexdigest()
        directory = (site / marker.uri).parent / 'reports' / digest / attempt
        observed = {'layout_sha256': obj.actual_byte_sha256, 'layout_bytes': len(disk),
                    'validation_sha256': digest, 'validation': v.aggregate_disposition, 'stage': v.stage_failure.stage,
                    'checks': {k:r.execution_status for k,r in rows.items()}, 'location': check.localized_refs,
                    'reporting_result_returned': False}
        try:
            result = report_failure(repo, request.run_id, marker.uri, v, v.stage_failure, attempt)
            observed['reporting_result_returned'] = True
            assert ReportingResult.from_bytes(result.to_bytes()) == result
            observed['report_write_status'] = result.execution_status
            assert result.validation_failure == v.stage_failure and result.validation_sha256 == digest
            if result.execution_status == 'pass':
                human, machine = result.reports
                md = (site / human.uri).read_bytes()
                machine_raw = (site / machine.uri).read_bytes()
                decoded = json.loads(machine_raw.decode('utf-8'))
                assert decoded['validation'] == json.loads(v.to_bytes()) and decoded['validation_sha256'] == digest
                assert 'json_components' in md.decode('utf-8')
                for file, data in ((human, md), (machine, machine_raw)):
                    assert (file.size_bytes, file.actual_byte_sha256) == (len(data), sha256(data).hexdigest())
        except UnicodeEncodeError as exc:
            observed['exception'] = type(exc).__name__
            observed['reason'] = exc.reason
        observed['files'] = sorted(p.name for p in directory.iterdir()) if directory.exists() else []
        cases[case] = observed
        assert before == repo.snapshot()
    return {'run_record': normal.run_record_ref.id, 'snapshot': normal.final_snapshot_ref.id,
            'repository_unchanged': True, 'cases': cases}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--require-fixed', action='store_true', help='require two readable reports in every case')
    args = parser.parse_args()
    with TemporaryDirectory() as directory:
        evidence = probe(Path(directory))
    print(json.dumps(evidence, indent=2, ensure_ascii=True))
    if args.require_fixed:
        assert all(case.get('report_write_status') == 'pass' and case['files'] == ['report.json', 'report.md']
                   for case in evidence['cases'].values())
