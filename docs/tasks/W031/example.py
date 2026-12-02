"""Publish real W003/W004 runs, then trace each result starting with its run id.

    PYTHONPATH=.:tests/contracts python -B docs/tasks/W031/example.py /tmp/w031 --records /tmp/w031/records

The input directories and records destination must be new. Optional case names
select individual runs, e.g. append "wrong-cdl" before "--records".
"""
import argparse
from collections import Counter
from dataclasses import asdict
from hashlib import sha256
import json
from pathlib import Path
from unittest.mock import patch

from docs.tasks.W027.example import stage_sample
from docs.tasks.W028.example import stage_normal
from layauto_v2.domain.artifacts import ExportError
from layauto_v2.domain.publication import FinalizePipelineRequest, Stage5Request, Stage6PipelineResult, StageFailure
from layauto_v2.domain.publication_codec import encode_record
from layauto_v2.export.cdl import encode_cdl
from layauto_v2.pipeline import (
    export_core_artifacts, finalize_pipeline, publish_stage2, report_failure, report_success,
    run_stage5, validate_core_artifacts,
)
from layauto_v2.repository import PublicationRepository
from w005_cases import rebind, write_json
from w023_cases import capture

CASES = ('normal', 'wrong-cdl', 'missing-gds', 'report-failure', 'both-failures',
         'stage4', 'stage5', 'freeze-failure', 'export-failure')
INPUTS = {'stage4': 'c13', 'stage5': 'c14', 'export-failure': 'fractional-tick'}


def stage_site(parent, family):
    if family in ('c13', 'c14'):
        return stage_sample(parent, family)
    site = stage_normal(parent)
    if family == 'fractional-tick':
        path = site / 'export_policy.json'
        policy = json.loads(path.read_bytes())
        policy['gds_tick_nm'] = {'numerator': '2', 'denominator': '3'}
        write_json(path, policy)
        rebind(site)
    return site


def wrong_cdl(*args):
    original = encode_cdl(*args)
    field = b'MN0 Y A VSS VSS TOY_N NFIN=5 '
    assert original.count(field) == 1
    return original.replace(field, field.replace(b'NFIN=5', b'NFIN=6'))


def receipts(repo, site, case, run_id):
    if case in ('stage4', 'stage5', 'freeze-failure'):
        return {}
    if case == 'wrong-cdl':
        with patch('layauto_v2.export.core.encode_cdl', side_effect=wrong_cdl):
            manifest = export_core_artifacts(repo, run_id, 'first')
    else:
        try:
            manifest = export_core_artifacts(repo, run_id, 'first')
        except ExportError as error:
            assert case == 'export-failure' and error.code == 'OutputCoordinateNotRepresentable'
            return {'export_error': error}
    if case in ('missing-gds', 'both-failures'):
        gds, = (item for item in manifest.objects if item.type == 'gds')
        (site / gds.uri).unlink()
    validation = validate_core_artifacts(repo, run_id, manifest.uri)
    if case in ('report-failure', 'both-failures'):
        digest = sha256(validation.to_bytes()).hexdigest()
        (site / Path(manifest.uri).parent / 'reports' / digest / 'first' / 'report.json').mkdir(parents=True)
    if validation.stage_failure is not None:
        reporting = report_failure(repo, run_id, manifest.uri, validation, validation.stage_failure, 'first')
    else:
        reporting = report_success(repo, run_id, manifest.uri, validation, 'first')
    return {'manifest': manifest, 'validation': validation, 'reporting': reporting}


def read_failure(repo, ref):
    item = repo.read(ref)
    if isinstance(item, StageFailure):
        locations = [asdict(item.source)] if item.source else []
        reason = item.message
        completed = [r.id for r in item.completed]
    elif item.stage == '6.export':
        locations = [item.location]
        reason = item.reason
        completed = [r.id for r in (item.closure_ref, item.run_record_ref, item.final_snapshot_ref) if r]
    else:
        locations = list(item.localized_refs)
        reason = item.reason
        completed = list(item.completed_refs)
    return {'ref': ref.id, 'stage': item.stage, 'code': item.code, 'reason': reason,
            'locations': locations, 'completed': completed}


def readback(repo, run_id, site):
    """Use only the public reader and lost-response-safe pointer to locate evidence."""
    terminal = repo.read_terminal(run_id)
    attempt = repo.load_attempt(run_id)
    assert repo.read(attempt.terminal_ref) == terminal and terminal.ref == attempt.terminal_ref
    assert terminal.lifecycle_status == attempt.phase == 'terminal'
    closure = repo.read(terminal.closure_ref)
    result = {
        'run_id': run_id, 'terminal': terminal.ref.id, 'lifecycle_status': terminal.lifecycle_status,
        'deployment_disposition': terminal.deployment_disposition,
        'closure': terminal.closure_ref.id, 'closure_kind': closure.closure_kind,
        'head_status': terminal.head_status_at_finalization, 'run_record': None, 'snapshot': None,
        'eco_commits': [ref.id for ref in terminal.ordered_commit_ids],
        'audits': [], 'failures': [read_failure(repo, ref) for ref in terminal.failure_refs],
    }
    if terminal.run_record_ref:
        assert terminal.run_record_ref == closure.run_record_ref
        record = repo.read(terminal.run_record_ref)
        result['run_record'] = {'ref': terminal.run_record_ref.id, 'status': record.status}
        assert (terminal.final_snapshot_ref, terminal.ordered_commit_ids) == (
            record.final_snapshot_ref, record.ordered_commit_ids)
        audit_refs = (record.planning_ref, record.rule_ref)
    else:
        audit_refs = closure.completed
    for ref in audit_refs:
        if ref is not None:
            assert repo.read(ref).binding.context_ref == attempt.context_ref
            result['audits'].append(ref.id)
    if terminal.final_snapshot_ref:
        snapshot = repo.read(terminal.final_snapshot_ref)
        result['snapshot'] = {'ref': terminal.final_snapshot_ref.id, 'version': snapshot.version}
    if terminal.manifest_ref is None:
        assert terminal.validation_ref is terminal.reporting_ref is None
        return result

    manifest = repo.read(terminal.manifest_ref)
    validation = repo.read(terminal.validation_ref)
    reporting = repo.read(terminal.reporting_ref)
    assert (site / manifest.uri).read_bytes() == manifest.to_bytes()
    assert terminal.manifest_ref.digest == validation.manifest_ref.sha256
    assert sha256(validation.to_bytes()).hexdigest() == terminal.validation_ref.digest == reporting.validation_sha256
    assert sha256(reporting.to_bytes()).hexdigest() == terminal.reporting_ref.digest
    assert reporting.validation_failure == validation.stage_failure
    assert terminal.policy_ref == reporting.policy_ref == validation.policy_ref
    tool = repo.read(repo.load_checkpoint(run_id).tool_ref)
    source, = (row for row in tool.sources if row.uri == terminal.policy_ref.uri)
    policy = source.data
    assert sha256(policy).hexdigest() == terminal.policy_ref.sha256
    result['policy'] = {'uri': terminal.policy_ref.uri, 'sha256': terminal.policy_ref.sha256,
                        'production_acceptance': json.loads(policy)['production_acceptance']}
    result['manifest'] = {'ref': terminal.manifest_ref.id, 'uri': manifest.uri}
    result['validation'] = {
        'ref': terminal.validation_ref.id, 'disposition': validation.aggregate_disposition,
        'counts': dict(Counter(row.execution_status for row in validation.checks)),
        'deferred': [row.check_id for row in validation.checks if row.execution_status == 'deferred'],
    }
    reports = []
    for row in reporting.reports:
        if row.status == 'written':
            actual = (site / row.uri).read_bytes()
            assert (len(actual), sha256(actual).hexdigest()) == (row.size_bytes, row.actual_byte_sha256)
        reports.append(asdict(row))
    result['reporting'] = {'ref': terminal.reporting_ref.id, 'execution_status': reporting.execution_status,
                           'validation_sha256': reporting.validation_sha256, 'files': reports}

    for check in validation.checks:
        if check.check_id == 'cdl_semantics' and check.execution_status == 'fail':
            obj, = (item for item in manifest.objects if item.type == 'cdl')
            data = (site / obj.uri).read_bytes()
            assert sha256(data).hexdigest() == obj.actual_byte_sha256
            location, = check.localized_refs
            uri, line, column = location.rsplit(':', 2)
            assert uri == obj.uri
            result['trace'] = {
                'check': check.check_id, 'execution_status': check.execution_status, 'location': location,
                'field': check.details['field'], 'expected': check.details['expected']['value'],
                'actual': check.details['actual']['value'], 'artifact': asdict(obj),
                'line_text': data.decode('ascii').splitlines()[int(line) - 1], 'column': int(column),
            }
    return result


def generate(parent, cases=CASES, records=None):
    """Each case has its own checking run. Identical inputs reuse the first baseline."""
    repo = PublicationRepository()
    sites = {}
    result = {}
    if records is not None:
        records.mkdir(parents=True)
    for case in cases:
        family = INPUTS.get(case, 'normal')
        if family not in sites:
            sites[family] = stage_site(parent / family, family)
        site = sites[family]
        run_id = 'w031-' + case
        head = repo.load_head(family)
        _, baseline = capture(repo, site, run_id, lineage=family, head=head.id if head else None, budget=400)
        context = publish_stage2(repo, baseline)
        stage5 = Stage5Request.from_sealed(repo.load_attempt(run_id), context, idempotency_key='close')

        if case == 'freeze-failure':
            def interrupt_freeze(point):
                if point == 'close_stage5.freeze':
                    raise ArithmeticError('W031 RunRecord freeze failure')
            with patch.object(repo, '_fault_injector', interrupt_freeze):
                run_stage5(repo, stage5)
        else:
            run_stage5(repo, stage5)

        frozen = receipts(repo, site, case, run_id)
        closed = repo.load_attempt(run_id)
        request = FinalizePipelineRequest.from_closed(closed, idempotency_key='terminal', **frozen)
        before = repo.snapshot()
        returned = finalize_pipeline(repo, request)
        assert isinstance(returned, Stage6PipelineResult), returned
        actual = readback(repo, run_id, site)
        assert returned.ref.id == actual['terminal']
        after = repo.snapshot()
        assert after.heads == before.heads and after.generation == before.generation + 1
        assert repo.load_attempt(run_id).revision == closed.revision + 1
        result[case] = actual
        if records is not None:
            write_json(records / (case + '.json'), actual)
            if case == 'wrong-cdl':
                trace_dir = records / 'wrong-cdl-trace'
                trace_dir.mkdir()
                for name, data in (
                        ('terminal.json', encode_record(returned)),
                        ('validation.json', repo.read(returned.validation_ref).to_bytes()),
                        ('manifest.json', repo.read(returned.manifest_ref).to_bytes()),
                        ('output.cdl', (site / actual['trace']['artifact']['uri']).read_bytes())):
                    (trace_dir / name).write_bytes(data)
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('parent', type=Path)
    parser.add_argument('cases', nargs='*', metavar='CASE', help=', '.join(CASES))
    parser.add_argument('--records', type=Path, help='save reader observations and CDL trace to a new directory')
    args = parser.parse_args()
    for name in args.cases:
        if name not in CASES:
            parser.error(f'unknown case {name!r}')
    print(json.dumps(generate(args.parent.resolve(), args.cases or CASES, args.records), indent=2))
