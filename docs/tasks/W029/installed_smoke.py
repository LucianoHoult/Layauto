"""Run with the isolated wheel interpreter and pass a checkout containing the fixture."""
import argparse
from importlib.metadata import distribution
import inspect
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

from layauto_v2.pipeline import validate_core_artifacts

# Resolve the public entry before exposing any source checkout to the interpreter.
installed = distribution('layauto')
module = Path(inspect.getfile(validate_core_artifacts)).resolve()
assert module.is_relative_to(Path(sys.prefix).resolve())
assert module.is_relative_to(Path(installed.locate_file('layauto_v2')).resolve())
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('checkout', type=Path)
parser.add_argument('--parent', type=Path, help='retain both published sets and their validation records here')
args = parser.parse_args()
root = args.checkout.resolve()
sys.path.extend((str(root), str(root / 'tests/contracts')))
from docs.tasks.W029.example import generate

if args.parent is None:
    with TemporaryDirectory() as tmp:
        result = generate(Path(tmp))
else:
    result = generate(args.parent.resolve())
print(json.dumps({'python': sys.version.split()[0], 'distribution': installed.version,
                  'public_entry_module': str(module), **result}, indent=2))
