"""Semantic fields of whole-cell predicates beyond the input variant grammar."""
from layauto_v2.domain.geometry import mapping
from layauto_v2.tech.rules import RuleRecord

from .result import RuleGap

# W022 already certifies T01, W014 certifies the body/terminal contracts,
# and the W010/W024/W025 evaluators bind their own specific semantics.
_CONTRACTS = {
    'T02.fin_grid': (
        'all FIN',
        'exact width, pitch and phase from selected FIN profile; full fixture sequence from input/oracle'),
    'T03.recognition': (
        'all source/target devices and all recognized channels',
        'one stripe per active, full crossings, counts and L/W match CDL, NF=M=1, one-to-one and no reduction'),
    'T09.lifecycle': (
        'local exported records and CDL only; context read-only bound input',
        'no_change preserves all declared semantics, drawn geometry and frame; empty ECO chain'),
    'T10.coverage': (
        'all drawn and effective regions',
        'retain every shape, disclose absent annotations, marker nonconducting, '
        'same-label islands not electrically shorted by label'),
}
_PARAMETERS: dict[str, dict[str, object]] = {
    'T04.body': {'active_enclosure_nm': 10},  # >=10 is part of the registered predicate.
    'T09.lifecycle': {'ordered_eco_commit_count': 0},
    'T10.coverage': {'unknown_nonconductor_policy': 'preserve_disclose',
                     'disconnected_label_policy': 'keep_separate_disclose'},
}


def validate_declaration(rule: RuleRecord) -> None:
    from layauto_v2.domain.tech_roles import exact_nm, is_legacy_rule_evaluator, rule_evaluator_family
    if is_legacy_rule_evaluator(rule.evaluator):
        contract = _CONTRACTS.get(rule.id)
        if contract:
            for field, value in zip(('scope', 'predicate'), contract):
                if rule.declaration[field] != value:
                    raise RuleGap('UnsupportedRuleDeclaration', f'unsupported {rule.id} {field}', rule.location(field))
        parameters = mapping(rule.declaration['parameters'])
        for field, expected in _PARAMETERS.get(rule.id, {}).items():
            if parameters.get(field) != expected:
                raise RuleGap('UnsupportedRuleDeclaration', f'{rule.evaluator} requires {field}={expected}',
                              rule.location(f'parameters/{field}'))
        return

    family = rule_evaluator_family(rule.evaluator)
    parameters = mapping(rule.declaration['parameters'])
    if family == 'no_change_lifecycle':
        if parameters.get('ordered_eco_commit_count') != 0:
            raise RuleGap('UnsupportedRuleDeclaration', f'{rule.evaluator} requires ordered_eco_commit_count=0',
                          rule.location('parameters/ordered_eco_commit_count'))
    elif family == 'annotation_coverage':
        for field, expected in (('unknown_nonconductor_policy', 'preserve_disclose'),
                                ('disconnected_label_policy', 'keep_separate_disclose')):
            if parameters.get(field) != expected:
                raise RuleGap('UnsupportedRuleDeclaration', f'{rule.evaluator} requires {field}={expected}',
                              rule.location(f'parameters/{field}'))
    elif family == 'body_context':
        try:
            if exact_nm(parameters['active_enclosure_nm']) < 0:
                raise ValueError('negative')
        except (KeyError, ValueError) as exc:
            raise RuleGap('UnsupportedRuleDeclaration', f'{rule.evaluator} requires nonnegative active_enclosure_nm',
                          rule.location('parameters/active_enclosure_nm')) from exc
