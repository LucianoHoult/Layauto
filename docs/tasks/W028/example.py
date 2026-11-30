"""Generate a verifiable core artifact set under a new sample input directory.

    PYTHONPATH=.:tests/contracts python -B docs/tasks/W028/example.py /tmp/w028-example
    PYTHONPATH=.:tests/contracts python -B docs/tasks/W028/example.py /tmp/w028-cut --split-li

The parent may already exist. Its 'input' child must be new.
"""
import argparse
from pathlib import Path

import yaml

from docs.tasks.W027.example import publish_sample, stage_sample
from layauto_v2.pipeline import run_stage5
from w005_cases import rebind
from w018_cases import COORDINATE_URI
from w025_cases import stage_spacing


def stage_normal(parent: Path) -> Path:
    """Bind the 40-record normal GDS with a single wide LI column."""
    root = stage_sample(parent, 'normal')
    path = root / COORDINATE_URI
    grid = yaml.safe_load(path.read_bytes())
    grid['coordinate_projection']['layers']['LI']['x_edges'].update(pitch_dbu=160, cells=1)
    path.write_text(yaml.safe_dump(grid), encoding='utf-8')
    rebind(root)
    return root


def generate(parent: Path, split_li: bool):
    from layauto_v2.pipeline import export_core_artifacts

    parent.mkdir(parents=True, exist_ok=True)
    root = stage_spacing(parent, 2) if split_li else stage_normal(parent)
    repo, request = publish_sample(root, 'w028-cut' if split_li else 'w028-demo')
    run_stage5(repo, request)
    manifest = export_core_artifacts(repo, request.run_id, 'first')
    print(root / manifest.uri)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('parent', type=Path)
    parser.add_argument('--split-li', action='store_true', help='use the W025 two-nanometre CUT example')
    args = parser.parse_args()
    generate(args.parent.resolve(), args.split_li)
