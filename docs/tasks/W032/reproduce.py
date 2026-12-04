"""Rebuild one synthetic release and save PM-readable copies of its actual files."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import platform
import subprocess
from importlib.metadata import version

from layauto_v2 import pipeline
from layauto_v2.domain.publication import FinalizePipelineRequest, Stage6PipelineResult
from layauto_v2.domain.publication_codec import encode_record

from facts import read_facts
from inputs import input_evidence, prepare_normal


def write_json(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def reproduce(parent):
    product = Path(pipeline.__file__).resolve().parents[1]
    revision = subprocess.check_output(['git', '-C', product, 'rev-parse', 'HEAD'], text=True).strip()
    parent.mkdir(parents=True, exist_ok=False)
    run = 'w032-normal'
    site, repo, request = prepare_normal(parent, run)
    inputs = input_evidence(site, repo, run)
    closure = pipeline.run_stage5(repo, request)
    record = repo.read(closure.run_record_ref)
    head = repo.read(record.binding.head_ref)
    snapshot = repo.read(head.snapshot_ref)
    assert record.status == 'no_change' and record.ordered_commit_ids == head.eco_commits == ()
    assert head.snapshot_ref == record.final_snapshot_ref and snapshot.version == head.version == 0
    planning = repo.read(record.planning_ref)
    rules = repo.read(record.rule_ref)
    assert planning.binding == rules.binding == record.binding
    assert not planning.issues and not rules.issues
    assert len(rules.checks) == 10 and all(row['status'] == 'pass' for row in rules.checks)

    manifest = pipeline.export_core_artifacts(repo, run, 'core')
    validation = pipeline.validate_core_artifacts(repo, run, manifest.uri)
    assert validation.stage_failure is None and validation.aggregate_disposition == 'requires_review'
    reporting = pipeline.report_success(repo, run, manifest.uri, validation, 'both')
    final = FinalizePipelineRequest.from_closed(repo.load_attempt(run), idempotency_key='finish',
                                                manifest=manifest, validation=validation, reporting=reporting)
    reply = pipeline.finalize_pipeline(repo, final)
    terminal = repo.read_terminal(run, require_current=True)
    assert isinstance(terminal, Stage6PipelineResult) and terminal == reply
    attempt = repo.load_attempt(run)
    assert terminal.ref == attempt.terminal_ref and terminal.closure_ref == attempt.closure_ref
    assert terminal.run_record_ref == closure.run_record_ref == manifest.run_record_ref
    assert terminal.final_snapshot_ref == manifest.final_snapshot_ref == head.snapshot_ref
    assert terminal.ordered_commit_ids == manifest.ordered_commit_ids == record.ordered_commit_ids
    assert repo.load_head(run) == record.binding.head_ref
    assert terminal.lifecycle_status == 'terminal' and terminal.deployment_disposition == 'requires_review'
    assert terminal.head_status_at_finalization == 'current' and not terminal.failure_refs
    assert terminal.policy_ref == reporting.policy_ref == validation.policy_ref
    assert inputs['sources'][terminal.policy_ref.uri]['sha256'] == terminal.policy_ref.sha256

    out = parent / 'normal'
    out.mkdir()
    # The release URIs remain intact under input/. Copy bytes unchanged to short
    # review paths, verifying each against its published content ref or receipt.
    for name, ref, data in (
            ('terminal.json', terminal.ref, encode_record(terminal)),
            ('run-record.json', terminal.run_record_ref, encode_record(record)),
            ('manifest.json', terminal.manifest_ref, (site / manifest.uri).read_bytes()),
            ('validation.json', terminal.validation_ref, validation.to_bytes()),
            ('reporting.json', terminal.reporting_ref, reporting.to_bytes())):
        restored = repo.read(ref)
        stored = restored.to_bytes() if hasattr(restored, 'to_bytes') else encode_record(restored)
        assert stored == data and sha256(data).hexdigest() == ref.digest
        (out / name).write_bytes(data)
    assert reporting.validation_sha256 == terminal.validation_ref.digest
    assert {o.type for o in manifest.objects} == {'gds', 'cdl', 'json'}
    assert {r.role for r in reporting.reports} == {'human_report', 'machine_report'}
    assert all(r.status == 'written' for r in reporting.reports)
    for item in (*manifest.objects, *reporting.reports):
        data = (site / item.uri).read_bytes()
        assert (len(data), sha256(data).hexdigest()) == (item.size_bytes, item.actual_byte_sha256)
        (out / Path(item.uri).name).write_bytes(data)

    machine = json.loads((out / 'report.json').read_bytes())
    human = (out / 'report.md').read_text(encoding='utf-8')
    assert machine['validation'] == json.loads(validation.to_bytes())
    assert machine['manifest'] == json.loads(manifest.to_bytes())
    assert machine['run']['id'] == run and machine['run']['status'] == 'no_change'
    assert machine['check_counts'] == {'pass': 6, 'deferred': 5} and machine['terminal_publication'] == 'pending'
    assert all(token in human for token in [run, 'no_change', 'requires_review', *[r.check_id for r in validation.checks]])
    facts = read_facts(site, manifest)
    write_json(out / 'inputs.json', inputs)
    write_json(out / 'trace.json', {
        'source_revision': revision, 'python': platform.python_version(), 'platform': platform.system(),
        'PyYAML': version('PyYAML'), 'run': run, 'run_links': machine['run'],
        'version': snapshot.version, 'ordered_commit_ids': list(record.ordered_commit_ids),
        'terminal_ref': terminal.ref.id, 'lifecycle_status': terminal.lifecycle_status,
        'deployment_disposition': terminal.deployment_disposition, 'head_status': terminal.head_status_at_finalization,
        'manifest_ref': terminal.manifest_ref.id, 'validation_ref': terminal.validation_ref.id,
        'reporting_ref': terminal.reporting_ref.id, 'checks': machine['check_counts'], 'facts': facts,
    })
    print(out / 'trace.json')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('destination', type=Path, help='new directory for staged inputs, outputs and evidence')
    reproduce(parser.parse_args().destination.resolve())
