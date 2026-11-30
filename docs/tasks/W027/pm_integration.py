"""Resolve the successful and rejected Stage 5 closures using frozen repository objects."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from docs.tasks.W022.review_probe import read_rectangles
from docs.tasks.W027.example import publish_sample, stage_sample
from layauto_v2.domain.publication import Stage5Request
from layauto_v2.pipeline import publish_stage2, run_stage5
from w023_cases import capture


def inspect(parent, case):
    root = stage_sample(parent, case)
    shapes = read_rectangles(root / 'source.gds')
    gap = shapes[2544][2][0] - shapes[2480][2][2]
    assert gap == (5 if case == 'normal' else 4)
    repo, request = publish_sample(root, 'creator-' + case)
    original = request
    if case == 'normal':
        ready, publication = capture(repo, root, 'reader', lineage=original.lineage_id,
                                     head=original.expected_head_ref.id)
        context = publish_stage2(repo, publication)
        request = Stage5Request.from_sealed(repo.load_attempt(ready.run_id), context, idempotency_key='read-close')

    # Move only the disposable fixture. No recorded site path is available for reopening.
    root.rename(parent / 'archived-input')
    closure = run_stage5(repo, request)
    closed = repo.load_attempt(request.run_id)
    record = repo.read(closure.run_record_ref)
    snapshot = repo.read(record.final_snapshot_ref)
    head = repo.read(record.binding.head_ref)
    planning = repo.read(record.planning_ref)
    rules = repo.read(record.rule_ref)
    assert closed.phase == 'stage5_closed' and closed.terminal_ref is None
    assert repo.read(closed.closure_ref) == closure == run_stage5(repo, request)
    assert record.binding.context_ref == closed.context_ref
    assert planning.binding == rules.binding == record.binding and not planning.issues
    assert repo.load_head(original.lineage_id) == original.expected_head_ref == record.binding.head_ref
    assert record.final_snapshot_ref == head.snapshot_ref and snapshot.version == 0
    assert record.ordered_commit_ids == head.eco_commits == ()
    raw = snapshot.state['geometry']['records']
    assert len(raw) == len(shapes) == 40
    line, = [key for key, row in raw.items() if row['source']['byte_offset'] == 2352]
    piece, = [f for f in snapshot.state['occupancy'] if f['record_id'] == line
              and f['view'] == 'drawn' and f['indices'] == (2, 2)]
    x0, y0, x1, y1 = piece['rect']
    area = (x1 - x0) * (y1 - y0)
    assert area == 130
    spacing, = [r for r in rules.checks if r['id'] == 'T07.m1_spacing']
    ends, = [p for p in spacing['pairs'] if
             {p['first']['source']['byte_offset'], p['second']['source']['byte_offset']} == {2480, 2544}]
    assert ends['distance_nm'] == gap and spacing['threshold_nm'] == 5
    assert len(rules.checks) == 10 and len(spacing['pairs']) == 6
    violations = [row['id'] for row in rules.checks if row['status'] != 'pass']
    if case == 'normal':
        assert request.run_id != head.run_id and record.status == 'no_change'
        assert not violations and record.failure_ref is None
        assert repo.load_attempt(original.run_id).phase == 'sealed_open'
    else:
        assert record.status == 'sealed_no_publication' and sorted(violations) == ['T05.contact_enclosure', 'T07.m1_spacing']
        assert repo.read(record.failure_ref).stage == 'stage5'
    return {'case': case, 'status': record.status, 'phase': closed.phase,
            'run': request.run_id, 'created_by': head.run_id, 'snapshot': record.final_snapshot_ref.id,
            'rules_checked': len(rules.checks), 'non_pass': violations,
            'm1_pairs': len(spacing['pairs']), 'line_end_gap_nm': gap, 'm1_cell_area_dbu2': area,
            'eco_count': len(head.eco_commits), 'replay_equal': True, 'recorded_site_path_present': root.exists()}


if __name__ == '__main__':
    for case in ('normal', 'combined'):
        with TemporaryDirectory() as directory:
            print(json.dumps(inspect(Path(directory), case)), flush=True)
