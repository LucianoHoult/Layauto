"""Run with the clean wheel interpreter in isolated mode and pass the checkout path."""
from hashlib import sha256
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

import layauto_v2
from layauto_v2.pipeline import export_core_artifacts, run_stage5
package = Path(layauto_v2.__file__).resolve()
assert package.is_relative_to(Path(sys.prefix) / 'lib')
root = Path(sys.argv[1])
sys.path.extend((str(root), str(root / 'tests/contracts')))
from docs.tasks.W027.example import publish_sample
from docs.tasks.W028.example import stage_normal

with TemporaryDirectory() as tmp:
    site = stage_normal(Path(tmp))
    repo, req = publish_sample(site, 'wheel')
    record = repo.read(run_stage5(repo, req).run_record_ref)
    before = repo.snapshot()
    manifest = export_core_artifacts(repo, req.run_id, 'installed')
    assert manifest.final_snapshot_ref == record.final_snapshot_ref and repo.snapshot() == before
    data = json.loads((site / manifest.uri).read_bytes())
    assert len(manifest.objects) == len(data['objects']) == 3
    for row in data['objects']:
        actual = (site / row['uri']).read_bytes()
        assert (len(actual), sha256(actual).hexdigest()) == (row['size_bytes'], row['actual_byte_sha256'])
    print(json.dumps({'python': sys.version.split()[0], 'package': str(package), 'run': data['run_id'],
                      'manifest': manifest.uri, 'objects': data['objects']}, sort_keys=True))
