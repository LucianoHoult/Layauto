"""Compare W014 component evidence on local and external domains, without publication."""
from pathlib import Path
from tempfile import TemporaryDirectory
from subprocess import check_output
import json

from layauto_v2 import pipeline
from w005_cases import FIXTURE
from w007_cases import ready_copy
from w014_cases import build, failure_copy, relation_map


def inspect(name):
    with TemporaryDirectory() as tmp:
        site = ready_copy(Path(tmp)) if name == 'normal' else failure_copy(Path(tmp), name)
        result = build(site)
        draft = result.value
        local = result.input.value
        assert draft is not None and draft.local is local
        terminals = relation_map(draft)
        body = {}
        for (device, role), terminal in terminals.items():
            if role != 'B':
                continue
            path = terminal.context_path
            body[device] = dict(expected=terminal.expected.net_id.name,
                                observed=[net.name for net in terminal.observed_net_ids],
                                claim=path['context_claim'], claim_status=path['claim_status'],
                                chain=path['chain_status'], rule=path['rule_status'])
        return dict(case=name, status=result.status, nodes=len(local.nodes), edges=len(local.edges),
                    components=len(local.components), terminals=len(terminals), body=body,
                    issues=[dict(code=i.code, uri=i.source.uri, field=i.source.field) for i in result.issues])


if __name__ == '__main__':
    cases = json.loads((FIXTURE / 'failures/cases.json').read_text())['cases']
    names = ['normal'] + [c['id'] for c in cases if 'body' in c['id'] and c['phase']=='sealed_no_publication']
    product = Path(pipeline.__file__).resolve().parents[1]
    revision = check_output(['git', '-C', str(product), 'rev-parse', 'HEAD'], text=True).strip()
    print(json.dumps(dict(commit=revision, cases=[inspect(name) for name in names]), indent=2))
