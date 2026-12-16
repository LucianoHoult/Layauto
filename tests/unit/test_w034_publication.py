"""Small repository probes for the Stage 2 pre-context transition."""
from dataclasses import replace

import pytest

from layauto_v2.domain.codec import FrozenMap
from layauto_v2.domain.evidence import SourceFile, SourceRef
from layauto_v2.domain.publication import (
    AcquisitionEvent, ContentRef, FinalizeFailureRequest, RunRequest, Stage2Request, StageFailure, ToolRunResult,
)
from layauto_v2.domain.publication_codec import content_ref, decode_record, encode_record
from layauto_v2.domain.results import ParseResult
from layauto_v2.repository import PublicationRepository, RepositoryConflict


@pytest.fixture
def refusal():
    repo = PublicationRepository()
    repo.create_attempt(RunRequest('run', 'L', 'create', '/site'))
    source = SourceFile('source.cdl', b'captured')
    event = AcquisitionEvent(source.uri, '/source.cdl', 'read', 'success', source.sha256)
    tool = ToolRunResult('run', 'tool', (source,), (event,))
    parsed = ParseResult('success', FrozenMap({}), (), (), tool.sources, 'tool')
    checkpoint = repo.record_audits('run', expected_revision=0, idempotency_key='capture',
                                    tool=tool, parse=parsed, evidence=(), ready=True)
    req = Stage2Request.from_ready(repo.read_ready('run'), idempotency_key='publish', fragment_budget=1)
    failure = StageFailure('run', 'unsupported', 'Unsupported', 'diagnostic', source.ref(line=1),
                           checkpoint.completed, stage='stage2')
    return repo, req, failure


def test_request_and_source_guards_precede_any_write(refusal):
    repo, req, failure = refusal
    before = repo.snapshot()
    assert decode_record(encode_record(failure)) == failure
    with pytest.raises(ValueError):
        replace(failure, completed=(ContentRef('planning_audit', 'run', '0' * 64),))
    for changed, problem, code in [
            (replace(req, expected_revision=0), failure, 'RevisionConflict'),
            (replace(req, lineage_id='other'), failure, 'HeadConflict'),
            (replace(req, checkpoint_ref=replace(req.checkpoint_ref, digest='0' * 64)), failure, 'RefConflict'),
            (req, replace(failure, stage='stage1'), 'BindingConflict'),
            (req, replace(failure, completed=()), 'BindingConflict'),
            (req, replace(failure, source=None), 'SourceConflict'),
            (req, replace(failure, source=SourceRef('source.cdl')), 'SourceConflict'),
            (req, replace(failure, source=replace(failure.source, sha256='0' * 64)), 'SourceConflict')]:
        with pytest.raises(RepositoryConflict) as conflict:
            repo._reject_stage2(changed, problem)
        assert conflict.value.code == code
    assert repo.snapshot() == before
    terminal = repo._reject_stage2(req, failure)
    after = repo.snapshot()
    assert repo._reject_stage2(req, failure) == repo.replay_stage2(req) == terminal
    with pytest.raises(RepositoryConflict) as conflict:
        repo._reject_stage2(req, replace(failure, message='different'))
    assert conflict.value.code == 'IdempotencyConflict'
    forged = FinalizeFailureRequest('run', 1, 'publish', content_ref(failure), failure.completed)
    with pytest.raises(RepositoryConflict) as conflict:
        repo.finalize_precontext_failure(forged)
    assert conflict.value.code == 'TransitionConflict'
    assert repo.snapshot() == after


@pytest.mark.parametrize('error', [RepositoryConflict('RootConflict', 'changed'), KeyboardInterrupt(), SystemExit()])
def test_freeze_does_not_convert_conflicts_or_interrupts(refusal, monkeypatch, error):
    repo, req, failure = refusal
    before = repo.snapshot()

    def inject(point):
        if point == 'finalize.freeze':
            raise error

    monkeypatch.setattr(repo, '_fault_injector', inject)
    with pytest.raises(type(error)) as caught:
        repo._reject_stage2(req, failure)
    assert caught.value is error and repo.snapshot() == before


def test_root_changed_during_close_keeps_other_writer_only(refusal, monkeypatch):
    repo, req, failure = refusal
    before = repo.snapshot()

    def inject(point):
        if point == 'finalize.before_switch':
            assert repo.snapshot() == before
            repo.create_attempt(RunRequest('other', 'L', 'create', '/other'))

    monkeypatch.setattr(repo, '_fault_injector', inject)
    with pytest.raises(RepositoryConflict) as conflict:
        repo._reject_stage2(req, failure)
    assert conflict.value.code == 'RootConflict'
    assert repo.load_attempt('other').revision == 0
    assert repo.read_ready('run') and repo.read_terminal('run') is None
    assert repo.replay_stage2(req) is None
    assert {r for r in repo.snapshot().content_refs if r.run_id == 'run'} == set(before.content_refs)


@pytest.mark.parametrize('point', ['finalize.before_switch', 'finalize.after_switch'])
def test_unconfirmed_write_retains_audits_even_without_diagnostic_reads(refusal, monkeypatch, point):
    from layauto_v2.pipeline import _publish_stage2_failure, publish_stage2
    from layauto_v2.domain.publication import PublicationUnavailable

    repo, req, failure = refusal

    def offline(*args):
        raise OSError('offline')

    def inject(actual):
        if point == actual:
            offline()

    with monkeypatch.context() as patch:
        patch.setattr(repo, '_fault_injector', inject)
        patch.setattr(repo, 'replay_stage2', offline)
        patch.setattr(repo, 'load_attempt', offline)
        response = _publish_stage2_failure(repo, req, failure)
    assert isinstance(response, PublicationUnavailable)
    assert response.pending_failure == failure and response.completed == failure.completed
    assert response.attempt is None and response.message == 'offline'
    if point == 'finalize.before_switch':
        assert repo.read_terminal('run') is None and repo.read_ready('run')
    else:
        assert publish_stage2(repo, req) == repo.read_terminal('run') is not None


@pytest.mark.parametrize('error', [TypeError('programming error'), RepositoryConflict('RefConflict', 'bad receipt')])
def test_failure_publication_never_masks_unexpected_errors_or_conflicts(refusal, monkeypatch, error):
    from layauto_v2.pipeline import _publish_stage2_failure

    repo, req, failure = refusal

    def inject(point):
        if point == 'finalize.before_switch':
            raise error

    monkeypatch.setattr(repo, '_fault_injector', inject)
    with pytest.raises(type(error)) as caught:
        _publish_stage2_failure(repo, req, failure)
    assert caught.value is error and repo.read_terminal('run') is None
