"""Independent PM-01 probe using three effective regions from one drawn LI."""
import argparse
import json
from collections import Counter
from dataclasses import replace
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from docs.tasks.W022.review_probe import read_rectangles
from docs.tasks.W027.example import publish_sample
from layauto_v2.constraints import rules
from layauto_v2.pipeline import run_stage5
from w010_cases import append_records
from w025_cases import stage_spacing


def inspect(root, mode, expect_old):
    gds = root / 'source.gds'
    sha = sha256(gds.read_bytes()).hexdigest()
    source = read_rectangles(gds)
    wire, cut1, cut2 = (source[i][2] for i in (2672, 2736, 2800))
    assert wire == (130, 20, 150, 24)
    assert (cut1, cut2) == ((139, 18, 141, 26), (146, 18, 147, 26))
    # These hand-computed cut differences distinguish the three independent operands.
    boxes = ((130, 20, 139, 24), (141, 20, 146, 24), (147, 20, 150, 24))
    assert boxes[2][0] - boxes[1][2] == 1 and boxes[1][0] - boxes[0][2] == 2
    repo, req = publish_sample(root, 'review-li-' + mode)
    original = rules.measure_spacing
    selected = {}

    def measure(operands, scale, threshold):
        pairs = original(operands, scale, threshold)
        by_box = {shape.rect.bounds: shape for operand in operands for shape in operand
                  if shape.source.byte_offset == 2672}
        if not by_box:
            return pairs
        assert len(operands) == 6 and len(pairs) == 15 and threshold == 2
        a, b, c = (by_box[box] for box in boxes)
        assert a.record_id == b.record_id == c.record_id and len({a.region_id, b.region_id, c.region_id}) == 3
        for shape in (a, b, c):
            assert shape.source.sha256 == sha and {s.source.byte_offset for s in shape.cuts} == {2736, 2800}
            assert all(s.source.sha256 == sha for s in shape.cuts)
        missing, = (p for p in pairs if {p.first, p.second} == {b, c})
        duplicate, = (p for p in pairs if {p.first, p.second} == {a, b})
        assert (missing.distance_nm, missing.status, duplicate.distance_nm, duplicate.status) == (1, 'violation', 2, 'pass')
        selected.update(left=a.region_id, middle=b.region_id, right=c.region_id, record=a.record_id)
        if mode == 'omit':
            return tuple(p for p in pairs if p != missing)
        if mode == 'replace':
            reversed_pair = replace(duplicate, first=duplicate.second, second=duplicate.first)
            return tuple(reversed_pair if p == missing else p for p in pairs)
        return pairs

    with patch.object(rules, 'measure_spacing', measure):
        closure = run_stage5(repo, req)
    attempt = repo.load_attempt(req.run_id)
    assert attempt.phase == 'stage5_closed' and repo.read(attempt.closure_ref) == run_stage5(repo, req) == closure
    record = repo.read(closure.run_record_ref)
    assert repo.load_head(req.lineage_id) == req.expected_head_ref == record.binding.head_ref
    head = repo.read(record.binding.head_ref)
    assert head.snapshot_ref == record.final_snapshot_ref and repo.read(head.snapshot_ref).version == 0
    assert head.eco_commits == record.ordered_commit_ids == ()
    audit = repo.read(record.rule_ref)
    assert audit.binding == record.binding == repo.read(record.planning_ref).binding
    statuses = {r['id']: r['status'] for r in audit.checks}
    assert len(statuses) == 10 and all(v == 'pass' for k, v in statuses.items() if k != 'T06.li_spacing')
    row, = (r for r in audit.checks if r['id'] == 'T06.li_spacing')
    key = lambda x, y: tuple(sorted((x, y)))
    counts = Counter(key(p['first']['region_id'], p['second']['region_id']) for p in row['pairs'])
    assert counts[key(selected['middle'], selected['right'])] == (1 if mode == 'control' else 0)
    assert counts[key(selected['left'], selected['middle'])] == (2 if mode == 'replace' else 1)
    outcome = 'no_change' if expect_old and mode != 'control' else 'sealed_no_publication'
    assert record.status == outcome and bool(audit.issues) == (outcome != 'no_change')
    if not expect_old and mode != 'control':
        expected = {'MissingSpacingPair': (selected['middle'], selected['right'])}
        if mode == 'replace':
            expected['DuplicateSpacingPair'] = (selected['left'], selected['middle'])
        assert sorted(i.code for i in audit.issues) == sorted(expected)
        for issue in audit.issues:
            assert all(region_id in issue.message for region_id in expected[issue.code])
            assert 'T06.li_spacing' in issue.message
            assert any(s.uri == 'tech/rules.json' and s.field == '/rules/5' for s in issue.sources)
            assert {s.byte_offset for s in issue.sources if s.uri == 'source.gds' and s.sha256 == sha} == {2672, 2736, 2800}
    if record.failure_ref:
        assert repo.read(record.failure_ref).stage == 'stage5'
    return dict(mode=mode, gds_sha256=sha, operands=selected, measured=len(row['pairs']), distinct=len(counts),
                statuses=statuses, issues=[{'code': i.code, 'message': i.message,
                'sources': [(s.uri, s.field, s.byte_offset) for s in i.sources]} for i in audit.issues],
                status=record.status, head=record.binding.head_ref.id, snapshot=record.final_snapshot_ref.id,
                closure=attempt.closure_ref.id, replay=True, eco_count=0)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode', choices=('control', 'omit', 'replace'))
    parser.add_argument('--expect-old', action='store_true', help='assert the original false closure on injected inputs')
    args = parser.parse_args()
    with TemporaryDirectory() as directory:
        root = stage_spacing(Path(directory), 2)
        append_records(root, [('CUT', (146, 18, 147, 26))])
        print(json.dumps(inspect(root, args.mode, args.expect_old), ensure_ascii=False))
