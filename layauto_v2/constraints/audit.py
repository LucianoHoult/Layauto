"""Freeze a formal rule invocation for repository readback."""
from __future__ import annotations

from collections import Counter
from collections.abc import Iterator
from dataclasses import replace
from itertools import combinations

from layauto_v2.domain.codec import FrozenMap
from layauto_v2.domain.geometry import source_value
from layauto_v2.domain.policy import LI_SPACING, M1_SPACING, REQUIRED_M1_RULES
from layauto_v2.domain.publication import AuditBinding, AuditIssue, RuleAudit
from layauto_v2.tech.rules import RuleRecord

from .result import MissingRule, PairMeasurement, RuleCheck, RuleReport, ShapeWitness


def _shape(shape: ShapeWitness) -> FrozenMap:
    return FrozenMap({'record_id': shape.record_id, 'rect': shape.rect.bounds,
                      'source': source_value(shape.source), 'region_id': shape.region_id,
                      'piece_id': shape.piece_id, 'cuts': tuple(_shape(cut) for cut in shape.cuts)})


def _pair(pair: PairMeasurement) -> FrozenMap:
    return FrozenMap({'first': _shape(pair.first), 'second': _shape(pair.second),
                      'dx_dbu': pair.dx_dbu, 'dy_dbu': pair.dy_dbu, 'nm_per_dbu': pair.nm_per_dbu,
                      'threshold_nm': pair.threshold_nm, 'same_layer_contact': pair.same_layer_contact,
                      'status': pair.status, 'distance_nm': pair.distance_nm,
                      'distance_squared_nm2': pair.distance_squared_nm2})


def _row(check: RuleCheck) -> FrozenMap:
    rule, issue = check.rule, check.issue
    return FrozenMap({
        'id': rule.id, 'status': check.status, 'source': source_value(rule.source),
        'declaration': rule.declaration if isinstance(rule, RuleRecord) else None,
        'policy_action': check.policy_action, 'threshold_nm': check.threshold_nm,
        'issue': None if issue is None else {'code': issue.code, 'message': issue.message,
                                             'source': source_value(issue.source)},
        'pairs': tuple(_pair(pair) for pair in check.pairs),
        'operands': tuple(tuple(_shape(s) for s in pieces) for pieces in check.operands),
        'observations': tuple(item.to_value() for item in check.observations),
    })


def _issue(check: RuleCheck) -> AuditIssue | None:
    rule = check.rule
    if check.issue is not None:
        return AuditIssue(check.issue.code, f'{rule.id}: {check.issue.message}', (check.issue.source,))
    if isinstance(rule, MissingRule):
        return AuditIssue('MissingRule', f'{rule.id} is absent from the bound catalog', (rule.source,))
    violations = [source for item in check.observations if item.status == 'violation' for source in item.sources]
    for pair in check.violations:
        violations.extend((pair.first.source, pair.second.source))
    if check.status == 'pass':
        if not check.policy_action and not violations and not any(o.status == 'violation' for o in check.observations):
            return None
        return AuditIssue('InconsistentRuleResult', f'{rule.id}: reported pass conflicts with its evidence or policy',
                          tuple(dict.fromkeys((rule.source, *violations))))
    return AuditIssue('RuleViolation' if check.status == 'violation' else 'RequiredRuleNotPassed',
                      f'{rule.id}: {check.status}', tuple(dict.fromkeys((rule.source, *violations))))


def _spacing_pair_issues(check: RuleCheck) -> Iterator[AuditIssue]:
    """Match nearest-piece witnesses to the bound drawn objects or effective regions."""
    from layauto_v2.domain.tech_roles import rule_evaluator_family
    rule = check.rule
    family = rule_evaluator_family(rule.declaration.get('exact_evaluator_ref')) if isinstance(rule, RuleRecord) else None
    is_effective = rule.id == LI_SPACING or family == 'effective_spacing'
    is_raw = rule.id == M1_SPACING or family == 'raw_spacing'
    if not (is_effective or is_raw):
        return

    members: dict[ShapeWitness, str] = {}
    objects: dict[str, ShapeWitness] = {}
    for pieces in check.operands:
        for piece in pieces:
            object_id = piece.region_id if is_effective else piece.record_id
            if object_id is None:
                yield AuditIssue('UnboundSpacingOperand', f'{rule.id}: {piece.record_id} has no effective region',
                                 (rule.source, piece.source))
                continue
            members[piece] = object_id
            objects.setdefault(object_id, piece)

    def issue(code: str, detail: str, a: ShapeWitness, b: ShapeWitness) -> AuditIssue:
        sources = (rule.source, a.source, b.source, *(cut.source for cut in (*a.cuts, *b.cuts)))
        return AuditIssue(code, f'{rule.id}: {detail}', tuple(dict.fromkeys(sources)))

    counts: Counter[tuple[str, str]] = Counter()
    for pair in check.pairs:
        a, b = pair.first, pair.second
        left, right = members.get(a), members.get(b)
        if left is None or right is None or left == right:
            yield issue('UnexpectedSpacingPair',
                        f'{a.region_id or a.record_id}, {b.region_id or b.record_id} are not a bound distinct pair', a, b)
            continue
        key = (left, right) if left < right else (right, left)
        counts[key] += 1
        if counts[key] == 2:
            yield issue('DuplicateSpacingPair', f'repeated pair {key[0]}, {key[1]}', a, b)

    # Every counted key is a distinct unordered pair of bound objects. Enumerate
    # the expected keys only when the count proves some measurements are missing.
    n = len(objects)
    if len(counts) < n * (n - 1) // 2:
        for left, right in combinations(sorted(objects), 2):
            if (left, right) not in counts:
                yield issue('MissingSpacingPair', f'missing pair {left}, {right}', objects[left], objects[right])


def freeze_rule_audit(binding: AuditBinding, report: RuleReport) -> RuleAudit:
    counts = Counter(check.rule.id for check in report.checks)
    issues = []
    catalog = replace(report.catalog.source, field='/rules')
    declarations = {rule.id: rule for rule in report.catalog.rules}
    is_generic = report.catalog.schema_version == 'layauto-tech-owner/1'
    expected_rule_ids: tuple[str, ...] = (
        tuple(rule.id for rule in report.catalog.rules) if is_generic else REQUIRED_M1_RULES
    )
    expected_set = set(expected_rule_ids)
    for check in report.checks:
        issue = _issue(check)
        if issue is not None:
            issues.append(issue)
        issues.extend(_spacing_pair_issues(check))
        rule = check.rule
        expected = declarations.get(rule.id, MissingRule(rule.id, catalog))
        if rule != expected:
            issues.append(AuditIssue('RuleDeclarationMismatch', f'{rule.id}: row differs from its catalog declaration',
                                     (rule.source, expected.source)))
        if rule.id not in expected_set:
            issues.append(AuditIssue('UnexpectedRuleResult', f'{rule.id} is outside the bound M1 rule package',
                                     (rule.source,)))
    for rule_id in expected_rule_ids:
        if counts[rule_id] != 1:
            issues.append(AuditIssue('IncompleteRuleReport', f'{rule_id}: expected one result, found {counts[rule_id]}',
                                     (catalog,)))
    return RuleAudit(binding, tuple(_row(check) for check in report.checks), tuple(issues))
