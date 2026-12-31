"""Read the checking run's input provenance and formal whole-cell rule audit."""
from __future__ import annotations

from collections import Counter
from typing import TypeVar

from layauto_v2.domain.geometry import mapping, sequence, text
from layauto_v2.domain.publication import (
    BaselineTarget, ContentRef, InitializationEvent, PlanningAudit, RuleAudit, StateHead,
)
from layauto_v2.repository import PublicationRepository, RepositoryConflict

from .binding import ValidationInputs
from .result import CheckProblem


T = TypeVar('T')


def _read(repository: PublicationRepository, ref: ContentRef, kind: type[T]) -> T:
    try:
        value = repository.read(ref)
    except RepositoryConflict as exc:
        raise CheckProblem('error', ref.id, str(exc)) from exc
    if not isinstance(value, kind):
        raise CheckProblem('fail', ref.id, f'expected {kind.__name__}, found {value.kind}')
    return value


def audit_readiness(ctx: ValidationInputs, repository: PublicationRepository) -> dict[str, object]:
    record = ctx.record
    head = _read(repository, record.binding.head_ref, StateHead)
    event = _read(repository, head.event_ref, InitializationEvent)
    target = _read(repository, record.binding.target_ref, BaselineTarget)
    planning = _read(repository, record.planning_ref, PlanningAudit)
    if (event.snapshot_ref != record.final_snapshot_ref or event.lineage_id != head.lineage_id
            or not event.checkpoint_ref == target.checkpoint_ref == ctx.snapshot.checkpoint_ref):
        raise CheckProblem('fail', head.event_ref.id, 'initialization, target and snapshot links differ')
    if planning.binding != record.binding or planning.issues:
        raise CheckProblem('fail', record.planning_ref.id, 'no_change needs whole-intent planning on the selected binding')
    # A reused head has two independently addressable input histories.
    for ref in dict.fromkeys((ctx.checkpoint_ref, ctx.snapshot.checkpoint_ref)):
        try:
            captured = repository.read_capture_binding(ref)
        except RepositoryConflict as exc:
            raise CheckProblem('error', ref.id, str(exc)) from exc
        if captured != ctx.snapshot.binding:
            raise CheckProblem('fail', ref.id, 'acquired files, parse or evidence differ from snapshot binding')

    return {'closure': ctx.closure_ref.id, 'run_record': ctx.record_ref.id, 'context': record.binding.context_ref.id,
            'checking_checkpoint': ctx.checkpoint_ref.id, 'snapshot_checkpoint': ctx.snapshot.checkpoint_ref.id,
            'tool': ctx.checkpoint.tool_ref.id, 'parse': ctx.checkpoint.parse_ref.id if ctx.checkpoint.parse_ref else None,
            'evidence': [ref.id for ref in ctx.checkpoint.evidence_refs], 'target': head.target_ref.id,
            'head': record.binding.head_ref.id, 'initialization_event': head.event_ref.id,
            'snapshot': head.snapshot_ref.id, 'planning': record.planning_ref.id,
            'source_sha256': dict(mapping(ctx.snapshot.binding['sources'])),
            'normalized_cache_sha256': dict(mapping(ctx.snapshot.binding['normalized_caches']))}


def all_mandatory_toy_rules(ctx: ValidationInputs, repository: PublicationRepository) -> dict[str, object]:
    ref = ctx.record.rule_ref
    if ref is None:
        raise CheckProblem('error', ctx.record_ref.id + '/rule_ref', 'missing formal rule audit')
    audit = _read(repository, ref, RuleAudit)
    if audit.binding != ctx.record.binding:
        raise CheckProblem('fail', ref.id + '/binding', 'rule audit differs from the checking run and snapshot')
    deck = mapping(mapping(ctx.inputs['tech'])['rules'])
    owners = mapping(mapping(ctx.inputs['tech_bundle'])['owners'])
    uri = text(mapping(owners['rules'])['path'])
    sha = text(mapping(ctx.snapshot.binding['sources'])[uri])
    declarations = [mapping(row) for row in sequence(deck['rules'])]
    required = {text(row['id']): (i, row) for i, row in enumerate(declarations) if row['required'] is True}
    ids = Counter(text(row['id']) for row in audit.checks)
    if not required or len(required) != len(declarations) or ids != Counter(required.keys()):
        raise CheckProblem('fail', ref.id + '/checks', 'formal audit must cover every bound mandatory rule exactly once',
                           details={'expected': list(required), 'observed_counts': dict(ids), 'deck': uri})
    observations = []
    for i, row in enumerate(audit.checks):
        rule = text(row['id'])
        index, declaration = required[rule]
        pointer = f'/rules/{index}'
        source = mapping(row['source'])
        location = f'{ref.id}/checks/{i}'
        if (row['declaration'] != declaration or (source['uri'], source['sha256'], source['field'])
                != (uri, sha, pointer)):
            raise CheckProblem('fail', location, f'{rule}: declaration or source differs from {uri}#{pointer}')
        if row['status'] != 'pass':
            raise CheckProblem('fail' if row['status'] == 'violation' else 'error', location + '/status',
                               f'{rule}: {text(row["status"])}')
        observations.append({'id': rule, 'status': row['status'], 'location': location, 'source': uri + '#' + pointer})
    if audit.issues:
        raise CheckProblem('fail', ref.id + '/issues/0', audit.issues[0].message)
    return {'rule_audit': ref.id, 'checking_context': audit.binding.context_ref.id,
            'snapshot': audit.binding.snapshot_ref.id, 'rules_uri': uri, 'rules_sha256': sha,
            'checks': observations}


all_mandatory_rules = all_mandatory_toy_rules
