"""Stage 5 must reconcile the declared spacing objects with every measured pair."""
from collections import Counter
from itertools import combinations

import pytest

from docs.tasks.W022.review_probe import read_rectangles
from docs.tasks.W027.example import publish_sample, stage_sample
from layauto_v2.constraints import rules
from layauto_v2.domain.publication import Stage5Request
from layauto_v2.pipeline import publish_stage2, run_stage5
from w005_cases import read_json, sha
from w023_cases import capture


T07 = 'T07.m1_spacing'
T09 = 'T09.lifecycle'
LINE_ENDS = (2480, 2544)
RAILS = (2352, 2416)


def read_closure(repo, request, closure):
    attempt = repo.load_attempt(request.run_id)
    record = repo.read(closure.run_record_ref)
    audit = repo.read(record.rule_ref)
    assert (attempt.phase, attempt.terminal_ref) == ('stage5_closed', None)
    assert repo.read(attempt.closure_ref) == repo.replay_stage5(request) == run_stage5(repo, request) == closure
    assert repo.load_attempt(request.run_id) == attempt
    assert audit.binding == record.binding and record.binding.context_ref == attempt.context_ref
    assert record.binding.head_ref == repo.load_head(request.lineage_id) == request.expected_head_ref
    head = repo.read(record.binding.head_ref)
    assert record.final_snapshot_ref == head.snapshot_ref and record.head_status_at_finalization == 'current'
    assert record.ordered_commit_ids == head.eco_commits == ()
    return record, audit


def check_metal_operands(root, repo, record, row, expected_gap):
    """Link the four published IDs and report operands back to original stream positions."""
    stream = read_rectangles(root / 'source.gds')
    records = repo.read(record.final_snapshot_ref).state['geometry']['records']
    ids = {r['source']['byte_offset']: key for key, r in records.items() if r['layer'] == 'M1'}
    assert set(ids) == set(LINE_ENDS + RAILS)
    assert len(row['operands']) == len(ids)
    assert {g[0]['record_id'] for g in row['operands']} == set(ids.values())
    for group in row['operands']:
        operand, = group
        source = operand['source']
        offset = source['byte_offset']
        assert operand['record_id'] == ids[offset] and source == records[ids[offset]]['source']
        assert source['uri'] == 'source.gds' and source['sha256'] == sha(root / 'source.gds')
        assert operand['rect'] == stream[offset][2]
    assert stream[LINE_ENDS[1]][2][0] - stream[LINE_ENDS[0]][2][2] == expected_gap
    return ids


def offsets(pair):
    return tuple(sorted((pair['first']['source']['byte_offset'], pair['second']['source']['byte_offset'])))


def complete_sample(root, case, gap):
    repo, request = publish_sample(root, case)
    record, audit = read_closure(repo, request, run_stage5(repo, request))
    rows = {r['id']: r for r in audit.checks}
    assert set(rows) == {r['id'] for r in read_json(root / 'tech/rules.json')['rules']}
    row = rows[T07]
    ids = check_metal_operands(root, repo, record, row, gap)
    assert Counter(offsets(p) for p in row['pairs']) == Counter(combinations(sorted(ids), 2))
    nearest, = [p for p in row['pairs'] if offsets(p) == LINE_ENDS]
    assert (nearest['distance_nm'], row['threshold_nm']) == (gap, 5)
    assert len(audit.checks) == 10 and all(r['status'] == 'pass' for r in audit.checks if r != row)
    return repo, request, record, rows, ids, audit.issues


def test_normal_complete_coverage_passes_at_the_threshold(tmp_path):
    root = stage_sample(tmp_path, 'normal')
    _, _, record, rows, _, issues = complete_sample(root, 'normal', 5)
    assert record.status == 'no_change' and rows[T07]['status'] == 'pass' and not issues


@pytest.fixture(scope='module')
def c14(tmp_path_factory):
    root = stage_sample(tmp_path_factory.mktemp('pm01-c14'), 'c14')
    repo, request, record, rows, ids, issues = complete_sample(root, 'control', 4)
    assert record.status == 'sealed_no_publication' and rows[T07]['status'] == 'violation'
    assert [i.code for i in issues] == ['RuleViolation']
    return root, repo, request, rows, ids


@pytest.mark.parametrize('mode', ['omit', 'duplicate'])
def test_incomplete_c14_measurements_remain_a_replayable_failure(c14, monkeypatch, mode):
    root, repo, original, control, ids = c14
    _, publication = capture(repo, root, mode, lineage=original.lineage_id, head=original.expected_head_ref.id)
    context = publish_stage2(repo, publication)
    request = Stage5Request.from_sealed(repo.load_attempt(mode), context, idempotency_key='close')
    measure = rules.measure_spacing

    def damaged(operands, nm_per_dbu, threshold):
        pairs = measure(operands, nm_per_dbu, threshold)
        if not operands or operands[0][0].region_id is not None:  # T06 has CUT-effective operands
            return pairs
        by_offsets = {tuple(sorted((p.first.source.byte_offset, p.second.source.byte_offset))): p for p in pairs}
        missing, substitute = by_offsets[LINE_ENDS], by_offsets[RAILS]
        assert (missing.status, missing.distance_nm, threshold, substitute.status) == ('violation', 4, 5, 'pass')
        retained = tuple(p for p in pairs if p != missing)
        return retained + (substitute,) if mode == 'duplicate' else retained

    with monkeypatch.context() as patch:
        patch.setattr(rules, 'measure_spacing', damaged)
        closure = run_stage5(repo, request)
    record, audit = read_closure(repo, request, closure)
    assert record.status == 'sealed_no_publication' and record.binding.head_ref == original.expected_head_ref
    assert context.head_ref == original.expected_head_ref
    failure = repo.read(record.failure_ref)
    assert failure.stage == 'stage5' and record.rule_ref in failure.completed
    rows = {r['id']: r for r in audit.checks}
    assert len(audit.checks) == 10 and rows.keys() == control.keys()
    for rule_id, row in control.items():
        if rule_id == T09:
            # T09 also names this checking run; its observations still evaluate the same facts.
            assert rows[rule_id]['status'] == row['status'] == 'pass'
            assert [o['facts'] for o in rows[rule_id]['observations']] == [o['facts'] for o in row['observations']]
        elif rule_id != T07:
            assert rows[rule_id] == row and row['status'] == 'pass'

    row = rows[T07]
    assert row['status'] == 'pass' and row['operands'] == control[T07]['operands']
    expected = [p for p in control[T07]['pairs'] if offsets(p) != LINE_ENDS]
    expected_issues = {'MissingSpacingPair': LINE_ENDS}
    if mode == 'duplicate':
        expected.extend(p for p in control[T07]['pairs'] if offsets(p) == RAILS)
        expected_issues['DuplicateSpacingPair'] = RAILS
    assert row['pairs'] == tuple(expected)
    assert {i.code for i in audit.issues} == expected_issues.keys()
    assert len(audit.issues) == len(expected_issues) and failure.code in expected_issues
    for issue in audit.issues:
        pair = expected_issues[issue.code]
        assert T07 in issue.message and all(ids[offset] in issue.message for offset in pair)
        gds = [s for s in issue.sources if s.uri == 'source.gds']
        assert {s.byte_offset for s in gds} == set(pair) and all(s.sha256 == sha(root / s.uri) for s in gds)
        assert any(s.uri == row['source']['uri'] and s.sha256 == sha(root / s.uri)
                   and (s.field == row['source']['field'] or s.field.startswith(row['source']['field'] + '/'))
                   for s in issue.sources)
