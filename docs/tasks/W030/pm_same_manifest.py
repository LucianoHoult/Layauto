"""Exercise two W029 observations of one manifest, partial report publication and retry."""
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from docs.tasks.W027.example import publish_sample
from docs.tasks.W028.example import stage_normal
from layauto_v2.pipeline import export_core_artifacts, report_failure, report_success, run_stage5, validate_core_artifacts
from layauto_v2.reporting import ReportingResult


def digest(raw):
    return sha256(raw).hexdigest()


def run(parent):
    site = stage_normal(parent)
    repo, request = publish_sample(site, 'pm-w030')
    run_stage5(repo, request)
    marker = export_core_artifacts(repo, request.run_id, 'first')
    before = repo.snapshot()
    marker_digest = digest((site / marker.uri).read_bytes())
    ok = validate_core_artifacts(repo, request.run_id, marker.uri)
    gds = site / next(o.uri for o in marker.objects if o.type == 'gds')
    gds.rename(gds.with_suffix('.held'))
    missing = validate_core_artifacts(repo, request.run_id, marker.uri)
    a, b = digest(ok.to_bytes()), digest(missing.to_bytes())
    assert a != b and ok.manifest_ref == missing.manifest_ref
    assert ok.aggregate_disposition == 'requires_review' and missing.aggregate_disposition == 'reject'
    name = 'paired'
    success = report_success(repo, request.run_id, marker.uri, ok, name)
    # Occupy only the human-report destination for the later observation.
    out = site / Path(marker.uri).parent / 'reports' / b / name
    out.mkdir(parents=True)
    human = out / 'report.md'
    human.write_bytes(b'existing file')
    failure = report_failure(repo, request.run_id, marker.uri, missing, missing.stage_failure, name)
    assert human.read_bytes() == b'existing file'
    machine = out / 'report.json'
    original_machine = machine.read_bytes()
    original_inode = machine.stat().st_ino
    human.unlink()
    retry = report_failure(repo, request.run_id, marker.uri, missing, missing.stage_failure, name)
    assert machine.read_bytes() == original_machine and machine.stat().st_ino == original_inode
    cases = {}
    for case, receipt, source in [('earlier', success, ok), ('partial', failure, missing), ('retry', retry, missing)]:
        assert ReportingResult.from_bytes(receipt.to_bytes()) == receipt
        assert receipt.manifest_ref == source.manifest_ref and receipt.validation_sha256 == digest(source.to_bytes())
        assert receipt.validation_failure == source.stage_failure
        assert (receipt.execution_status == 'error') == (case == 'partial')
        assert receipt.disposition == source.aggregate_disposition
        if case == 'partial':
            assert receipt.stage_failure.stage == '6.reporting' and receipt.validation_failure.stage == '6.validation'
            assert [r.status for r in receipt.reports] == ['failed', 'written']
        else:
            assert [r.status for r in receipt.reports] == ['written','written']
        files = {}
        for row in receipt.reports:
            if row.status == 'written':
                raw = (site / row.uri).read_bytes()
                assert (len(raw), digest(raw)) == (row.size_bytes, row.actual_byte_sha256)
                if row.role == 'machine_report':
                    assert json.loads(raw)['validation'] == json.loads(source.to_bytes())
                else:
                    expected_text = b'requires_review' if source is ok else b'REQUIRED_READER_ERROR'
                    assert expected_text in raw
                files[row.role] = {'status':row.status,'bytes':len(raw),'sha256':digest(raw)}
            else:
                files[row.role] = {'status':row.status,'reason':row.reason}
        cases[case] = {'validation': receipt.validation_disposition, 'write': receipt.execution_status,
                       'validation_sha256': receipt.validation_sha256, 'files': files,
                       'upstream_stage': receipt.validation_failure.stage if receipt.validation_failure else None,
                       'report_stage': receipt.stage_failure.stage if receipt.stage_failure else None}
    assert repo.snapshot() == before and digest((site / marker.uri).read_bytes()) == marker_digest
    return {'manifest':marker.uri,'manifest_sha256':marker_digest,'run_record':marker.run_record_ref.id,
            'snapshot':marker.final_snapshot_ref.id,'repository_unchanged':True,'machine_reused':True,'cases':cases}


if __name__ == '__main__':
    with TemporaryDirectory() as directory:
        print(json.dumps(run(Path(directory)),indent=2))
