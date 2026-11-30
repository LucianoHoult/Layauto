"""Read a real C14 closure, with an optional fault at the spacing measurement boundary."""
import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from docs.tasks.W022.review_probe import read_rectangles
from docs.tasks.W027.example import publish_sample, stage_sample
from layauto_v2.constraints import rules
from layauto_v2.pipeline import run_stage5


def inspect(root, mode):
    shapes = read_rectangles(root / 'source.gds')
    left, right = 2480, 2544
    assert shapes[right][2][0] - shapes[left][2][2] == 4
    repo, request = publish_sample(root, 'pm-c14-' + mode)
    original = rules.measure_spacing
    witnessed = []

    def measure(operands, nm_per_dbu, threshold):
        pairs = original(operands, nm_per_dbu, threshold)
        for index, pair in enumerate(pairs):
            if {pair.first.source.byte_offset, pair.second.source.byte_offset} == {left, right}:
                assert (len(operands), len(pairs), pair.status, pair.distance_nm, threshold) == (4, 6, 'violation', 4, 5)
                witnessed.append((pair.first.source.record_index, pair.second.source.record_index))
                if mode == 'omit':
                    return pairs[:index] + pairs[index + 1:]
                if mode == 'duplicate':
                    replacement = next(item for item in pairs if item.status == 'pass')
                    return pairs[:index] + (replacement,) + pairs[index + 1:]
        return pairs

    with patch.object(rules, 'measure_spacing', measure):
        closure = run_stage5(repo, request)
    assert len(witnessed) == 1
    attempt = repo.load_attempt(request.run_id)
    assert repo.read(attempt.closure_ref) == repo.replay_stage5(request) == closure
    record = repo.read(closure.run_record_ref)
    assert repo.load_head(request.lineage_id) == record.binding.head_ref == request.expected_head_ref
    audit = repo.read(record.rule_ref)
    check = next(row for row in audit.checks if row['id'] == 'T07.m1_spacing')
    ids = [tuple(sorted(p[side]['source']['byte_offset'] for side in ('first', 'second'))) for p in check['pairs']]
    return dict(mode=mode, inputs=len(check['operands']), pair_count=len(ids), distinct_pairs=len(set(ids)),
                nearest_witness_present=(left, right) in ids, rule_status=check['status'],
                other_passed=sum(r['status'] == 'pass' for r in audit.checks if r['id'] != check['id']),
                audit_issues=[i.code for i in audit.issues], stage5=record.status, phase=attempt.phase,
                same_head=True, same_replay=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode', choices=('control', 'omit', 'duplicate'))
    args = parser.parse_args()
    with TemporaryDirectory() as directory:
        print(json.dumps(inspect(stage_sample(Path(directory), 'c14'), args.mode)), flush=True)


if __name__ == '__main__':
    main()
