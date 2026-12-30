"""Read an eligible manifest's objects once, then evaluate the frozen obligations."""
from __future__ import annotations

from collections.abc import Callable, Mapping
from time import perf_counter_ns

from layauto_v2.domain.artifacts import ArtifactObject
from layauto_v2.domain.codec import freeze_map
from layauto_v2.domain.evidence import SourceFile, SourceRef
from layauto_v2.domain.geometry import text
from layauto_v2.domain.publication import RuleAudit
from layauto_v2.domain.results import InputError
from layauto_v2.repository import PublicationRepository, RepositoryConflict

from .binding import ValidationInputs, open_validation, read_published
from .cdl import cdl_semantics
from .gds import geometry_readback
from .golden import fixture_oracle
from .layout import json_components
from .policy import all_mandatory_toy_rules, audit_readiness
from .profile import load_profile
from .result import CheckProblem, CheckResult, ValidationFailure, ValidationResult, failure_code


def _located(source: SourceRef) -> str:
    fields = [f'{name}={value}' for name in ('line', 'column', 'byte_offset', 'record_index')
              if (value := getattr(source, name)) is not None]
    return source.uri + '#' + (source.field or '') + ','.join(fields)


def _run(check_id: str, evidence: tuple[str, ...], details: dict[str, object],
         check: Callable[[], Mapping[str, object]]) -> CheckResult:
    start = perf_counter_ns()
    try:
        facts = check()
    except CheckProblem as exc:
        problem = exc
    except InputError as exc:
        issue = exc.issue
        problem = CheckProblem('error', _located(issue.source), f'{issue.code}: {issue.message}')
    else:
        details.update(facts)
        return CheckResult(check_id, 'pass', 'complete', 'info', 'accept', 'All declared comparisons matched.',
                           evidence, (), (perf_counter_ns() - start) // 1_000_000, None, freeze_map(details))
    details.update(problem.details)
    return CheckResult(check_id, problem.status, problem.coverage, 'error', 'reject', problem.reason,
                       evidence + problem.evidence_refs, (problem.location,),
                       (perf_counter_ns() - start) // 1_000_000, None, freeze_map(details))


def _artifact(ctx: ValidationInputs, obj: ArtifactObject, details: dict[str, object],
              sources: dict[str, SourceFile], repository: PublicationRepository) -> Mapping[str, object]:
    integrity: dict[str, object] = {
        'uri': obj.uri, 'declared_bytes': obj.size_bytes, 'declared_sha256': obj.actual_byte_sha256,
        'actual_bytes': None, 'actual_sha256': None, 'matched': None,
    }
    details['integrity'] = integrity
    try:
        source = SourceFile(obj.uri, read_published(ctx.site_parent, obj.uri))
    except OSError as exc:
        raise CheckProblem('error', obj.uri, str(exc), coverage='none') from exc
    matched = len(source.data) == obj.size_bytes and source.sha256 == obj.actual_byte_sha256
    integrity.update(actual_bytes=len(source.data), actual_sha256=source.sha256, matched=matched)
    if not matched:
        raise CheckProblem('fail', obj.uri, 'Published length or SHA-256 differs from the disk manifest.')
    sources[obj.type] = source
    if obj.type == 'gds':
        return geometry_readback(ctx, source)
    if obj.type == 'cdl':
        return cdl_semantics(ctx, source)

    rule_ref = ctx.record.rule_ref
    if rule_ref is None:
        raise CheckProblem('error', ctx.record_ref.id + '/rule_ref', 'Missing W027 rule audit.')
    try:
        audit = repository.read(rule_ref)
    except RepositoryConflict as exc:
        raise CheckProblem('error', rule_ref.id, str(exc)) from exc
    if not isinstance(audit, RuleAudit) or audit.binding != ctx.record.binding:
        raise CheckProblem('fail', rule_ref.id, 'Rule audit belongs to a different checked version.')
    return json_components(ctx, source, audit)


def validate_core_artifacts(repository: PublicationRepository, run_id: str, manifest_uri: str) -> ValidationResult:
    """Validate one published W028 set. Ineligible inputs raise ValidationPrerequisiteError."""
    ctx = open_validation(repository, run_id, manifest_uri)
    profile = load_profile(ctx)
    marker = SourceRef(ctx.manifest.uri, ctx.manifest_sha256)
    sources: dict[str, SourceFile] = {}
    checks: dict[str, CheckResult] = {}
    ids = {'gds': 'geometry_readback', 'cdl': 'cdl_semantics', 'json': 'json_components'}
    snapshot_id = ctx.record.final_snapshot_ref.id
    base = (ctx.record_ref.id, snapshot_id, ctx.checkpoint_ref.id)
    for index, obj in enumerate(ctx.manifest.objects):
        check_id = ids[obj.type]
        evidence: tuple[str, ...] = base + (f'{marker.uri}#/objects/{index}', obj.uri)
        if obj.type == 'json' and ctx.record.rule_ref is not None:
            evidence += (ctx.closure_ref.id, ctx.record.rule_ref.id)
        details: dict[str, object] = {}
        checks[check_id] = _run(check_id, evidence, details,
                                lambda: _artifact(ctx, obj, details, sources, repository))

    if profile.fixture_oracle_required:
        checks['fixture_oracle'] = _run('fixture_oracle', base + tuple(s.uri for s in sources.values()), {},
                                        lambda: fixture_oracle(ctx, sources))
    checks['audit_readiness'] = _run('audit_readiness', base + (ctx.closure_ref.id,), {},
                                     lambda: audit_readiness(ctx, repository))
    rule_refs = (ctx.record.rule_ref.id,) if ctx.record.rule_ref else ()
    rules_check_id = profile.mandatory_rules_check_id
    checks[rules_check_id] = _run(rules_check_id, base + rule_refs, {},
                                  lambda: all_mandatory_toy_rules(ctx, repository))
    ordered = [checks[name] for name in profile.required]
    for index, name in enumerate(profile.deferred):
        obligation = profile.obligations[name]
        ordered.append(CheckResult(name, 'deferred', 'none', 'warning', 'requires_review',
                                   "Deferred by the frozen policy: " + text(obligation["expected_proof"]),
                                   (f'{profile.source.uri}#/deferred/{index}', ctx.checkpoint_ref.id), (),
                                   None, None, freeze_map({'obligation': obligation})))

    rejected = tuple(row for row in ordered if row.policy_disposition == 'reject')
    failure = None
    if rejected:
        failure = ValidationFailure(run_id, failure_code(rejected), ', '.join(f'{row.check_id}={row.execution_status}' for row in rejected),
                                    (ctx.record_ref.id, snapshot_id, f'{marker.uri}@sha256:{marker.sha256}'),
                                    tuple(location for row in rejected for location in row.localized_refs))
    return ValidationResult(run_id, ctx.record_ref, ctx.record.final_snapshot_ref, ctx.record.ordered_commit_ids,
                            marker, profile.source, tuple(ordered), 'reject' if failure else 'requires_review', failure)
