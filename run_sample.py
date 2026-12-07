"""Run the bundled synthetic no-change cell in a new directory."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
from shutil import copytree
import sys

from layauto_v2 import pipeline
from layauto_v2.domain.publication import (
    FinalizePipelineRequest, InputsReady, RunRequest, Stage2Request,
    Stage5Request, Stage6PipelineResult,
)
from layauto_v2.repository import PublicationRepository


def run(destination):
    destination.mkdir(parents=True, exist_ok=False)
    site = destination / 'input'
    copytree(Path(__file__).resolve().parent / 'sample', site)
    repo = PublicationRepository()
    run_id = 'm1-server-sample'
    ready = pipeline.prepare_inputs(repo, RunRequest(run_id, 'sample', 'create', str(site / 'site_config.yaml')))
    if not isinstance(ready, InputsReady):
        raise RuntimeError(f'Could not read the sample inputs: {ready}')
    baseline = pipeline.publish_stage2(repo, Stage2Request.from_ready(ready, idempotency_key='init', fragment_budget=400))
    closed = pipeline.run_stage5(repo, Stage5Request.from_sealed(repo.load_attempt(run_id), baseline, idempotency_key='close'))
    if getattr(closed, 'run_record_ref', None) is None:
        raise RuntimeError(f'Stage 5 could not close the bundled sample: {closed}')
    manifest = pipeline.export_core_artifacts(repo, run_id, 'first')
    validation = pipeline.validate_core_artifacts(repo, run_id, manifest.uri)
    if validation.stage_failure is None:
        reporting = pipeline.report_success(repo, run_id, manifest.uri, validation, 'first')
    else:
        reporting = pipeline.report_failure(repo, run_id, manifest.uri, validation, validation.stage_failure, 'first')
    request = FinalizePipelineRequest.from_closed(
        repo.load_attempt(run_id), idempotency_key='terminal',
        manifest=manifest, validation=validation, reporting=reporting,
    )
    committed = pipeline.finalize_pipeline(repo, request)
    terminal = repo.read_terminal(run_id, require_current=True)
    if not isinstance(terminal, Stage6PipelineResult) or terminal.ref != committed.ref:
        raise RuntimeError('Terminal readback differs from the committed result')
    record = repo.read(terminal.run_record_ref)
    snapshot = repo.read(terminal.final_snapshot_ref)
    manifest = repo.read(terminal.manifest_ref)
    validation = repo.read(terminal.validation_ref)
    reporting = repo.read(terminal.reporting_ref)
    if (site / manifest.uri).read_bytes() != manifest.to_bytes():
        raise RuntimeError(f'Unexpected manifest bytes: {manifest.uri}')
    files = []
    for obj in [*manifest.objects, *(r for r in reporting.reports if r.status == 'written')]:
        actual = (site / obj.uri).read_bytes()
        if (len(actual), sha256(actual).hexdigest()) != (obj.size_bytes, obj.actual_byte_sha256):
            raise RuntimeError(f'Unexpected output bytes: {obj.uri}')
        files.append({'path': str((site / obj.uri).relative_to(destination)), 'bytes': len(actual), 'sha256': obj.actual_byte_sha256})
    counts = dict(Counter(row.execution_status for row in validation.checks))
    summary = {
        'run_id': run_id, 'terminal_ref': terminal.ref.id, 'lifecycle_status': terminal.lifecycle_status,
        'deployment_disposition': terminal.deployment_disposition, 'snapshot_version': snapshot.version,
        'run_status': record.status, 'eco_commits': len(terminal.ordered_commit_ids), 'checks': counts,
        'deferred_checks': [row.check_id for row in validation.checks if row.execution_status == 'deferred'],
        'manifest': str((site / manifest.uri).relative_to(destination)), 'files': files,
    }
    text = json.dumps(summary, ensure_ascii=False, indent=2) + '\n'
    (destination / 'terminal.json').write_text(text, encoding='utf-8')
    print(text, end='')
    return (terminal.lifecycle_status == 'terminal' and terminal.deployment_disposition == 'requires_review'
            and snapshot.version == 0 and record.status == 'no_change' and not terminal.ordered_commit_ids
            and counts == {'pass': 6, 'deferred': 5} and len(files) == 5)


if __name__ == '__main__':
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument('directory', type=Path, help='a new directory for this run')
    destination = args.parse_args().directory.resolve()
    if destination.exists():
        args.error(f'please supply a new directory: {destination}')
    sys.exit(0 if run(destination) else 2)
