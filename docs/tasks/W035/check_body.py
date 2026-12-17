"""Compare the eight W003 body cases with public, per-run terminal readbacks."""
import argparse
from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
import json
from pathlib import Path
import platform
from shutil import copyfile
from subprocess import check_output
from tempfile import TemporaryDirectory

import yaml
from layauto_v2 import pipeline
from layauto_v2.domain.policy import BODY, CONTACT_ENCLOSURE, REQUIRED_M1_RULES
from layauto_v2.domain.publication import (
    FinalizePipelineRequest, InputsReady, RunRequest, SealedContext, Stage2Request, Stage5Request,
)
from layauto_v2.repository import PublicationRepository
from w005_cases import FIXTURE, apply_case, copy_input, rebind
from w018_cases import COORDINATE_URI, select_projection
from w022_cases import COMPLETE


def sealed_evidence(repo, attempt, head, terminal, record, failure, name):
    """Independently check the W035 proposal against W014 sources and the public audits."""
    components = json.loads(Path(__file__).with_name('body-components.json').read_text())
    sample, = (item for item in components['cases'] if item['case'] == name)
    if not any((i['code'], i['uri'], i['field']) == (failure.code, failure.source.uri, failure.source.field)
               for i in sample['issues']):
        return False
    if not (record.binding.context_ref == attempt.context_ref and record.binding.head_ref == head
            and record.failure_ref in terminal.failure_refs and terminal.final_snapshot_ref == record.final_snapshot_ref):
        return False
    planning = repo.read(record.planning_ref)
    required = {'body_wrong_rail': BODY, 'body_enclosure': CONTACT_ENCLOSURE}.get(name)
    if required is None:
        if record.rule_ref is not None or failure.stage != 'stage4':
            return False
        audit = planning
    else:
        if planning.issues or record.rule_ref is None or failure.stage != 'stage5':
            return False
        audit = repo.read(record.rule_ref)
        ids = [row['id'] for row in audit.checks]
        if sorted(ids) != sorted(REQUIRED_M1_RULES):
            return False
        if not any(row['id'] == required and row['status'] == 'violation' for row in audit.checks):
            return False
    return (planning.binding == audit.binding == record.binding and bool(audit.issues)
            and audit.issues[0].code == failure.code and audit.issues[0].sources[0] == failure.source)


def observe(name):
    with TemporaryDirectory() as tmp:
        site = copy_input(Path(tmp))
        case = apply_case(site, name)
        # W005 reader failures use the original header. Rebinding would repair wrong GDS hashes.
        if name not in ('missing_body_operator', 'missing_body_context', 'body_wrong_binding'):
            select_projection(site)
            copyfile(COMPLETE, site / COORDINATE_URI)
            rebind(site)
        repo = PublicationRepository()
        run = 'pm-' + name
        ready = pipeline.prepare_inputs(repo, RunRequest(run, run, 'read', str(site / 'site_config.yaml')))
        if isinstance(ready, InputsReady):
            request = Stage2Request.from_ready(ready, idempotency_key='publish', fragment_budget=400)
            outcome = pipeline.publish_stage2(repo, request)
            if isinstance(outcome, SealedContext):
                close = Stage5Request.from_sealed(repo.load_attempt(run), outcome, idempotency_key='close')
                pipeline.run_stage5(repo, close)
                final = FinalizePipelineRequest.from_closed(repo.load_attempt(run), idempotency_key='finish')
                pipeline.finalize_pipeline(repo, final)
        attempt = repo.load_attempt(run)
        head = repo.load_head(run)
        terminal = repo.read_terminal(run)
        row = dict(case=name, expected_phase=case['phase'], expected_code=case['expected_issue'],
                   phase=attempt.phase, has_head=head is not None, sealed=attempt.context_ref is not None,
                   matches=False)
        if terminal is None:
            return row
        closure = repo.read(terminal.closure_ref)
        record_ref = getattr(closure, 'run_record_ref', None)
        if not record_ref:
            return row
        record = repo.read(record_ref)
        if not record.failure_ref:
            return row
        failure = repo.read(record.failure_ref)
        source = failure.source
        located = False
        if source:
            path = site / source.uri
            located = (source.sha256 == sha256(path.read_bytes()).hexdigest() if path.is_file() else
                       name == 'missing_body_context' and source.sha256 is None and
                       source.uri.endswith('body/context.json'))
            row.update(uri=str(path.relative_to(site)), field=source.field, line=source.line)
        row.update(stage=failure.stage, actual_code=failure.code, status=record.status, located=located,
                   disposition=terminal.deployment_disposition, eco_count=len(getattr(terminal, 'ordered_commit_ids', ())),
                   manifest=getattr(terminal, 'manifest_ref', None) is not None)
        sealed = case['phase'] == 'sealed_no_publication'
        if head is not None:
            state = repo.read(head)
            row['stable_v0'] = (state.version == 0 and not state.eco_commits and
                                state.snapshot_ref == getattr(record, 'final_snapshot_ref', None) and
                                repo.read(state.snapshot_ref).version == 0)
            row['audit_matches'] = (sealed and located and row['stable_v0'] and
                                    sealed_evidence(repo, attempt, head, terminal, record, failure, name))
        expected = case['future_runtime_assertions']
        row['matches'] = (row['phase'] == 'terminal' and row['sealed'] == row['has_head'] == sealed
                          and (row['audit_matches'] if sealed else failure.stage == 'stage1') and located
                          and record.status == ('sealed_no_publication' if sealed else 'precontext_failure')
                          and failure.code == case['expected_issue'] and row['disposition'] == expected['terminal']
                          and row['eco_count'] == expected['eco_commit_count']
                          and row['manifest'] == expected['normal_export_manifest'])
        return row


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--jobs', type=int, default=1)
    args = parser.parse_args()
    root = Path(pipeline.__file__).resolve().parents[1]
    names = [item['id'] for item in json.loads((FIXTURE / 'failures/cases.json').read_text())['cases']
             if 'body' in item['id']]
    assert len(names) == 8
    with ProcessPoolExecutor(max_workers=args.jobs) as pool:
        rows = list(pool.map(observe, names))
    print(json.dumps(dict(commit=check_output(['git', '-C', str(root), 'rev-parse', 'HEAD'], text=True).strip(),
                          python=platform.python_version(), yaml=yaml.__version__, cases=rows),
                     indent=2, ensure_ascii=False))
    raise SystemExit(0 if all(r['matches'] for r in rows) else 1)
