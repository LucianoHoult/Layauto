"""W037 Python 3.13 compatibility regressions (kept compatible with Python 3.10+)."""
from __future__ import annotations

import errno
import os
from pathlib import Path
import sys

import pytest

from layauto_v2.analysis import AnalysisRequest, analyze_cell
from layauto_v2.domain.publication import PipelineResult, RunRequest
from layauto_v2.importers import read_inputs
from layauto_v2.importers.reader import _resolve
from layauto_v2.pipeline import prepare_inputs
from layauto_v2.repository import PublicationRepository

CONTRACTS = Path(__file__).resolve().parents[1] / 'contracts'
SUPPORT = Path(__file__).resolve().parents[1] / 'support'
for extra in (CONTRACTS, SUPPORT):
    if str(extra) not in sys.path:
        sys.path.insert(0, str(extra))

from analysis_inputs import materialize
from w005_cases import copy_input, read_json, write_json


def _make_loops(root: Path) -> None:
    (root / 'loop').symlink_to('loop')
    (root / 'loop_a').symlink_to('loop_b')
    (root / 'loop_b').symlink_to('loop_a')
    (root / 'alias').symlink_to('loop')
    (root / 'self_up').symlink_to('self_up/..')
    (root / 'chain_b').symlink_to('loop/..')


@pytest.mark.parametrize(
    'variant',
    [
        'self',
        'nested',
        'mutual',
        'alias_to_loop',
        'parent_hop',
        'dotdot_after_loop',
        'self_dotdot_target',
        'chained_dotdot_loop',
        'missing_then_chained_loop',
    ],
)
def test_symlink_loop_variants_fail_as_invalid_input_path(tmp_path: Path, variant: str) -> None:
    root = copy_input(tmp_path)
    _make_loops(root)

    targets = {
        'self': 'loop',
        'nested': 'loop/tech.json',
        'mutual': 'loop_a',
        'alias_to_loop': 'alias',
        'parent_hop': 'missing/../loop',
        'dotdot_after_loop': 'loop/../tech.json',
        'self_dotdot_target': 'self_up/tech.json',
        'chained_dotdot_loop': 'loop/../chain_b/tech.json',
        'missing_then_chained_loop': 'missing/../loop/../chain_b/tech.json',
    }
    site = read_json(root / 'site_config.yaml')
    site['tech_ref'] = targets[variant]
    write_json(root / 'site_config.yaml', site)

    result = read_inputs(root / 'site_config.yaml')
    assert result.status == 'error'
    assert result.issues[0].code == 'InvalidInputPath'
    assert result.issues[0].source.sha256 is None


@pytest.mark.parametrize(
    ('label', 'rel_prefix'),
    [
        ('chained_dotdot_loop', 'loop/../chain_b'),
        ('dotdot_after_loop', 'loop/..'),
        ('self_dotdot_target', 'self_up'),
        ('missing_then_chained_loop', 'missing/../loop/../chain_b'),
    ],
)
def test_three_entries_reject_symlink_loop_escape_paths(
    tmp_path: Path, label: str, rel_prefix: str
) -> None:
    root = copy_input(tmp_path)
    materialize(root, body=False)
    _make_loops(root)

    site_path = root / rel_prefix / 'site_config.yaml'
    analysis_path = root / rel_prefix / 'analysis.json'

    parsed = read_inputs(site_path)
    assert parsed.status == 'error'
    assert parsed.sources == ()
    assert parsed.issues[0].code == 'InvalidInputPath'
    assert parsed.issues[0].source.sha256 is None

    repo = PublicationRepository()
    prepared = prepare_inputs(
        repo,
        RunRequest(
            proposed_run_id=f'w037-loop-{label}',
            lineage_id=f'w037-lin-{label}',
            idempotency_key=f'w037-key-{label}',
            site_path=str(site_path),
        ),
    )
    assert isinstance(prepared, PipelineResult)
    assert prepared.deployment_disposition == 'reject'
    closure = repo.read(prepared.closure_ref)
    failure = repo.read(closure.failure_ref)
    assert failure.code == 'InvalidInputPath'
    assert repo.load_head(f'w037-lin-{label}') is None

    analyzed = analyze_cell(AnalysisRequest(analysis_path))
    assert analyzed.request_status == 'rejected'
    assert analyzed.local is None
    assert analyzed.findings[0].code == 'InvalidInputPath'


def test_analyze_cell_rejects_internal_symlink_loop_escape_in_tech_ref(tmp_path: Path) -> None:
    root = copy_input(tmp_path)
    materialize(root, body=False)
    _make_loops(root)

    manifest = read_json(root / 'analysis.json')
    manifest['tech_ref'] = 'loop/../chain_b/tech.json'
    write_json(root / 'analysis.json', manifest)

    analyzed = analyze_cell(AnalysisRequest(root / 'analysis.json'))
    assert analyzed.request_status == 'rejected'
    assert analyzed.local is None
    assert analyzed.findings[0].code == 'InvalidInputPath'


def test_valid_symlink_chain_and_dotdot_traversal_still_succeed(tmp_path: Path) -> None:
    root = copy_input(tmp_path)
    sub = root / 'nested_dir'
    sub.mkdir()
    (root / 'hop1').symlink_to('hop2')
    (root / 'hop2').symlink_to('nested_dir')
    (sub / 'up').symlink_to('..')

    site_via_links = root / 'hop1' / 'up' / 'hop1' / '..' / 'site_config.yaml'
    assert _resolve(site_via_links) == (root / 'site_config.yaml').resolve(strict=True)
    result = read_inputs(site_via_links)
    assert result.status == 'success', result.issues


@pytest.mark.parametrize('variant', ['dangling', 'missing_parent', 'file_as_dir'])
def test_non_loop_missing_paths_remain_missing_input(tmp_path: Path, variant: str) -> None:
    root = copy_input(tmp_path)
    (root / 'dangling').symlink_to('does_not_exist.json')
    (root / 'plain_file').write_text('not a directory\n', encoding='utf-8')

    targets = {
        'dangling': 'dangling',
        'missing_parent': 'no_such_dir/tech.json',
        'file_as_dir': 'plain_file/tech.json',
    }
    site = read_json(root / 'site_config.yaml')
    site['tech_ref'] = targets[variant]
    write_json(root / 'site_config.yaml', site)

    result = read_inputs(root / 'site_config.yaml')
    assert result.status == 'error'
    assert result.issues[0].code == 'MissingInput'
    assert result.issues[0].source.sha256 is None


def test_resolve_raises_eloop_and_preserves_unrelated_runtime_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    loop = tmp_path / 'loop'
    loop.symlink_to('loop')
    with pytest.raises(OSError) as caught:
        _resolve(loop)
    assert caught.value.errno == errno.ELOOP

    def boom(*args: object, **kwargs: object) -> object:
        raise RuntimeError('unrelated-resolve-bug')

    if os.name == 'posix':
        monkeypatch.setattr(os, 'lstat', boom)
    else:
        monkeypatch.setattr(Path, 'resolve', boom)
    with pytest.raises(RuntimeError, match='unrelated-resolve-bug'):
        _resolve(tmp_path / 'site_config.yaml')
