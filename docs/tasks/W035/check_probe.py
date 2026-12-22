"""Exercise the PM verifier, never the product, with deliberately incomplete rule rows."""
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace as Record

from check_body import (BODY, CONTACT_ENCLOSURE, PRIMARY_FIELDS, REQUIRED_M1_RULES,
                        TERMINAL_GRAPH, rule_evidence, sealed_evidence)
from w005_cases import apply_case, copy_input


def control_graph(site):
    # Minimal W003 control with arbitrary IDs, linked by the real source offsets.
    digest = sha256((site / 'source.gds').read_bytes()).hexdigest()

    def record(layer, rect, offset):
        return dict(layer=layer, rect=rect, source=dict(uri='source.gds', sha256=digest, byte_offset=offset))

    return dict(geometry=dict(records={'bn-id': record('BODY_N', (0, 0, 120, 90), 176),
                                       'mn-id': record('M1', (0, 48, 45, 58), 2352)},
                              regions={'bn-region': dict(owner_id='bn-id')}),
                connectivity=dict(nodes={'bn-node': dict(layer='BODY_N', region_id='bn-region')},
                                  components={'bn-component': ('bn-node',)}))


def check_calls(site, name, code, rules):
    # Stub only verifier inputs. No product call or repository write.
    empty = rules is None
    source = Record(uri='body/context.json', field=PRIMARY_FIELDS[name],
                    sha256=sha256((site / 'body/context.json').read_bytes()).hexdigest())
    binding = Record(context_ref='ctx', head_ref='head')
    failure = Record(source=source, code=code, stage='stage4' if empty else 'stage5')
    issue = Record(code=code, sources=(source,))
    audits = {'snapshot': Record(state=control_graph(site)),
              'p': Record(binding=binding, issues=(issue,) if empty else ()),
              'r': Record(binding=binding, checks=rules, issues=(issue,))}
    attempt = Record(context_ref='ctx', checkpoint_ref='checkpoint')
    terminal = Record(failure_refs=('error',), final_snapshot_ref='snapshot')
    record = Record(binding=binding, final_snapshot_ref='snapshot', failure_ref='error',
                    planning_ref='p', rule_ref=None if empty else 'r')
    version = Record(version=0, checkpoint_ref='checkpoint', context_ref='ctx',
                     head_ref='head', snapshot_ref='snapshot')
    args = (Record(read=audits.__getitem__), attempt, 'head', terminal, record, failure, name)
    assert sealed_evidence(*args, [] if empty else [version], site)
    assert not sealed_evidence(*args, [version] if empty else [], site)
    if not empty:
        assert not sealed_evidence(*args, [version, version], site)
        version.snapshot_ref = 'other'
        assert not sealed_evidence(*args, [version], site)


def exercise(name, required, root):
    site = copy_input(root)
    spec = apply_case(site, name)
    if required is None:
        check_calls(site, name, spec['expected_issue'], None)
        print(name, 'verifier required zero rule calls')
        return
    digest = sha256((site / 'body/context.json').read_bytes()).hexdigest()
    state = control_graph(site)
    rows = {key: dict(id=key, status='violation' if key == required else 'pass', observations=[])
            for key in REQUIRED_M1_RULES}

    def add(key, kind, ids, fields, **facts):
        sources = [dict(uri='body/context.json', field=field, sha256=digest) for field in fields]
        rows[key]['observations'].append(dict(kind=kind, object_ids=ids, sources=sources,
                                             facts=facts, status=rows[key]['status']))

    add(BODY, 'body_to_rail', ('MN0', 'bn-id', 'BN.ext', 'TN.ext', 'MN.ext', 'mn-id'), ['/associations/0'], observed_nets=('VSS',),
        claim='VDD' if required == BODY else 'VSS')
    add(TERMINAL_GRAPH, 'terminal_relation', ('MN0', 'B', 'bn-node', 'bn-component'), ['/associations/0'],
        declared_net='VSS', domain='external_body_path', observed_nets=('VSS',))
    add(CONTACT_ENCLOSURE, 'external_enclosure', ('TN.ext', 'MN.ext'), ['/shapes/4', '/shapes/2'],
        side='rail', threshold_nm=1, margins_nm=(8, 2, 8, 4) if required == BODY else (8, 0, 8, 6))
    check_calls(site, name, spec['expected_issue'], list(rows.values()))
    for status in ('pending', 'indeterminate', 'error', 'violation'):
        bad = [dict(row, status=status) if key != required else row for key, row in rows.items()]
        assert not rule_evidence(bad, required, site, state)
    assert not rule_evidence([dict(r, observations=[]) for r in rows.values()], required, site, state)
    for key in (BODY, CONTACT_ENCLOSURE, TERMINAL_GRAPH):
        bad = deepcopy(rows)
        bad[key]['observations'][0]['sources'][0]['sha256'] = '0'*64
        assert not rule_evidence(list(bad.values()), required, site, state)
    for key, wrong in (
        (BODY, ('MN0', 'BN', 'BP.ext', 'TP.ext', 'MP.ext', 'MP')),
        (TERMINAL_GRAPH, ('MN0', 'B', 'other_node', 'other_component')),
    ):
        bad = deepcopy(rows)
        bad[key]['observations'][0]['object_ids'] = wrong
        assert not rule_evidence(list(bad.values()), required, site, state)
    rows[CONTACT_ENCLOSURE]['observations'][0]['facts']['margins_nm'] = (8, 0, 8, 4)
    assert not rule_evidence(list(rows.values()), required, site, state)
    print(name, 'verifier accepted control and refused 11 altered audit sets')


if __name__ == '__main__':
    for case, rule in (('body_wrong_rail', BODY), ('body_enclosure', CONTACT_ENCLOSURE),
                       ('body_wrong_type', None), ('body_disconnected', None), ('body_ambiguous', None)):
        with TemporaryDirectory() as parent:
            exercise(case, rule, Path(parent))
