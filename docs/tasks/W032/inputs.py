"""Prepare W031's normal sample, then capture and seal it through product APIs."""
from hashlib import sha256
import json
from pathlib import Path

from docs.tasks.W028.example import stage_normal
from layauto_v2 import pipeline
from layauto_v2.domain.publication import InputsReady, RunRequest, Stage2Request, Stage5Request
from layauto_v2.repository import PublicationRepository
from w005_cases import FIXTURE


def prepare_normal(parent: Path, run_id: str) -> tuple[Path, PublicationRepository, Stage5Request]:
    # Only this preparation helper comes from the worked examples. It creates real
    # files (including the separate Stage 6 goldens) before any product call.
    parent.mkdir(parents=True, exist_ok=True)
    root = stage_normal(parent.resolve())
    repository = PublicationRepository()
    request = RunRequest(run_id, run_id, 'create', str(root / 'site_config.yaml'))
    ready = pipeline.prepare_inputs(repository, request)
    assert isinstance(ready, InputsReady), f'prepare_inputs returned {type(ready).__name__}'
    context = pipeline.publish_stage2(repository, Stage2Request.from_ready(
        ready, idempotency_key='initialize', fragment_budget=400))
    attempt = repository.load_attempt(run_id)
    assert attempt.phase == 'sealed_open' and context.checkpoint_ref == ready.checkpoint_ref
    return root, repository, Stage5Request.from_sealed(attempt, context, idempotency_key='close')


def input_evidence(root: Path, repo: PublicationRepository, run_id: str) -> dict:
    """Compare captured bytes to disk and to the original W003/W004 raw specimen."""
    attempt = repo.load_attempt(run_id)
    checkpoint = repo.read(attempt.checkpoint_ref)
    tool = repo.read(checkpoint.tool_ref)
    parse = repo.read(checkpoint.parse_ref)
    assert tool.run_id == parse.run_id == run_id and parse.tool_ref == checkpoint.tool_ref
    assert tool.execution_status == 'completed' and parse.result.status == 'success'

    header = json.loads((root / 'query/header.json').read_bytes())
    bound = {entry['uri']: entry['sha256'] for entry in header['closure']['entries'] + header['raw']}
    caches = {f'query/normalized/{cap}.yaml' for cap in {row['capability'] for row in header['raw']}}
    assert len(header['raw']) == 9 and len(caches) == 4
    reads = {event.uri: event for event in tool.events if event.operation == 'read'}
    sources = {}
    prepared_files = {}
    for source in sorted(tool.sources, key=lambda item: item.uri):
        # The optional cache probes use absolute URIs. Print paths relative to this input root.
        uri = (root / source.uri).relative_to(root).as_posix()
        data = (root / uri).read_bytes()
        digest = sha256(data).hexdigest()
        assert source.data == data and source.sha256 == reads[source.uri].sha256 == digest
        assert Path(reads[source.uri].path) == root / uri
        if uri in bound:
            assert digest == bound[uri], uri
        sources[uri] = {'bytes': len(data), 'sha256': digest}
        original = FIXTURE / uri
        before = sha256(original.read_bytes()).hexdigest() if original.is_file() else None
        if before != digest:
            prepared_files[uri] = {'w003_sha256': before, 'prepared_sha256': digest}
    assert set(sources) == set(bound) | caches | {'query/header.json'}
    assert set(prepared_files) == {'query/header.json', 'tech.json', 'tech/layer-discretization.yaml'}
    return {
        'run': run_id, 'checkpoint': attempt.checkpoint_ref.id, 'tool': checkpoint.tool_ref.id,
        'tool_name': tool.tool_name, 'tool_mode': tool.mode, 'parse': checkpoint.parse_ref.id,
        'context': attempt.context_ref.id, 'header_closure_sha256': header['closure']['sha256'],
        'raw': {row['uri']: row['capability'] for row in header['raw']},
        'checked_cache_paths': sorted(caches), 'prepared_files': prepared_files, 'sources': sources,
    }
