"""W037 Python 3.13 compatibility regressions (kept compatible with Python 3.10+)."""
from __future__ import annotations

import errno
from pathlib import Path
import sys

import pytest

from layauto_v2.importers import read_inputs
from layauto_v2.importers.reader import _resolve

CONTRACTS = Path(__file__).resolve().parents[1] / 'contracts'
if str(CONTRACTS) not in sys.path:
    sys.path.insert(0, str(CONTRACTS))

from w005_cases import copy_input, read_json, write_json


@pytest.mark.parametrize('variant', ['self', 'nested', 'mutual', 'alias_to_loop', 'parent_hop'])
def test_symlink_loop_variants_fail_as_invalid_input_path(tmp_path: Path, variant: str) -> None:
    root = copy_input(tmp_path)
    loop = root / 'loop'
    loop.symlink_to('loop')
    a = root / 'loop_a'
    b = root / 'loop_b'
    a.symlink_to('loop_b')
    b.symlink_to('loop_a')
    alias = root / 'alias'
    alias.symlink_to('loop')

    targets = {
        'self': 'loop',
        'nested': 'loop/tech.json',
        'mutual': 'loop_a',
        'alias_to_loop': 'alias',
        'parent_hop': 'missing/../loop',
    }
    site = read_json(root / 'site_config.yaml')
    site['tech_ref'] = targets[variant]
    write_json(root / 'site_config.yaml', site)

    result = read_inputs(root / 'site_config.yaml')
    assert result.status == 'error'
    assert result.issues[0].code == 'InvalidInputPath'
    assert result.issues[0].source.sha256 is None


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

    def boom(self: Path, strict: bool = False) -> Path:
        raise RuntimeError('unrelated-resolve-bug')

    monkeypatch.setattr(Path, 'resolve', boom)
    with pytest.raises(RuntimeError, match='unrelated-resolve-bug'):
        _resolve(tmp_path / 'site_config.yaml')
