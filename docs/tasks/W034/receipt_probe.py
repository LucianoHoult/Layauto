"""Check recovery when a different Stage 2 request wins before a lost response."""
from dataclasses import replace
from layauto_v2.domain.codec import FrozenMap
from layauto_v2.domain.evidence import SourceFile
from layauto_v2.domain.publication import (
    AcquisitionEvent, PublicationUnavailable, RunRequest, Stage2Request, StageFailure, ToolRunResult,
)
from layauto_v2.domain.results import ParseResult
from layauto_v2.pipeline import _publish_stage2_failure, publish_stage2
from layauto_v2.repository import PublicationRepository, RepositoryConflict


def probe():
    repo = PublicationRepository()
    repo.create_attempt(RunRequest('r', 'cell', 'create', '/site'))
    source = SourceFile('source.cdl', b'captured')
    event = AcquisitionEvent(source.uri, '/source.cdl', 'read', 'success', source.sha256)
    tool = ToolRunResult('r', 't', (source,), (event,))
    parsed = ParseResult('success', FrozenMap({}), (), (), tool.sources, 't')
    capture = repo.record_audits('r', expected_revision=0, idempotency_key='read',
                                  tool=tool, parse=parsed, evidence=(), ready=True)
    req = Stage2Request.from_ready(repo.read_ready('r'), idempotency_key='a', fragment_budget=2)
    other = replace(req, idempotency_key='b', fragment_budget=1)
    failure = StageFailure('r', 'unsupported', 'A', 'first', source.ref(line=1),
                           capture.completed, stage='stage2')
    winner = replace(failure, code='B', message='second')
    before = repo.snapshot()

    def inject(point):
        if point == 'finalize.before_switch':
            repo._fault_injector = None
            repo._reject_stage2(other, winner)
            raise OSError('first write not confirmed')

    repo._fault_injector = inject
    result = _publish_stage2_failure(repo, req, failure)
    assert isinstance(result, PublicationUnavailable) and result.pending_failure == failure
    assert repo.replay_stage2(req) is None
    terminal = repo.read_terminal('r')
    assert terminal == publish_stage2(repo, other)
    closure = repo.read(terminal.closure_ref)
    assert repo.read(closure.failure_ref) == winner
    after = repo.snapshot()
    assert after.generation == before.generation + 1
    assert after.idempotency_count == before.idempotency_count + 1
    for request, expected in [(req, 'TransitionConflict'),
                              (replace(other, fragment_budget=3), 'IdempotencyConflict')]:
        try:
            publish_stage2(repo, request)
        except RepositoryConflict as exc:
            assert exc.code == expected
        else:
            raise AssertionError(expected)
    assert repo.snapshot() == after
    print('A unconfirmed, only B terminal, replay and both conflicts verified')


if __name__ == '__main__':
    probe()
