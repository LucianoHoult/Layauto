"""Freeze a formal rule invocation for repository readback."""
from __future__ import annotations

from collections import Counter
from collections.abc import Iterator
from dataclasses import replace
from itertools import combinations

from layauto_v2.domain.codec import FrozenMap
from layauto_v2.domain.evidence import SourceRef
from layauto_v2.domain.geometry import mapping, sequence, source_value, text
from layauto_v2.domain.policy import BODY, CONTACT_ENCLOSURE, LI_SPACING, M1_SPACING, REQUIRED_M1_RULES
from layauto_v2.domain.publication import (
    EXTERNAL_BODY_ISSUES_VERSION, AuditBinding, AuditIssue, RuleAudit,
    order_external_body_issues, validate_external_body_issues_structure,
)
from layauto_v2.domain.source_location import ref_from_location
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
    rule = check.rule
    if rule.id not in (LI_SPACING, M1_SPACING):
        return

    members: dict[ShapeWitness, str] = {}
    objects: dict[str, ShapeWitness] = {}
    for pieces in check.operands:
        for piece in pieces:
            object_id = piece.region_id if rule.id == LI_SPACING else piece.record_id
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


def _external_audit_issue(item: FrozenMap) -> AuditIssue:
    return AuditIssue(text(item['code']), text(item['message']), (ref_from_location(mapping(item['source'])),))


def _matches_rule_evidence(item: FrozenMap, check: RuleCheck) -> bool:
    check_kind = text(item['check'])
    item_source = ref_from_location(mapping(item['source']))
    if check_kind == 'external_rail_claim':
        if check.rule.id != BODY or check.status != 'violation' or check.issue is not None:
            return False
        expected_ids = tuple(text(v) for v in (*sequence(item['device_ids']), *sequence(item['path_objects'])))
        return any(
            obs.kind == 'body_to_rail' and obs.status == 'violation' and obs.object_ids == expected_ids
            and any(s.uri == item_source.uri and s.sha256 == item_source.sha256
                    and item_source.field == f'{s.field}/expected_semantic_rail' for s in obs.sources)
            for obs in check.observations
        )
    if check_kind == 'external_tap_enclosure':
        if check.rule.id != CONTACT_ENCLOSURE or check.status != 'violation' or check.issue is not None:
            return False
        tap_id = text(item['tap_id'])
        candidates = {text(v) for v in sequence(item['object_ids'])[1:]}
        return any(
            obs.kind == 'external_enclosure' and obs.status == 'violation'
            and len(obs.object_ids) == 2 and obs.object_ids[0] == tap_id
            and obs.object_ids[1] in candidates and item_source in obs.sources
            for obs in check.observations
        )
    if check_kind == 'external_tap_unique_match':
        return (
            check.rule.id == CONTACT_ENCLOSURE and check.status == 'indeterminate'
            and check.issue is not None and check.issue.code == 'UnconfirmedConnectorMatch'
            and check.issue.source == item_source
        )
    return False


def freeze_rule_audit(binding: AuditBinding, report: RuleReport, *,
                      external_body_issues: tuple[FrozenMap, ...] = ()) -> RuleAudit:
    validated_external: tuple[FrozenMap, ...] = ()
    if external_body_issues:
        validated_external = validate_external_body_issues_structure(
            FrozenMap({'external_body_issues': FrozenMap({
                'schema_version': EXTERNAL_BODY_ISSUES_VERSION,
                'items': external_body_issues,
            })})
        )
    matched_by_check: dict[int, list[int]] = {idx: [] for idx in range(len(report.checks))}
    matched_ordinals: set[int] = set()
    for check_idx, check in enumerate(report.checks):
        for ordinal, ext_item in enumerate(validated_external):
            if ordinal not in matched_ordinals and _matches_rule_evidence(ext_item, check):
                matched_by_check[check_idx].append(ordinal)
                matched_ordinals.add(ordinal)

    counts = Counter(check.rule.id for check in report.checks)
    issues: list[AuditIssue] = []
    catalog = replace(report.catalog.source, field='/rules')
    declarations = {rule.id: rule for rule in report.catalog.rules}
    for check_idx, check in enumerate(report.checks):
        ordered_causes = order_external_body_issues(validated_external, tuple(matched_by_check[check_idx]))
        issues.extend(_external_audit_issue(entry) for entry in ordered_causes)
        issue = _issue(check)
        if issue is not None:
            issues.append(issue)
        issues.extend(_spacing_pair_issues(check))
        rule = check.rule
        expected = declarations.get(rule.id, MissingRule(rule.id, catalog))
        if rule != expected:
            issues.append(AuditIssue('RuleDeclarationMismatch', f'{rule.id}: row differs from its catalog declaration',
                                     (rule.source, expected.source)))
        if rule.id not in REQUIRED_M1_RULES:
            issues.append(AuditIssue('UnexpectedRuleResult', f'{rule.id} is outside the bound M1 rule package',
                                     (rule.source,)))
    for rule_id in REQUIRED_M1_RULES:
        if counts[rule_id] != 1:
            issues.append(AuditIssue('IncompleteRuleReport', f'{rule_id}: expected one result, found {counts[rule_id]}',
                                     (catalog,)))
    unmatched = tuple(ordinal for ordinal in range(len(validated_external)) if ordinal not in matched_ordinals)
    if unmatched:
        ordered_unmatched = order_external_body_issues(validated_external, unmatched)
        issues.extend(_external_audit_issue(entry) for entry in ordered_unmatched)
        unmatched_sources = tuple(ref_from_location(mapping(entry['source'])) for entry in ordered_unmatched)
        issues.append(AuditIssue(
            'InconsistentExternalBodyAudit',
            'rule report lacks corresponding evidence for snapshot external body diagnostics',
            tuple(dict.fromkeys((
                SourceRef(binding.snapshot_ref.id, binding.snapshot_ref.digest, field='/checks/external_body_issues'),
                *unmatched_sources,
            ))),
        ))
    return RuleAudit(binding, tuple(_row(check) for check in report.checks), tuple(issues))
