"""Publication races and content identity at the public Stage 6 boundary."""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from hashlib import sha256
from pathlib import Path
from threading import Barrier, Event

import pytest

from docs.tasks.W027.example import publish_sample
from docs.tasks.W028.example import stage_normal
from layauto_v2 import pipeline
from layauto_v2.domain.artifacts import ArtifactManifest, ExportError
from layauto_v2.domain.publication import (
    ContentRef, FinalizePipelineRequest, PipelineResult, PublicationUnavailable, RunAttempt, RunRequest,
    Stage5Request,
)
from layauto_v2.domain.publication_codec import content_ref, decode_record, encode_record
from layauto_v2.repository import PublicationRepository, RepositoryConflict
from layauto_v2.validation import ValidationResult
from w023_cases import capture


@pytest.fixture(scope='module')
def observations(tmp_path_factory):
    site = stage_normal(tmp_path_factory.mktemp('terminal'))
    repo, baseline = publish_sample(site, 'w030-demo')
    run = 'checking-run'
    _, publication = capture(repo, site, run, head=baseline.expected_head_ref.id,
                             lineage=baseline.lineage_id, budget=400)
    context = pipeline.publish_stage2(repo, publication)
    stage5 = Stage5Request.from_sealed(repo.load_attempt(run), context, idempotency_key='close')
    pipeline.run_stage5(repo, stage5)
    closed = repo.load_attempt(run)
    manifest = pipeline.export_core_artifacts(repo, run, 'first')
    assert manifest.final_snapshot_ref.run_id == baseline.run_id != run
    first = pipeline.validate_core_artifacts(repo, run, manifest.uri)
    earlier_report = pipeline.report_success(repo, run, manifest.uri, first, 'observed')

    gds, = (obj for obj in manifest.objects if obj.type == 'gds')
    (site / gds.uri).unlink()
    second = pipeline.validate_core_artifacts(repo, run, manifest.uri)
    later_report = pipeline.report_failure(repo, run, manifest.uri, second, second.stage_failure, 'observed')
    assert first.manifest_ref == second.manifest_ref
    assert first.aggregate_disposition == 'requires_review' and second.aggregate_disposition == 'reject'
    first_request, second_request = (
        FinalizePipelineRequest.from_closed(closed, idempotency_key='terminal', manifest=manifest,
                                            validation=validation, reporting=receipt)
        for validation, receipt in ((first, earlier_report), (second, later_report))
    )
    # Make rereading any paths from the submitted envelopes impossible, including on first publish.
    site.rename(site.with_name('archived-after-both-reports'))
    return repo, first_request, second_request, stage5


@pytest.fixture
def closed(observations, monkeypatch):
    repo, *records = observations
    # Each scenario starts from the same immutable repository root and two real observations.
    monkeypatch.setattr(repo, '_root', repo._root)
    return repo, *records


def conflict(code, function, *args, **kwargs):
    with pytest.raises(RepositoryConflict) as caught:
        function(*args, **kwargs)
    assert caught.value.code == code
    return str(caught.value)


def complete(repo, req, disposition):
    result = repo.read_terminal(req.run_id)
    attempt = repo.load_attempt(req.run_id)
    assert result.lifecycle_status == 'terminal' and result.deployment_disposition == disposition
    assert attempt.phase == 'terminal' and attempt.revision == req.expected_revision + 1
    assert attempt.terminal_ref == result.ref and repo.read(attempt.terminal_ref) == result
    assert attempt.closure_ref == req.closure_ref == result.closure_ref
    for ref, data in ((result.manifest_ref, req.manifest_bytes), (result.validation_ref, req.validation_bytes),
                      (result.reporting_ref, req.reporting_bytes)):
        assert repo.read(ref).to_bytes() == data
        assert ref.digest == sha256(data).hexdigest()
    assert repo.read(result.closure_ref).run_record_ref == result.run_record_ref
    assert repo.read(result.run_record_ref).final_snapshot_ref == result.final_snapshot_ref
    for ref in result.failure_refs:
        assert repo.read(ref).run_id == req.run_id
    pointers = [ref for ref in repo.snapshot().content_refs if ref.kind == 'pipeline_result' and ref.run_id == req.run_id]
    assert pointers == [result.ref]
    return result


def refused_policy_capture(repo, req, tool_ref):
    root = repo._root
    message = conflict('RefConflict', pipeline.finalize_pipeline, repo, req)
    assert tool_ref.id in message and repo._root is root
    assert repo.load_attempt(req.run_id).phase == 'stage5_closed'
    assert repo.read_terminal(req.run_id) is None and repo.replay_terminal(req) is None
    return message


@pytest.mark.parametrize('fault', ['missing', 'corrupt'])
def test_terminal_requires_readable_checking_run_capture(closed, fault):
    repo, req, _, _ = closed
    checkpoint = repo.load_checkpoint(req.run_id)
    contents = dict(repo._root.contents)
    if fault == 'missing':
        del contents[checkpoint.tool_ref]
    else:
        contents[checkpoint.tool_ref] = contents[checkpoint.ref]
    repo._root = replace(repo._root, contents=tuple(contents.items()))
    refused_policy_capture(repo, req, checkpoint.tool_ref)


@pytest.mark.parametrize('fault', ['wrong-uri', 'different-bytes'])
def test_terminal_checks_selected_source_uri_and_byte_digest(closed, monkeypatch, fault):
    repo, req, _, _ = closed
    policy = ValidationResult.from_bytes(req.validation_bytes).policy_ref
    checkpoint = repo.load_checkpoint(req.run_id)
    capture = repo.read(checkpoint.tool_ref)
    original, = (s for s in capture.sources if s.uri == policy.uri)
    changed = (replace(original, uri=original.uri + '.copy') if fault == 'wrong-uri'
               else replace(original, data=original.data + b'\n'))
    events = []
    for event in capture.events:
        if event.operation == 'read' and event.uri == original.uri:
            if fault == 'wrong-uri':
                event = replace(event, uri=changed.uri, path=event.path + '.copy')
            else:
                event = replace(event, sha256=changed.sha256)
        events.append(event)
    alternative = replace(capture, events=tuple(events),
                          sources=tuple(changed if s == original else s for s in capture.sources))
    contents = dict(repo._root.contents)
    tool_ref = repo._put(contents, alternative)
    checkpoint_ref = repo._put(contents, replace(checkpoint, tool_ref=tool_ref))
    repo._root = replace(repo._root, contents=tuple(contents.items()))

    # Redirect just checkpoint selection. Both replacement records pass the real content-addressed reader.
    original_checkpoint_ref = checkpoint.ref
    read = repo._read

    def select_checkpoint(root, ref):
        return read(root, checkpoint_ref if ref == original_checkpoint_ref else ref)

    monkeypatch.setattr(PublicationRepository, '_read', staticmethod(select_checkpoint))
    assert policy.uri in refused_policy_capture(repo, req, tool_ref)


def test_same_request_replays_after_published_capture_becomes_unavailable(closed):
    repo, req, _, _ = closed
    tool_ref = repo.load_checkpoint(req.run_id).tool_ref
    winner = pipeline.finalize_pipeline(repo, req)
    contents = dict(repo._root.contents)
    del contents[tool_ref]
    root = replace(repo._root, contents=tuple(contents.items()))
    repo._root = root
    assert pipeline.finalize_pipeline(repo, req).ref == repo.read_terminal(req.run_id).ref == winner.ref
    assert repo._root is root


def test_export_failure_without_policy_receipts_can_close_with_missing_capture(closed):
    repo, req, _, _ = closed
    with pytest.raises(ExportError) as failed:
        pipeline.export_core_artifacts(repo, req.run_id, '')
    assert failed.value.code == 'InvalidPathToken'
    request = FinalizePipelineRequest.from_closed(repo.load_attempt(req.run_id), idempotency_key='export-failed',
                                                  export_error=failed.value)
    contents = dict(repo._root.contents)
    del contents[repo.load_checkpoint(req.run_id).tool_ref]
    repo._root = replace(repo._root, contents=tuple(contents.items()))
    result = pipeline.finalize_pipeline(repo, request)
    assert result == repo.read_terminal(req.run_id) and result.deployment_disposition == 'reject'
    assert result.policy_ref is result.validation_ref is result.reporting_ref is None
    assert repo.read(result.failure_refs[0]).code == failed.value.code


def test_mixed_observations_of_identical_manifest_never_install_a_root(closed):
    repo, earlier, later, _ = closed
    assert earlier.manifest_bytes == later.manifest_bytes
    assert earlier.validation_bytes != later.validation_bytes and earlier.reporting_bytes != later.reporting_bytes
    before = repo.snapshot()
    for validation_request, other in ((earlier, later), (later, earlier)):
        mixed = replace(validation_request, reporting_bytes=other.reporting_bytes)
        message = conflict('BindingConflict', pipeline.finalize_pipeline, repo, mixed)
        assert 'validation_sha256' in message
        assert repo.replay_terminal(mixed) is None and repo.read_terminal(mixed.run_id) is None
    assert repo.snapshot() == before


def test_first_publication_checks_revision_lineage_closure_phase_and_snapshot_owner(closed):
    repo, req, _, stage5 = closed
    before = repo.snapshot()
    for code, altered in (
        ('RevisionConflict', replace(req, expected_revision=req.expected_revision - 1)),
        ('BindingConflict', replace(req, lineage_id='stranger')),
        ('BindingConflict', replace(req, closure_ref=replace(req.closure_ref, digest='0' * 64))),
        ('TransitionConflict', replace(req, run_id=stage5.expected_head_ref.run_id,
                                       closure_ref=replace(req.closure_ref, run_id=stage5.expected_head_ref.run_id))),
    ):
        conflict(code, repo.finalize_pipeline, altered)
    manifest = ArtifactManifest.from_bytes(req.manifest_bytes)
    for altered in (
        replace(manifest, final_snapshot_ref=replace(manifest.final_snapshot_ref, run_id=req.run_id)),
        replace(manifest, run_record_ref=replace(manifest.run_record_ref, digest='f' * 64)),
    ):
        conflict('BindingConflict', repo.finalize_pipeline, replace(req, manifest_bytes=altered.to_bytes()))
    assert repo.snapshot() == before


@pytest.mark.parametrize('mode', [{'requested_mode': 'live'}, {'execution_mode': 'explicit_partial'}])
def test_terminal_guard_reads_modes_from_actual_attempt(closed, mode):
    repo, req, _, _ = closed
    attempt = repo.load_attempt(req.run_id)
    # create_attempt prevents these modes today. Model an attempt from another execution profile.
    modified = replace(attempt, request=replace(attempt.request, **mode))
    root = repo._root
    contents = dict(root.contents)
    reference = repo._put(contents, modified)
    attempts = dict(root.attempts)
    attempts[req.run_id] = reference
    repo._root = replace(root, contents=tuple(contents.items()), attempts=tuple(attempts.items()))
    before = repo.snapshot()
    conflict('ModeConflict', repo.finalize_pipeline, req)
    assert repo.snapshot() == before


def test_pre_switch_storage_error_preserves_complete_closed_root_and_retry(closed, monkeypatch):
    repo, req, _, _ = closed
    before = repo.snapshot()
    seen = []

    def fault(point):
        if point == 'finalize_pipeline.before_switch':
            seen.append(repo.snapshot())
            assert repo.read_terminal(req.run_id) is None and repo.replay_terminal(req) is None
            raise OSError('terminal storage offline')

    with monkeypatch.context() as patch:
        patch.setattr(repo, '_fault_injector', fault)
        diagnostic = pipeline.finalize_pipeline(repo, req)
    assert isinstance(diagnostic, PublicationUnavailable)
    assert diagnostic.attempt == repo.load_attempt(req.run_id)
    assert diagnostic.attempt.closure_ref == req.closure_ref and diagnostic.attempt.terminal_ref is None
    assert diagnostic.causes[0].message == 'terminal storage offline'
    assert seen == [before] and repo.snapshot() == before
    assert pipeline.finalize_pipeline(repo, req) == complete(repo, req, 'requires_review')
    after = repo.snapshot()
    assert after.generation == before.generation + 1 and after.idempotency_count == before.idempotency_count + 1
    assert after.heads == before.heads


def test_response_loss_replay_after_competitor_and_terminal_writes(closed, monkeypatch):
    repo, req, other, stage5 = closed
    before = repo.snapshot()

    switched, reader_entered, competitor_entered = Event(), Event(), Event()

    def fault(point):
        if point == 'finalize_pipeline.after_switch':
            switched.set()
            assert reader_entered.wait(30) and competitor_entered.wait(30)
            raise OSError('response lost')

    def compete():
        assert switched.wait(30)
        competitor_entered.set()
        conflict('TransitionConflict', repo.finalize_pipeline, replace(other, idempotency_key='racing-writer'))

    def read_during_lost_response():
        assert switched.wait(30)
        reader_entered.set()
        return complete(repo, req, 'requires_review')

    with monkeypatch.context() as patch, ThreadPoolExecutor(max_workers=3) as pool:
        patch.setattr(repo, '_fault_injector', fault)
        competing = pool.submit(compete)
        reading = pool.submit(read_during_lost_response)
        writing = pool.submit(repo.finalize_pipeline, req)
        with pytest.raises(OSError, match='response lost'):
            writing.result(timeout=60)
        competing.result(timeout=60)
        assert reading.result(timeout=60) == repo.replay_terminal(req)
    winner = complete(repo, req, 'requires_review')
    after = repo.snapshot()
    assert (after.generation, after.idempotency_count, after.heads) == (
        before.generation + 1, before.idempotency_count + 1, before.heads)
    for altered in (other, replace(req, validation_bytes=other.validation_bytes),
                    replace(req, reporting_bytes=other.reporting_bytes),
                    replace(req, manifest_bytes=req.manifest_bytes + b' '),
                    replace(req, closure_ref=replace(req.closure_ref, digest='a' * 64)),
                    replace(req, expected_revision=req.expected_revision + 1), replace(req, lineage_id='changed')):
        conflict('IdempotencyConflict', repo.finalize_pipeline, altered)
    conflict('TransitionConflict', repo.finalize_pipeline, replace(other, idempotency_key='competitor'))
    conflict('TransitionConflict', pipeline.run_stage5, repo, replace(stage5, idempotency_key='late-close'))
    assert pipeline.finalize_pipeline(repo, req) == repo.replay_terminal(req) == winner
    assert repo.snapshot() == after


def test_pipeline_recovers_its_own_lost_response(closed, monkeypatch):
    repo, req, _, _ = closed
    before = repo.snapshot()
    replies_lost = []

    def lose_response(point):
        if point == 'finalize_pipeline.after_switch':
            replies_lost.append(repo.load_attempt(req.run_id).terminal_ref)
            raise OSError('response lost after terminal publication')

    monkeypatch.setattr(repo, '_fault_injector', lose_response)
    result = pipeline.finalize_pipeline(repo, req)
    assert result == complete(repo, req, 'requires_review') == repo.replay_terminal(req)
    assert replies_lost == [result.ref]
    after = repo.snapshot()
    assert after.generation == before.generation + 1 and after.idempotency_count == before.idempotency_count + 1


def test_pipeline_storage_failure_reports_the_visible_competing_terminal(closed, monkeypatch):
    repo, req, other, _ = closed
    rival = replace(other, idempotency_key='competing-reject')
    before = repo.snapshot()
    entered = False

    def fail_during_switch(point):
        nonlocal entered
        if point == 'finalize_pipeline.before_switch' and not entered:
            entered = True
            repo.finalize_pipeline(rival)
            raise OSError('first publisher lost storage')

    monkeypatch.setattr(repo, '_fault_injector', fail_during_switch)
    outcome = pipeline.finalize_pipeline(repo, req)
    assert isinstance(outcome, PublicationUnavailable) and entered
    assert outcome.operation == 'finalize_pipeline' and outcome.causes[0].message == 'first publisher lost storage'
    winner = complete(repo, rival, 'reject')
    assert outcome.attempt == repo.load_attempt(req.run_id) and outcome.attempt.terminal_ref == winner.ref
    assert repo.replay_terminal(req) is None and repo.replay_terminal(rival) == winner
    after = repo.snapshot()
    assert after.generation == before.generation + 1 and after.idempotency_count == before.idempotency_count + 1


@pytest.mark.parametrize('race', ['same-request', 'same-key', 'other-key'])
def test_concurrent_valid_publishers_get_one_complete_terminal(closed, race):
    repo, earlier, later, _ = closed
    rival = earlier if race == 'same-request' else later
    if race == 'other-key':
        rival = replace(rival, idempotency_key='another-key')
    gate = Barrier(2)
    before = repo.snapshot()

    def publish(request):
        gate.wait(timeout=30)
        try:
            return repo.finalize_pipeline(request)
        except RepositoryConflict as exc:
            return exc.code

    with ThreadPoolExecutor(max_workers=2) as pool:
        answers = list(pool.map(publish, (earlier, rival)))
    if race == 'same-request':
        assert answers == [complete(repo, earlier, 'requires_review')] * 2
    else:
        code = 'IdempotencyConflict' if race == 'same-key' else 'TransitionConflict'
        loser, = (i for i, answer in enumerate(answers) if answer == code)
        winner = (earlier, rival)[1 - loser]
        disposition = ('requires_review', 'reject')[1 - loser]
        assert answers[1 - loser] == complete(repo, winner, disposition) == repo.replay_terminal(winner)
    after = repo.snapshot()
    assert (after.generation, after.idempotency_count, after.heads) == (
        before.generation + 1, before.idempotency_count + 1, before.heads)


def advance_lineage(repo, req):
    # W023 publishes only v0. Install another real v0 head of this lineage to model a future head switch.
    sample = Path(__file__).resolve().parents[2] / 'docs/tasks/W030/sample/records'
    head_raw = (sample / 'state_head.json').read_bytes()
    head = decode_record(head_raw)
    assert head.lineage_id == req.lineage_id
    head_ref = content_ref(head)
    assert head_ref != repo.load_head(req.lineage_id)
    contents = dict(repo._root.contents)
    for ref in (head_ref, head.snapshot_ref, head.event_ref, head.target_ref):
        raw = (sample / (ref.kind + '.json')).read_bytes()
        assert sha256(raw).hexdigest() == ref.digest
        contents[ref] = raw
    heads = dict(repo._root.heads)
    heads[req.lineage_id] = head_ref
    repo._root = replace(repo._root, contents=tuple(contents.items()), heads=tuple(heads.items()),
                         generation=repo._root.generation + 1)
    return head_ref


@pytest.mark.parametrize('advance_first', [True, False])
def test_latest_read_uses_live_head_while_replay_retains_original_snapshot(closed, advance_first):
    repo, req, _, _ = closed
    if advance_first:
        advanced = advance_lineage(repo, req)
    result = pipeline.finalize_pipeline(repo, req)
    assert result.head_status_at_finalization == ('superseded' if advance_first else 'current')
    if not advance_first:
        assert repo.read_terminal(req.run_id, require_current=True) == result
        advanced = advance_lineage(repo, req)
    before = repo.snapshot()
    assert repo.read(advanced).snapshot_ref != result.final_snapshot_ref
    conflict('HeadConflict', repo.read_terminal, req.run_id, require_current=True)
    assert repo.read_terminal(req.run_id) == result == pipeline.finalize_pipeline(repo, req)
    assert repo.load_head(req.lineage_id) == advanced and repo.snapshot() == before


def test_w006_terminal_attempt_content_address_and_old_reader(tmp_path):
    # The golden address was produced at f3aa67a, before introducing the Stage 6 terminal wire.
    run = 'legacy-031'
    req = RunRequest(run, 'legacy-lineage', 'create', '/fixture/site_config.yaml')
    old = PipelineResult(run, ContentRef('closure', run, 'a' * 64))
    attempt = RunAttempt(req, 2, 'terminal', ContentRef('checkpoint', run, 'b' * 64), old.ref)
    raw = encode_record(attempt)
    assert sha256(raw).hexdigest() == '6feae80d810cdb0a1db83e1721ee0c04dafbefd40a7924e96282b48ccd9b838e'
    assert decode_record(raw) == attempt

    repo = PublicationRepository()
    failed = pipeline.prepare_inputs(repo, replace(req, site_path=str(tmp_path / 'missing.yaml')))
    assert isinstance(failed, PipelineResult)
    assert failed == repo.read_terminal(run) and repo.load_attempt(run).terminal_ref == failed.ref
    assert repo.read(repo.read(failed.closure_ref).failure_ref).stage == 'stage1'
    conflict('HeadConflict', repo.read_terminal, run, require_current=True)
