"""W035 R2/R3 contract tests: C13 and C16 independent planning failures remain primary when combined with external body issues."""
from __future__ import annotations

from shutil import copyfile
from unittest.mock import patch

from docs.tasks.W027.example import stage_sample
from layauto_v2 import constraints, pipeline
from layauto_v2.domain.publication import SealedContext, Stage5Request
from layauto_v2.repository import PublicationRepository
from w005_cases import FIXTURE, rebind
from w023_cases import capture


def test_c13_and_c16_combined_with_external_body_error_keep_independent_planning_primary(tmp_path):
    for label, sample_name, expected_code in (
        ('c13-wt', 'c13', 'UnsupportedTargetAxis'),
        ('c16-wt', 'c16', 'ExtractionCountMismatch'),
    ):
        site = stage_sample(tmp_path / label, sample_name)
        copyfile(FIXTURE / 'failures/body_wrong_type/body/context.json', site / 'body/context.json')
        rebind(site)
        repo = PublicationRepository()
        _, s2 = capture(repo, site, label, lineage=label, budget=400)
        sealed = pipeline.publish_stage2(repo, s2)
        assert isinstance(sealed, SealedContext)
        snap = repo.read(repo.read(sealed.head_ref).snapshot_ref)
        assert len(snap.state['checks']['external_body_issues']['items']) == 2

        s5 = Stage5Request.from_sealed(repo.load_attempt(label), sealed, idempotency_key='close')
        with patch.object(constraints, 'check_rules', wraps=constraints.check_rules) as checker:
            closure = pipeline.run_stage5(repo, s5)
        assert checker.call_count == 0
        rec = repo.read(closure.run_record_ref)
        fail = repo.read(rec.failure_ref)
        assert rec.status == 'sealed_no_publication' and rec.rule_ref is None
        assert fail.stage == 'stage4' and fail.code == expected_code
