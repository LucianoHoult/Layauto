"""Read the normal terminal bundle using an isolated wheel installation."""
from importlib.metadata import distribution
import inspect
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

from layauto_v2.domain.publication import FinalizePipelineRequest
from layauto_v2.pipeline import finalize_pipeline
from layauto_v2.repository import PublicationRepository


def main(checkout):
    package = Path(distribution('layauto').locate_file('layauto_v2')).resolve()
    assert sys.flags.isolated and package.is_relative_to(Path(sys.prefix).resolve())
    entries = [FinalizePipelineRequest, finalize_pipeline, PublicationRepository.read_terminal]
    assert all(Path(inspect.getfile(entry)).resolve().is_relative_to(package) for entry in entries)
    # Only the demo and its W003/W004 fixtures come from the archived checkout.
    sys.path.extend((str(checkout), str(checkout / 'tests/contracts')))
    from docs.tasks.W031.example import generate

    with TemporaryDirectory() as parent:
        normal = generate(Path(parent), ('normal',))['normal']
    assert (normal['lifecycle_status'], normal['deployment_disposition']) == ('terminal', 'requires_review')
    assert normal['snapshot']['version'] == 0 and normal['eco_commits'] == []
    assert normal['validation']['counts'] == {'pass': 6, 'deferred': 5}
    assert [row['status'] for row in normal['reporting']['files']] == ['written', 'written']
    for name, module in sys.modules.items():
        if name.startswith('layauto_v2.') and module.__file__:
            assert Path(module.__file__).resolve().is_relative_to(package), name
    print(json.dumps({'python': sys.version.split()[0], 'package': str(package),
                      'version': distribution('layauto').version, 'terminal': normal['terminal'],
                      'disposition': normal['deployment_disposition'], 'checks': normal['validation']['counts'],
                      'report_status': normal['reporting']['execution_status']}, indent=2))


if __name__ == '__main__':
    main(Path(sys.argv[1]).resolve())
