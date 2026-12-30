"""Evaluate bound whole-cell predicates and retain every declared obligation."""
from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import replace

from layauto_v2.domain import policy
from layauto_v2.domain.geometry import text
from layauto_v2.domain.publication import safe_exception_message, safe_exception_type
from layauto_v2.domain.tech_roles import is_legacy_rule_evaluator, rule_evaluator_family
from layauto_v2.tech.rules import RuleRecord
from .coverage import evaluate_coverage
from .declarations import validate_declaration
from .device_rules import evaluate_body, evaluate_recognition, evaluate_terminals
from .drawn import evaluate_fin, evaluate_frame
from .drc_context import ConstraintContext
from .enclosure import evaluate_enclosure
from .lifecycle import evaluate_lifecycle
from .result import MissingRule, RuleCheck, RuleGap, RuleIssue, RuleReport
from .rules import evaluate_effective_spacing, evaluate_li, evaluate_m1, evaluate_raw_spacing

Evaluator = Callable[[ConstraintContext, RuleRecord], RuleCheck]

_REQUIRED_GENERIC_FAMILIES = (
    'frame_containment', 'fin_grid', 'device_recognition', 'body_context',
    'connector_enclosure', 'terminal_graph', 'no_change_lifecycle', 'annotation_coverage',
)


def _check(context: ConstraintContext, rule: RuleRecord, evaluators: Mapping[str, Evaluator],
           complete: bool, *, by_family: Mapping[str, Evaluator] | None = None) -> RuleCheck:
    policy_map = context.catalog.mandatory_policy
    evaluate: Evaluator | None
    if is_legacy_rule_evaluator(rule.evaluator):
        # The closed input grammar recognizes versioned evaluator names. In
        # particular T06 has the same parameter schema as T07; verify the ID too.
        if rule.evaluator.split('/')[1:2] != [rule.id]:
            issue = RuleIssue('EvaluatorMismatch', f'{rule.evaluator} does not implement {rule.id}',
                              rule.location('exact_evaluator_ref'))
            return RuleCheck(rule, 'indeterminate', issue=issue, policy_action=text(policy_map['missing_operator_or_context']))
        evaluate = evaluators.get(rule.id)
    else:
        family = rule_evaluator_family(rule.evaluator)
        evaluate = None if (by_family is None or family is None) else by_family.get(family)
    if evaluate is None:
        if complete:
            issue = RuleIssue('MissingOperator', f'no evaluator for {rule.id}', rule.location('exact_evaluator_ref'))
            return RuleCheck(rule, 'indeterminate', issue=issue, policy_action=text(policy_map['missing_operator_or_context']))
        return RuleCheck(rule, 'pending')
    try:
        if complete:
            validate_declaration(rule)
        return evaluate(context, rule)
    except RuleGap as gap:
        return RuleCheck(rule, 'indeterminate', issue=gap.issue, policy_action=text(policy_map['missing_operator_or_context']))
    except Exception as exc:
        issue = RuleIssue('PredicateExecutionError', f'{safe_exception_type(exc)}: {safe_exception_message(exc)}',
                          rule.location('exact_evaluator_ref'))
        return RuleCheck(rule, 'error', issue=issue, policy_action=text(policy_map['predicate_execution_error']))


def _report(context: ConstraintContext, evaluators: Mapping[str, Evaluator], *,
            complete: bool = False, by_family: Mapping[str, Evaluator] | None = None,
            required_families: tuple[str, ...] = ()) -> RuleReport:
    if type(context) is not ConstraintContext:
        operation = 'check_rules' if complete else 'spacing'
        raise TypeError(f'{operation} requires a published ConstraintContext from open_constraint_context')
    checks = [_check(context, rule, evaluators, complete, by_family=by_family) for rule in context.catalog.rules]
    if context.catalog.schema_version == 'layauto-tech-owner/1':
        if required_families:
            present = {rule_evaluator_family(r.evaluator) for r in context.catalog.rules}
            for family in required_families:
                if family in present:
                    continue
                source = replace(context.catalog.source, field='/rules')
                issue = RuleIssue('MissingRule', f'no rule implements required family {family}', source)
                action = text(context.catalog.mandatory_policy['missing_operator_or_context'])
                checks.append(RuleCheck(MissingRule(family, source), 'indeterminate', issue=issue, policy_action=action))
        return RuleReport(context.version, context.catalog, tuple(checks))

    declared = {c.rule.id for c in checks}
    for rule_id in evaluators:
        if rule_id in declared:
            continue
        source = replace(context.catalog.source, field='/rules')
        issue = RuleIssue('MissingRule', f'{rule_id} is absent from the bound catalog', source)
        action = text(context.catalog.mandatory_policy['missing_operator_or_context'])
        checks.append(RuleCheck(MissingRule(rule_id, source), 'indeterminate', issue=issue, policy_action=action))
    return RuleReport(context.version, context.catalog, tuple(checks))


def check_m1_spacing(context: ConstraintContext) -> RuleReport:
    """Evaluate only M1/raw spacing, preserving the W024 report."""
    return _report(context, {policy.M1_SPACING: evaluate_m1},
                   by_family={'raw_spacing': evaluate_m1})


def check_spacing(context: ConstraintContext) -> RuleReport:
    """Evaluate effective and raw spacing against the same published version and bound deck."""
    return _report(context, {policy.LI_SPACING: evaluate_li, policy.M1_SPACING: evaluate_m1},
                   by_family={'effective_spacing': evaluate_li, 'raw_spacing': evaluate_m1})


def check_rules(context: ConstraintContext) -> RuleReport:
    """Evaluate the M1 obligations once on the explicitly selected publication."""
    return _report(context, {
        policy.FRAME: evaluate_frame,
        policy.FIN_GRID: evaluate_fin,
        policy.RECOGNITION: evaluate_recognition,
        policy.BODY: evaluate_body,
        policy.CONTACT_ENCLOSURE: evaluate_enclosure,
        policy.LI_SPACING: evaluate_li,
        policy.M1_SPACING: evaluate_m1,
        policy.TERMINAL_GRAPH: evaluate_terminals,
        policy.LIFECYCLE: evaluate_lifecycle,
        policy.COVERAGE: evaluate_coverage,
    }, complete=True, by_family={
        'frame_containment': evaluate_frame,
        'fin_grid': evaluate_fin,
        'device_recognition': evaluate_recognition,
        'body_context': evaluate_body,
        'connector_enclosure': evaluate_enclosure,
        'effective_spacing': evaluate_effective_spacing,
        'raw_spacing': evaluate_raw_spacing,
        'terminal_graph': evaluate_terminals,
        'no_change_lifecycle': evaluate_lifecycle,
        'annotation_coverage': evaluate_coverage,
    }, required_families=_REQUIRED_GENERIC_FAMILIES)
