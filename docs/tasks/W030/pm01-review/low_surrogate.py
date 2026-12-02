"""Check a nested layout key carrying both a low surrogate and a literal escape."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
from subprocess import run
from tempfile import TemporaryDirectory
from unittest.mock import patch

from docs.tasks.W027.example import publish_sample
from docs.tasks.W028.example import stage_normal
from layauto_v2.pipeline import export_core_artifacts, report_failure, run_stage5, validate_core_artifacts
from layauto_v2.reporting import ReportingResult
from layauto_v2.validation import ValidationResult


def identity(raw):
    return {'bytes': len(raw), 'sha256': sha256(raw).hexdigest()}


def probe(work, evidence):
    site = stage_normal(work)
    repo, request = publish_sample(site, 'pm01-review')
    run_id = request.run_id
    run_stage5(repo, request)
    before = repo.snapshot()
    original = export_core_artifacts(repo, run_id, 'source')
    layout, = (obj for obj in original.objects if obj.type == 'json')
    doc = json.loads((site / layout.uri).read_bytes())
    low = chr(0xdfff)
    literal = r'\udfff'
    key = f'review~/code=({low}),text=({literal})'
    doc['linkage']['head_ref'][key] = 1
    changed = json.dumps(doc, sort_keys=True, ensure_ascii=True).encode('ascii')
    with patch('layauto_v2.export.core.encode_layout', return_value=changed):
        marker = export_core_artifacts(repo, run_id, 'nested')
    layout, = (obj for obj in marker.objects if obj.type == 'json')
    disk = (site / layout.uri).read_bytes()
    assert disk == changed and key in json.loads(disk)['linkage']['head_ref']
    assert identity(disk) == {'bytes': layout.size_bytes, 'sha256': layout.actual_byte_sha256}

    validation_path = evidence / 'validation.json'
    validation_path.write_bytes(validate_core_artifacts(repo, run_id, marker.uri).to_bytes())
    frozen = validation_path.read_bytes()
    validation = ValidationResult.from_bytes(frozen)
    expected_location = layout.uri + '#/linkage/head_ref/review~0~1' + f'code=({low}),text=({literal})'
    check, = (row for row in validation.checks if row.check_id == 'json_components')
    assert len(validation.checks) == 11 and check.execution_status == 'fail' and check.details['integrity']['matched']
    assert check.localized_refs == (expected_location,) and validation.aggregate_disposition == 'reject'
    assert validation.stage_failure is not None and validation.stage_failure.localized_refs == (expected_location,)

    result = report_failure(repo, run_id, marker.uri, validation, validation.stage_failure, 'inspect')
    result_path = evidence / 'reporting.json'
    result_path.write_bytes(result.to_bytes())
    wire = result_path.read_bytes()
    receipt = ReportingResult.from_bytes(wire)
    assert receipt == result and receipt.to_bytes() == wire and receipt.execution_status == 'pass'
    assert receipt.validation_disposition == receipt.disposition == 'reject'
    assert receipt.validation_sha256 == sha256(frozen).hexdigest()
    assert receipt.validation_failure == validation.stage_failure and receipt.stage_failure is None
    assert receipt.manifest_ref == validation.manifest_ref
    assert receipt.run_record_ref == marker.run_record_ref and receipt.final_snapshot_ref == marker.final_snapshot_ref

    files = {}
    for row in receipt.reports:
        assert row.status == 'written'
        path = site / row.uri
        data = path.read_bytes()
        assert identity(data) == {'bytes': row.size_bytes, 'sha256': row.actual_byte_sha256}
        (evidence / path.name).write_bytes(data)
        files[path.name] = identity(data)
    machine = json.loads((evidence / 'report.json').read_bytes().decode('utf-8'))
    assert machine['validation'] == json.loads(frozen) and machine['validation_sha256'] == receipt.validation_sha256
    assert json.loads(wire)['validation_failure'] == json.loads(frozen)['stage_failure']

    human = (evidence / 'report.md').read_bytes().decode('utf-8')
    visible = run(['pandoc', '--from=gfm', '--to=plain', '--wrap=none'],
                  input=human, text=True, encoding='utf-8', capture_output=True, check=True).stdout
    line, = (line for line in visible.splitlines() if '定位' in line and 'review~0~1' in line)
    display = re.search(r'code=\(([^)]*)\),text=\(([^)]*)\)', line)
    assert display and display[1] != display[2] and 'dfff' in display[1].lower(), line
    assert 'dfff' in display[2].lower() and check.reason in human and validation.stage_failure.code in human
    assert validation.to_bytes() == frozen and before == repo.snapshot()
    return {
        'case': 'U+DFFF and six literal characters in one nested extra key',
        'manifest': marker.uri, 'manifest_sha256': validation.manifest_ref.sha256, 'layout': identity(disk),
        'validation': identity(frozen), 'receipt': identity(wire), 'checks': len(validation.checks),
        'validation_disposition': receipt.validation_disposition, 'reporting_execution': receipt.execution_status,
        'validation_location': expected_location, 'visible_line': line, 'reports': files,
    }


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('evidence', type=Path, help='new directory to retain reports and round-tripped records')
    destination = cli.parse_args().evidence
    destination.mkdir(parents=True)
    with TemporaryDirectory() as temporary:
        result = probe(Path(temporary), destination)
    print(json.dumps(result, indent=2, ensure_ascii=True))
