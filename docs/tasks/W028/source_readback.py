"""Inspect the frozen export sources before generating any Stage 6 artifact.

    PYTHONPATH=.:tests/contracts python -B docs/tasks/W028/source_readback.py
"""
import json
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory

from docs.tasks.W026.example import json_value
from docs.tasks.W027.example import publish_sample, stage_sample
from layauto_v2.pipeline import run_stage5


def inspect(repository, run_id):
    attempt = repository.load_attempt(run_id)
    closure = repository.read(attempt.closure_ref)
    record = repository.read(closure.run_record_ref)
    context = repository.read(record.binding.context_ref)
    checkpoint = repository.read(context.checkpoint_ref)
    head = repository.read(record.binding.head_ref)
    snapshot = repository.read(record.final_snapshot_ref)
    result = {
        'checking_run': run_id,
        'phase': attempt.phase,
        'closure': attempt.closure_ref.id,
        'run_record': closure.run_record_ref.id,
        'status': record.status,
        'checked_head': record.binding.head_ref.id,
        'final_snapshot': record.final_snapshot_ref.id,
        'snapshot_created_by': snapshot.run_id,
        'version': snapshot.version,
        'ordered_commit_ids': record.ordered_commit_ids,
        'head_eco_commits': head.eco_commits,
        'bound_checkpoint': context.checkpoint_ref.id,
    }
    if record.failure_ref:
        failure = repository.read(record.failure_ref)
        result['failure'] = {'ref': record.failure_ref.id, 'code': failure.code}
        return result
    state = snapshot.state
    geometry, current = state['geometry'], state['current']
    cell, = current['cells']
    policy = checkpoint.ready_value['policies']['export_policy']
    result.update({
        'checkpoint.ready_value.policies.export_policy': {
            key: policy[key] for key in ('schema_version', 'profile_id', 'required_artifacts',
                                         'object_path_template', 'manifest_path_template',
                                         'relative_path_base', 'overwrite', 'publish', 'hash')
        },
        'snapshot.state.geometry': {
            'top': geometry['top'],
            'layer_record_counts': Counter(r['layer'] for r in geometry['records'].values()),
            'record_fields': sorted(next(iter(geometry['records'].values()))),
            'unit_contract': geometry['units']['contract']['id'],
            'source_tick_metres': geometry['units']['contract']['nominal_tick_m'],
        },
        'snapshot.state.current': {
            'dialect': current['dialect'], 'preservation_kind': current['preservation']['kind'],
            'cell': cell['id']['name'], 'ports': [p['name'] for p in cell['ports']],
            'devices': [{
                'name': d['id']['name'], 'model': d['model'],
                'terminals': [[t['role'], t['net_id']['name']] for t in d['terminals']],
                'parameter_tokens': [p['token'] + '=' + p['lexeme'] for p in d['parameters']],
            } for d in cell['devices']],
        },
        'snapshot.state': {
            'fields': sorted(state),
            'occupancy_by_view': Counter(f['view'] for f in state['occupancy']),
            'annotation_validity': state['annotation']['validity'],
            'physical_nodes': len(state['connectivity']['nodes']),
            'layer_lifecycle': {name: row['policy']['declaration']['lifecycle']
                                for name, row in state['layers'].items()},
            'body_sources': [s['uri'] for s in state['body_sources']],
        },
    })
    return result


if __name__ == '__main__':
    for case in ('normal', 'c14'):
        with TemporaryDirectory() as directory:
            run = 'w028-' + case
            repo, request = publish_sample(stage_sample(Path(directory), case), run)
            run_stage5(repo, request)
            print(json.dumps(inspect(repo, run), default=json_value, sort_keys=True), flush=True)
