"""The public validation boundary accepts only the selected closed run's complete disk marker."""
from dataclasses import replace
from pathlib import Path
import json

import pytest

from docs.tasks.W027.example import publish_sample, stage_sample
from docs.tasks.W028.example import stage_normal
from layauto_v2.domain.publication import RunRequest, Stage5Request
from layauto_v2.pipeline import export_core_artifacts, publish_stage2, run_stage5, validate_core_artifacts
from layauto_v2.repository import PublicationRepository
from layauto_v2.validation.binding import ValidationPrerequisiteError
from w023_cases import capture


@pytest.fixture(scope='module')
def published(tmp_path_factory):
    parent = stage_normal(tmp_path_factory.mktemp('w029-markers'))
    repository, request = publish_sample(parent, 'creator')
    closure = run_stage5(repository, request)
    manifest = export_core_artifacts(repository, request.run_id, 'original')
    return parent, repository, closure, manifest


def validate(repository, run_id, uri):
    before = repository.snapshot()
    try:
        return validate_core_artifacts(repository, run_id, uri)
    finally:
        assert repository.snapshot() == before


def test_reused_snapshot_keeps_its_own_checking_run_and_record(published):
    site, repo, original_closure, original = published
    original_record = repo.read(original_closure.run_record_ref)
    _, publication = capture(repo, site, 'checker', lineage='creator',
                             head=original_record.binding.head_ref.id, budget=400)
    context = publish_stage2(repo, publication)
    request = Stage5Request.from_sealed(repo.load_attempt('checker'), context, idempotency_key='close')
    closure = run_stage5(repo, request)
    new = export_core_artifacts(repo, 'checker', 'reused')
    result = validate(repo, 'checker', new.uri)
    assert result.run_record_ref == closure.run_record_ref != original_closure.run_record_ref
    assert result.final_snapshot_ref == original.final_snapshot_ref
    assert result.aggregate_disposition == 'requires_review'
    with pytest.raises(ValidationPrerequisiteError) as wrong:
        validate(repo, 'checker', original.uri)
    assert wrong.value.code == 'ManifestBindingMismatch'
    assert wrong.value.run_record_ref == closure.run_record_ref


@pytest.mark.parametrize(('fault', 'code'), [
    ('missing', 'ManifestUnavailable'), ('malformed', 'InvalidManifest'), ('incomplete', 'InvalidManifest'),
    ('other-record', 'ManifestBindingMismatch'), ('other-owner', 'ManifestBindingMismatch'),
    ('other-attempt', 'ManifestBindingMismatch'), ('renamed', 'ManifestPolicyMismatch'),
    ('symlink', 'ManifestUnavailable'),
])
def test_disk_marker_preconditions(published, fault, code):
    site, repo, closure, original = published
    manifest = export_core_artifacts(repo, original.run_id, fault)
    marker = site / manifest.uri
    marker.unlink()
    if fault == 'malformed':
        marker.write_bytes(b'not JSON')
    elif fault == 'incomplete':
        wire = json.loads(manifest.to_bytes())
        wire['objects'].pop()
        marker.write_bytes(json.dumps(wire, sort_keys=True, separators=(',', ':')).encode())
    elif fault == 'other-record':
        marker.write_bytes(replace(manifest, run_record_ref=replace(closure.run_record_ref, digest='0' * 64)).to_bytes())
    elif fault == 'other-owner':
        marker.write_bytes(replace(manifest, final_snapshot_ref=replace(manifest.final_snapshot_ref,
                                                                        run_id='different-owner')).to_bytes())
    elif fault == 'other-attempt':
        marker.write_bytes(original.to_bytes())
    elif fault == 'renamed':
        gds, *others = manifest.objects
        wrong_name = str(Path(gds.uri).with_name('decoy.gds'))
        marker.write_bytes(replace(manifest, objects=(replace(gds, uri=wrong_name), *others)).to_bytes())
    elif fault == 'symlink':
        marker.symlink_to(site / original.uri)

    with pytest.raises(ValidationPrerequisiteError) as error:
        validate(repo, manifest.run_id, manifest.uri)
    assert (error.value.code, error.value.run_record_ref, error.value.final_snapshot_ref) == (
        code, closure.run_record_ref, original.final_snapshot_ref)
    assert manifest.uri in error.value.location


@pytest.mark.parametrize('kind', ['open', 'freeze', 'c14'])
def test_ineligible_closures_preserve_origin_of_failure(tmp_path, monkeypatch, kind):
    if kind == 'open':
        repo = PublicationRepository()
        repo.create_attempt(RunRequest(kind, kind, 'create', str(tmp_path / 'absent')))
        with pytest.raises(ValidationPrerequisiteError, match='RunNotClosed'):
            validate(repo, kind, 'absent')
        return

    site = stage_sample(tmp_path, 'c14' if kind == 'c14' else 'normal')
    repo, request = publish_sample(site, kind)
    if kind == 'freeze':
        def interrupt(point):
            if point == 'close_stage5.freeze':
                raise ValueError('failed to freeze')
        monkeypatch.setattr(repo, '_fault_injector', interrupt)
    closure = run_stage5(repo, request)
    with pytest.raises(ValidationPrerequisiteError) as error:
        validate(repo, kind, 'absent')
    assert error.value.closure_ref == repo.load_attempt(kind).closure_ref
    if kind == 'freeze':
        assert error.value.code == 'MissingRunRecord' and error.value.run_record_ref is None
        assert error.value.stage_failure_ref == closure.freeze_failure_ref
    else:
        assert error.value.code == 'RunNotValidatable' and error.value.run_record_ref == closure.run_record_ref
        assert error.value.stage_failure_ref == repo.read(closure.run_record_ref).failure_ref
