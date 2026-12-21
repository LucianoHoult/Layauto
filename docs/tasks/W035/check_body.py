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
from unittest.mock import patch

import yaml
from layauto_v2 import constraints, pipeline
from layauto_v2.domain.policy import BODY, CONTACT_ENCLOSURE, REQUIRED_M1_RULES, TERMINAL_GRAPH
from layauto_v2.domain.publication import (
    FinalizePipelineRequest, InputsReady, RunRequest, SealedContext, Stage2Request, Stage5Request,
)
from layauto_v2.repository import PublicationRepository
from w005_cases import FIXTURE, apply_case, copy_input, rebind
from w018_cases import COORDINATE_URI, select_projection
from w022_cases import COMPLETE


PRIMARY_FIELDS = {
    'body_wrong_type': '/associations/0',
    'body_disconnected': '/associations/0',
    'body_ambiguous': '/shapes/4',
    'body_enclosure': '/shapes/4',
    'body_wrong_rail': '/associations/0/expected_semantic_rail',
}


def rule_evidence(checks, required, site):
    """For the two single-fault fixtures, require nine passes and three physical witnesses."""
    by_id = {row['id']: row for row in checks}
    if len(checks) != len(REQUIRED_M1_RULES) or set(by_id) != set(REQUIRED_M1_RULES):
        return False
    if any(row['status'] != ('violation' if key == required else 'pass') for key, row in by_id.items()):
        return False
    raw = (site / 'body/context.json').read_bytes()
    digest = sha256(raw).hexdigest()
    shapes = {shape['id']: shape['bbox'] for shape in json.loads(raw)['shapes']}
    x, y, xx, yy = shapes['TN.ext']
    a, b, aa, bb = shapes['MN.ext']
    margins = x - a, y - b, aa - xx, bb - yy

    def witness(rule, kind, ids, fields):
        hits = [o for o in by_id[rule].get('observations', ())
                if o['kind'] == kind and tuple(o['object_ids'][:len(ids)]) == ids]
        if len(hits) != 1 or hits[0]['status'] != by_id[rule]['status']:
            return None
        actual = {s['field'] for s in hits[0]['sources']
                  if s['uri'] == 'body/context.json' and s['sha256'] == digest}
        return hits[0]['facts'] if fields <= actual else None

    path = witness(BODY, 'body_to_rail', ('MN0',), {'/associations/0'})
    tap = witness(CONTACT_ENCLOSURE, 'external_enclosure', ('TN.ext', 'MN.ext'), {'/shapes/4', '/shapes/2'})
    net = witness(TERMINAL_GRAPH, 'terminal_relation', ('MN0', 'B'), {'/associations/0'})
    return bool(path and tap and net
                and path['claim'] == ('VDD' if required == BODY else 'VSS')
                and path['observed_nets'] == net['observed_nets'] == ('VSS',)
                and net['declared_net'] == 'VSS' and net['domain'] == 'external_body_path'
                and tap['side'] == 'rail' and tap['threshold_nm'] == 1 and tap['margins_nm'] == margins
                and min(margins) == (0 if required == CONTACT_ENCLOSURE else 2))


def sealed_evidence(repo, attempt, head, terminal, record, failure, name, calls, site):
    """Check the specific first cause, version, calls and frozen measurements."""
    if (failure.source.uri != 'body/context.json' or failure.source.field != PRIMARY_FIELDS[name]
            or failure.source.sha256 != sha256((site / 'body/context.json').read_bytes()).hexdigest()):
        return False
    if not (record.binding.context_ref == attempt.context_ref and record.binding.head_ref == head
            and record.failure_ref in terminal.failure_refs and terminal.final_snapshot_ref == record.final_snapshot_ref):
        return False
    planning = repo.read(record.planning_ref)
    required = {'body_wrong_rail': BODY, 'body_enclosure': CONTACT_ENCLOSURE}.get(name)
    if required is None:
        if calls or record.rule_ref is not None or failure.stage != 'stage4':
            return False
        audit = planning
    else:
        if len(calls) != 1 or planning.issues or record.rule_ref is None or failure.stage != 'stage5':
            return False
        audit = repo.read(record.rule_ref)
        version, = calls
        if not (version.version == 0 and version.context_ref == attempt.context_ref
                and version.checkpoint_ref == attempt.checkpoint_ref and version.head_ref == head
                and version.snapshot_ref == record.final_snapshot_ref and rule_evidence(audit.checks, required, site)):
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
        calls = []
        if isinstance(ready, InputsReady):
            request = Stage2Request.from_ready(ready, idempotency_key='publish', fragment_budget=400)
            outcome = pipeline.publish_stage2(repo, request)
            if isinstance(outcome, SealedContext):
                close = Stage5Request.from_sealed(repo.load_attempt(run), outcome, idempotency_key='close')
                with patch.object(constraints, 'check_rules', wraps=constraints.check_rules) as checker:
                    pipeline.run_stage5(repo, close)
                calls = [call.args[0].version for call in checker.call_args_list]
                final = FinalizePipelineRequest.from_closed(repo.load_attempt(run), idempotency_key='finish')
                pipeline.finalize_pipeline(repo, final)
        attempt = repo.load_attempt(run)
        head = repo.load_head(run)
        terminal = repo.read_terminal(run)
        row = dict(case=name, expected_phase=case['phase'], expected_code=case['expected_issue'],
                   phase=attempt.phase, rule_calls=len(calls), has_head=head is not None, sealed=attempt.context_ref is not None,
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
                                    sealed_evidence(repo, attempt, head, terminal, record, failure, name, calls, site))
        expected = case['future_runtime_assertions']
        row['matches'] = (row['phase'] == 'terminal' and row['sealed'] == row['has_head'] == sealed
                          and (row['audit_matches'] if sealed else not calls and failure.stage == 'stage1') and located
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
