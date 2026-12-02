"""Exercise W030 public entries from the installed wheel in an isolated interpreter.

    /path/to/wheel-venv/bin/python -IB docs/tasks/W030/installed_smoke.py /path/to/checkout
"""
import argparse
from importlib.metadata import distribution
import inspect
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

from layauto_v2.pipeline import report_failure, report_success
from layauto_v2.reporting import ReportingResult

package_root = Path(distribution('layauto').locate_file('layauto_v2')).resolve()
assert package_root.is_relative_to(Path(sys.prefix).resolve())
entries = {obj.__name__: str(Path(inspect.getfile(obj)).resolve())
           for obj in (report_success, report_failure, ReportingResult)}
assert all(Path(source).is_relative_to(package_root) for source in entries.values())

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('checkout', type=Path)
parser.add_argument('--bundle', type=Path, help='preserve all four demo cases under this new directory')
args = parser.parse_args()
checkout = args.checkout.resolve()
# The checkout supplies the fixture and demonstration only. The public API is already loaded.
sys.path.extend((str(checkout), str(checkout / 'tests/contracts')))
from docs.tasks.W030.example import generate

with TemporaryDirectory() as tmp:
    summary = generate(Path(tmp), args.bundle)
print(json.dumps({'python': sys.version.split()[0], 'version': distribution('layauto').version,
                  'installed_entries': entries, 'cases': summary['cases']}, indent=2, ensure_ascii=False))
