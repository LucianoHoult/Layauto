"""Input refusals must remain addressable after the component has unwound."""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from shutil import copyfile

import pytest

from layauto_v2 import pipeline
from layauto_v2.domain.publication import PipelineResult, PublicationUnavailable
from layauto_v2.repository import PublicationRepository, RepositoryConflict
from w005_cases import apply_case, copy_input, inventory, rebind, sha
from w009_cases import change_owner
from w018_cases import COORDINATE_URI, select_projection
from w022_cases import COMPLETE
from w023_cases import capture, sample
from w034_cases import rejected


@pytest.mark.parametrize('case,code,uri,line,column', [
    ('mapping_many_to_one', 'UnsupportedDeviceCardinality', 'query/raw/iXref.temp', 10, None),
    ('multifinger', 'UnsupportedFingerCount', 'source.cdl', 3, 30),
    ('device_reduction', 'UnsupportedDeviceReduction', 'query/raw/iXref.temp', 11, None),
])
def test_source_admission_from_captured_files(tmp_path, case, code, uri, line, column):
    site = copy_input(tmp_path)
    contract = apply_case(site, case)
    assert contract['expected_issue'] == code and contract['phase'] == 'pre_context'
    select_projection(site)
    copyfile(COMPLETE, site / COORDINATE_URI)
    rebind(site)
    original = inventory(site)
    repo = PublicationRepository()
    _, req = capture(repo, site, case, budget=400)
    hidden = site.rename(tmp_path / 'captured')
    failure = rejected(repo, req)
    assert failure.code == code and failure.category == 'unsupported'
    assert failure.message.startswith('terminal_relations:')
    assert (failure.source.uri, failure.source.line, failure.source.column) == (uri, line, column)
    assert failure.source.sha256 == original[uri]
    assert not site.exists() and inventory(hidden) == original
    after = repo.snapshot()
    for changed, expected in [(replace(req, fragment_budget=399), 'IdempotencyConflict'),
                              (replace(req, idempotency_key='other'), 'TransitionConflict')]:
        with pytest.raises(RepositoryConflict) as conflict:
            pipeline.publish_stage2(repo, changed)
        assert conflict.value.code == expected
    assert repo.snapshot() == after


def test_fragment_limit_retains_first_excess_record(tmp_path):
    repo = PublicationRepository()
    site = sample(tmp_path)
    _, req = capture(repo, site, 'limit', budget=0)
    failure = rejected(repo, req)
    assert failure.code == 'FragmentBudgetExceeded'
    assert failure.message == 'occupancy: 312 fragments required, budget 0'
    assert failure.source.uri == 'source.gds' and failure.source.byte_offset
    assert failure.source.sha256 == sha(site / 'source.gds')


def invalid_geometry(tmp_path, repo):
    site = copy_input(tmp_path)
    change_owner(site, 'formats', lambda doc: doc['geometry_capability'].update(comparator='other/1'))
    return capture(repo, site, 'bad-comparator')


def test_competing_calls_and_lost_response_use_one_receipt(tmp_path):
    switches = []

    def inject(point):
        if point == 'finalize.after_switch':
            switches.append(point)
            raise OSError('reply lost')

    repo = PublicationRepository(fault_injector=inject)
    _, req = invalid_geometry(tmp_path, repo)
    before = repo.snapshot()
    with ThreadPoolExecutor(3) as pool:
        replies = list(pool.map(lambda _: pipeline.publish_stage2(repo, req), range(3)))
    assert replies == [repo.read_terminal(req.run_id)] * 3
    assert type(replies[0]) is PipelineResult and len(switches) == 1
    assert repo.snapshot().generation == before.generation + 1
    failure = repo.read(repo.read(replies[0].closure_ref).failure_ref)
    assert failure.code == 'UnsupportedGeometryComparator'
    assert failure.message.startswith('geometry:')
    assert failure.source.field == '/geometry_capability/comparator'


def test_freeze_retains_both_causes(tmp_path):
    def inject(point):
        if point == 'finalize.freeze':
            raise RuntimeError('cannot construct')

    repo = PublicationRepository(fault_injector=inject)
    _, req = invalid_geometry(tmp_path, repo)
    terminal = pipeline.publish_stage2(repo, req)
    assert terminal == repo.read_terminal(req.run_id) == pipeline.publish_stage2(repo, req)
    assert terminal.deployment_disposition == 'reject'
    closure = repo.read(terminal.closure_ref)
    assert closure.closure_kind == 'run_record_freeze_failure'
    original = repo.read(closure.failure_ref)
    secondary = repo.read(closure.freeze_failure_ref)
    assert original.stage == 'stage2' and original.code == 'UnsupportedGeometryComparator'
    assert secondary.stage == 'run_record_freeze' and secondary.causes[0].message == 'cannot construct'
    assert secondary.completed == original.completed == repo.load_checkpoint(req.run_id).completed
    assert not any(ref.kind == 'run_record' for ref in repo.snapshot().content_refs)
    assert repo.load_head(req.lineage_id) is None


@pytest.mark.parametrize('point', ['stage_failure', 'run_record', 'pipeline_result', 'finalize.before_switch'])
def test_write_fault_is_not_a_freeze_or_success(tmp_path, monkeypatch, point):
    def inject(actual):
        if point == actual:
            raise OSError(actual)

    repo = PublicationRepository()
    ready, req = invalid_geometry(tmp_path, repo)
    before = repo.snapshot()
    put = repo._put

    def write(contents, record):
        inject(record.kind)
        return put(contents, record)

    with monkeypatch.context() as patch:
        patch.setattr(repo, '_put', write)
        patch.setattr(repo, '_fault_injector', inject)
        response = pipeline.publish_stage2(repo, req)
    assert isinstance(response, PublicationUnavailable)
    assert response.message == point and response.attempt == ready.attempt
    assert response.pending_failure.code == 'UnsupportedGeometryComparator'
    assert response.completed == response.pending_failure.completed
    assert repo.snapshot() == before and repo.read_terminal(req.run_id) is None
    (tmp_path / 'input').rename(tmp_path / 'gone')
    assert rejected(repo, req) == response.pending_failure


@pytest.mark.parametrize('error', [RuntimeError('unexpected'), ValueError('bug'), KeyboardInterrupt(), SystemExit(),
                                   RepositoryConflict('RootConflict', 'competing writer')])
def test_internal_faults_and_interrupts_are_not_input_errors(tmp_path, monkeypatch, error):
    repo = PublicationRepository()
    _, req = invalid_geometry(tmp_path, repo)
    before = repo.snapshot()

    def broken(*args, **kwargs):
        raise error

    monkeypatch.setattr(pipeline, 'assemble_stage2', broken)
    with pytest.raises(type(error)) as exc:
        pipeline.publish_stage2(repo, req)
    assert exc.value is error and repo.snapshot() == before


def test_projection_declaration_preserves_pointer(tmp_path):
    repo = PublicationRepository()
    site = copy_input(tmp_path)
    select_projection(site, mutate=lambda model: model['layers']['LI'].update({'a/b': 987}))
    _, req = capture(repo, site, 'projection')
    failure = rejected(repo, req)
    assert failure.code == 'InvalidProjectionDeclaration' and failure.message == 'projection: unknown field'
    assert failure.source.uri == COORDINATE_URI and failure.source.sha256 == sha(site / COORDINATE_URI)
    assert failure.source.field == '/coordinate_projection/layers/LI/a~1b'
