"""Terminal conclusions, observed via run id, from the W003/W004 file inputs."""
from hashlib import sha256
import json

import pytest

from docs.tasks.W031.example import generate


@pytest.fixture(scope='module')
def readbacks(tmp_path_factory):
    parent = tmp_path_factory.mktemp('w031-readback')
    records = parent / 'records'
    results = generate(parent, records=records)
    for name, observed in results.items():
        assert json.loads((records / (name + '.json')).read_bytes()) == observed
    return results, records


@pytest.mark.parametrize(('case', 'expected_counts', 'expected_failures', 'report_files'), [
    ('normal', {'pass': 6, 'deferred': 5}, (), ('written', 'written')),
    ('wrong-cdl', {'pass': 4, 'fail': 2, 'deferred': 5},
     ('SELF_CONSISTENCY_VIOLATION',), ('written', 'written')),
    ('missing-gds', {'pass': 4, 'error': 2, 'deferred': 5},
     ('REQUIRED_READER_ERROR',), ('written', 'written')),
    ('report-failure', {'pass': 6, 'deferred': 5},
     ('REQUIRED_REPORT_WRITE_FAILED',), ('written', 'failed')),
    ('both-failures', {'pass': 4, 'error': 2, 'deferred': 5},
     ('REQUIRED_READER_ERROR', 'REQUIRED_REPORT_WRITE_FAILED'), ('written', 'failed')),
])
def test_terminal_evidence_for_complete_manifest(readbacks, case, expected_counts, expected_failures, report_files):
    records, _ = readbacks
    result = records[case]
    assert result['lifecycle_status'] == 'terminal'
    assert result['deployment_disposition'] == ('reject' if expected_failures else 'requires_review')
    assert result['run_record']['status'] == 'no_change' and result['closure_kind'] == 'with_run_record'
    assert result['head_status'] == 'current' and result['eco_commits'] == [] and result['snapshot']['version'] == 0
    assert result['snapshot'] == records['normal']['snapshot'] and len(result['audits']) == 2
    assert result['policy']['production_acceptance'] is False
    assert tuple(item['code'] for item in result['failures']) == expected_failures
    for item in result['failures']:
        assert item['locations'] and item['reason'] and result['run_record']['ref'] in item['completed']
    validation = result['validation']
    assert validation['counts'] == expected_counts
    assert validation['deferred'] == ['calibre_drc', 'calibre_lvs', 'production_downstream_open_syntax',
                                     'virtuoso_dry_run', 'virtuoso_readback']
    assert validation['disposition'] == ('reject' if set(expected_counts) & {'fail', 'error'} else 'requires_review')
    reporting = result['reporting']
    assert reporting['execution_status'] == ('error' if 'failed' in report_files else 'pass')
    assert tuple(r['status'] for r in reporting['files']) == report_files
    assert reporting['files'][0]['size_bytes'] > 0
    if 'failed' in report_files:
        assert reporting['files'][1]['reason']
        assert reporting['files'][1]['uri'] in result['failures'][-1]['locations']


def test_rejection_traces_to_the_hashed_cdl_line(readbacks):
    records, directory = readbacks
    observed = records['wrong-cdl']
    trace = observed['trace']
    archive = directory / 'wrong-cdl-trace'
    for name, ref in [('terminal', observed['terminal']), ('manifest', observed['manifest']['ref']),
                      ('validation', observed['validation']['ref'])]:
        assert ref.endswith(sha256((archive / (name + '.json')).read_bytes()).hexdigest())
    artifact = trace['artifact']
    assert (trace['expected'], trace['actual'], trace['field']) == ('5', '6', 'INV_M1_SYNTH/MN0/parameters/NFIN')
    assert trace['check'] == 'cdl_semantics' and trace['execution_status'] == 'fail'
    assert trace['location'] == artifact['uri'] + ':2:23'
    assert trace['location'] in observed['failures'][0]['locations']
    actual = (archive / 'output.cdl').read_bytes()
    assert (len(actual), sha256(actual).hexdigest()) == (artifact['size_bytes'], artifact['actual_byte_sha256'])
    assert trace['line_text'] == actual.decode('ascii').splitlines()[1]
    assert trace['line_text'][trace['column'] - 1:].startswith('NFIN=6')


@pytest.mark.parametrize(('case', 'stage', 'audit_count'), [
    ('stage4', 'stage4', 1), ('stage5', 'stage5', 2), ('freeze-failure', 'run_record_freeze', 2),
    ('export-failure', '6.export', 2),
])
def test_failure_before_manifest_preserves_completed_evidence(readbacks, case, stage, audit_count):
    records, _ = readbacks
    result = records[case]
    assert (result['lifecycle_status'], result['deployment_disposition']) == ('terminal', 'reject')
    assert result['head_status'] == 'current' and result['snapshot']['version'] == 0 and result['eco_commits'] == []
    assert {'manifest', 'validation', 'reporting'}.isdisjoint(result)
    assert len(result['audits']) == audit_count
    failure, = result['failures']
    assert failure['stage'] == stage and failure['reason']
    if case == 'freeze-failure':
        assert result['run_record'] is None and result['closure_kind'] == 'run_record_freeze_failure'
        assert failure['completed'] == result['audits']
    elif case == 'export-failure':
        assert result['run_record']['status'] == 'no_change' and failure['code'] == 'OutputCoordinateNotRepresentable'
        assert {result['run_record']['ref'], result['snapshot']['ref']} <= set(failure['completed'])
        assert '/geometry/records/' in failure['locations'][0]
    else:
        assert result['run_record']['status'] == 'sealed_no_publication'
        assert set(result['audits']) <= set(failure['completed'])
