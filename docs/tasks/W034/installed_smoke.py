"""Run from outside the checkout with an isolated installation and real fixture files."""
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

from layauto_v2.domain.publication import PipelineResult
from layauto_v2.pipeline import publish_stage2
from layauto_v2.repository import PublicationRepository


def main():
    assert sys.flags.isolated
    sys.path.append(str(Path(__file__).resolve().parents[3] / 'tests/contracts'))
    from w005_cases import copy_input, sha
    from w009_cases import change_owner
    from w023_cases import capture

    with TemporaryDirectory() as parent:
        site = copy_input(Path(parent))
        change_owner(site, 'formats', lambda doc: doc['geometry_capability'].update(comparator='other/1'))
        repo = PublicationRepository()
        _, req = capture(repo, site, 'installed')
        result = publish_stage2(repo, req)
        assert type(result) is PipelineResult and result.deployment_disposition == 'reject'
        assert repo.read_terminal('installed') == publish_stage2(repo, req) == result
        record = repo.read(repo.read(result.closure_ref).run_record_ref)
        failure = repo.read(record.failure_ref)
        assert failure.source.sha256 == sha(site / 'tech/formats.json')
        assert (failure.stage, failure.code) == ('stage2', 'UnsupportedGeometryComparator')
        assert repo.load_head('L') is None
        for name, module in sys.modules.items():
            if name.startswith('layauto_v2.') and module.__file__:
                assert Path(module.__file__).resolve().is_relative_to(Path(sys.prefix).resolve())
        print(record.status, failure.stage, failure.code, result.deployment_disposition)


if __name__ == '__main__':
    main()
