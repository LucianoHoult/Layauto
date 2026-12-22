"""Run a real W003 control. Mutate only detached copies of the audit rows."""
from pathlib import Path
from tempfile import TemporaryDirectory

from check_body import BODY, TERMINAL_GRAPH, rule_evidence
from docs.tasks.W027.example import publish_sample, stage_sample
from layauto_v2.pipeline import run_stage5


def check(site):
    repo, request = publish_sample(site, 'object-control')
    record = repo.read(run_stage5(repo, request).run_record_ref)
    assert record.status == 'no_change'
    checks = repo.read(record.rule_ref).checks
    state = repo.read(record.final_snapshot_ref).state
    assert rule_evidence(checks, None, site, state)
    print('normal: full MN0 body path and B node/component verified')
    for rule, kind, wrong in (
        (BODY, 'body_to_rail', ('MN0', 'BN', 'BP.ext', 'TP.ext', 'MP.ext', 'MP')),
        (TERMINAL_GRAPH, 'terminal_relation', ('MN0', 'B', 'other_node', 'other_component')),
    ):
        changed = [dict(row) for row in checks]
        row, = (r for r in changed if r['id'] == rule)
        row['observations'] = [dict(o) for o in row['observations']]
        target, = (o for o in row['observations'] if o['kind'] == kind
                   and o['object_ids'][0] == 'MN0' and (rule == BODY or o['object_ids'][1] == 'B'))
        expected = target['object_ids']
        target['object_ids'] = wrong
        assert not rule_evidence(changed, None, site, state)
        # Preserve the two local record IDs for T04, or the valid body node for T08.
        target['object_ids'] = ((*expected[:2], *wrong[2:-1], expected[-1]) if rule == BODY
                                else (*expected[:3], wrong[-1]))
        assert not rule_evidence(changed, None, site, state)
        print(rule, 'rejected both wrong-object variants')
    assert repo.read(record.rule_ref).checks == checks


if __name__ == '__main__':
    with TemporaryDirectory() as parent:
        check(stage_sample(Path(parent), 'normal'))
