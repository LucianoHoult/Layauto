"""Reproduce R1/R3 on temporary real captures. Only the W010 geometry is shared."""
from fractions import Fraction
import json
from pathlib import Path
import platform
from subprocess import check_output
from tempfile import TemporaryDirectory

import yaml
from docs.tasks.W027.example import stage_sample
from w005_cases import without_cache
from w010_cases import build_local
from w013_cases import rewrite_net_response
from w014_cases import change_body, neutral, relation_map


def observe(root, local, case):
    def edit(doc):
        if 'type' in case:
            tap, = (s for s in doc['shapes'] if s['id'] == 'TN.ext')
            tap['layer'] = 'BTAP_P'
        if 'claim' in case:
            doc['associations'][0]['expected_semantic_rail'] = 'VDD'
        if 'li' in case:
            doc['local_bindings'].append(dict(id='LN', layer='LI', bbox=[28, 30, 34, 55]))
            doc['associations'][1]['local_rail'] = 'LN'
        if 'orphan' in case:
            doc['shapes'].append(dict(id='orphan', layer='BTAP_N', bbox=[-18, 92, -16, 94]))

    change_body(root, edit)
    if 'partial' in case or 'absent' in case:
        rows = [('toy_li', (28, 30, 34, 55))]
        if 'partial' in case:
            rows.append(('toy_m1', (0, 48, Fraction(901, 20), 58)))
        rewrite_net_response(root, 'n_lo', rows)
    draft = neutral(root, local)
    terminals = relation_map(draft)
    return dict(case='+'.join(case), issues=[(i.code, i.source.field) for i in draft.issues],
                body={device: terminals[device, 'B'].status for device in ('MN0', 'MP0')})


def run():
    with TemporaryDirectory() as tmp:
        root = stage_sample(Path(tmp), 'normal')
        without_cache(root)
        local = build_local(root).value
        before = {p: p.read_bytes() for p in root.rglob('*') if p.is_file()}
        results = []
        for case in ('partial', 'type', 'partial+type', 'claim+li', 'absent', 'orphan'):
            for path, data in before.items():
                if path.read_bytes() != data:
                    path.write_bytes(data)
            results.append(observe(root, local, case.split('+')))
        return results


if __name__ == '__main__':
    print(json.dumps(dict(commit=check_output(['git', 'rev-parse', 'HEAD'], text=True).strip(),
                          python=platform.python_version(), yaml=yaml.__version__, cases=run()), indent=2))
