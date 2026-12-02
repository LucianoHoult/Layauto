"""Generate W006 records with the old package, then check them with the new package."""
import argparse
import json
from pathlib import Path

from layauto_v2.domain.publication import PipelineResult, RunRequest
from layauto_v2.domain.publication_codec import content_ref, decode_record, encode_record
from layauto_v2.pipeline import prepare_inputs
from layauto_v2.repository import PublicationRepository


def check(directory, write):
    directory.mkdir(exist_ok=True)
    request = RunRequest('w031-history', 'fixture', 'input', str(directory / 'never-existed.yaml'))
    repo = PublicationRepository()
    returned = prepare_inputs(repo, request)
    original = repo.read_terminal(request.run_id)
    assert type(original) is PipelineResult and returned == original
    closure = repo.read(original.closure_ref)
    failure = repo.read(closure.failure_ref)
    assert failure.code == 'MissingInput'
    records = {'terminal': original, 'attempt': repo.load_attempt(request.run_id), 'closure': closure,
               'run_record': repo.read(closure.run_record_ref), 'failure': failure}
    for name, record in records.items():
        raw = encode_record(record)
        path = directory / (name + '.json')
        if write:
            path.write_bytes(raw)
        else:
            saved = path.read_bytes()
            assert saved == raw and decode_record(saved) == record
            assert encode_record(decode_record(saved)) == saved
    return {name: content_ref(record).id for name, record in records.items()}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory', type=Path)
    parser.add_argument('--write', action='store_true')
    args = parser.parse_args()
    print(json.dumps(check(args.directory.resolve(), args.write), indent=2))
