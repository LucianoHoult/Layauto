"""The close gate retains a diagnostic for an inconsistent formal rule package."""
from dataclasses import replace

import pytest

from layauto_v2.constraints.audit import freeze_rule_audit
from layauto_v2.constraints.drc_context import CheckedVersion
from layauto_v2.constraints.result import Observation, PairMeasurement, RuleCheck, RuleIssue, RuleReport, ShapeWitness
from layauto_v2.domain.codec import FrozenMap
from layauto_v2.domain.evidence import SourceRef
from layauto_v2.domain.geometry import Rect
from layauto_v2.domain.policy import LI_SPACING, M1_SPACING, REQUIRED_M1_RULES
from layauto_v2.domain.publication import AuditBinding, ContentRef
from layauto_v2.tech.rules import RuleCatalog, RuleRecord


def passing_report(names=REQUIRED_M1_RULES):
    def ref(kind):
        return ContentRef(kind, 'checking-run', 'a' * 64)

    binding = AuditBinding(ref('sealed_context'), ref('target_intent'), ref('state_head'), ref('snapshot'))
    version = CheckedVersion(binding.context_ref, ref('checkpoint'), ref('tool_run'),
                             binding.head_ref, binding.snapshot_ref, ref('checkpoint'), 0)
    source = SourceRef('tech/rules.json', 'b' * 64)
    rules = tuple(RuleRecord(FrozenMap({'id': name}), SourceRef(source.uri, source.sha256, field=f'/rules/{i}'))
                  for i, name in enumerate(names))
    catalog = RuleCatalog(source, 'test', FrozenMap({}), rules)
    report = RuleReport(version, catalog, tuple(RuleCheck(rule, 'pass') for rule in rules))
    return binding, report


def test_extra_passing_row_keeps_the_complete_report_and_a_located_failure():
    binding, report = passing_report((*REQUIRED_M1_RULES, 'unexpected'))
    audit = freeze_rule_audit(binding, report)
    issue, = audit.issues
    assert issue.code == 'UnexpectedRuleResult' and issue.sources == (report.catalog.rules[-1].source,)
    assert len(audit.checks) == 11


def test_passing_status_cannot_hide_errors_violations_or_another_declaration():
    binding, report = passing_report()
    rows = list(report.checks)
    source = SourceRef('source.gds', 'c' * 64, byte_offset=1648)
    observation = Observation('enclosure', ('via',), 'violation', FrozenMap({'margin': -3}), (source,))
    rows[4] = replace(rows[4], observations=(observation,))
    rows[5] = replace(rows[5], issue=RuleIssue('PredicateExecutionError', 'spacing evaluator failed', rows[5].rule.source))
    first = ShapeWitness('first', Rect(0, 0, 1, 1), source)
    second = ShapeWitness('second', Rect(5, 0, 6, 1), replace(source, byte_offset=2480))
    rows[6] = replace(rows[6], operands=((first,), (second,)),
                      pairs=(PairMeasurement(first, second, 4, 0, 1, 5, False),))
    rows[7] = replace(rows[7], rule=replace(rows[7].rule, source=replace(rows[7].rule.source, field='/foreign')))
    audit = freeze_rule_audit(binding, replace(report, checks=tuple(rows)))
    assert [i.code for i in audit.issues] == [
        'InconsistentRuleResult', 'PredicateExecutionError', 'InconsistentRuleResult', 'RuleDeclarationMismatch']
    assert source in audit.issues[0].sources and second.source in audit.issues[2].sources
    assert all(row['status'] == 'pass' for row in audit.checks)  # retain the actual invocation


def spacing_audit(rule_id, operands, pairs):
    binding, report = passing_report()
    checks = tuple(replace(check, operands=operands, pairs=pairs) if check.rule.id == rule_id else check
                   for check in report.checks)
    return freeze_rule_audit(binding, replace(report, checks=checks))


@pytest.mark.parametrize('rule_id', [LI_SPACING, M1_SPACING])
@pytest.mark.parametrize('size', [0, 1])
def test_no_measurements_are_needed_for_fewer_than_two_objects(rule_id, size):
    source = SourceRef('source.gds', 'c' * 64, byte_offset=12)
    piece = ShapeWitness('record', Rect(0, 0, 1, 1), source)
    if rule_id == LI_SPACING:
        piece = replace(piece, region_id='region', piece_id='piece')
    operands = ((piece,),) if size else ()
    assert not spacing_audit(rule_id, operands, ()).issues


def test_regions_of_one_li_are_distinct_and_multipart_witnesses_count_once():
    source = SourceRef('source.gds', 'c' * 64, byte_offset=12)
    cut = ShapeWitness('cut', Rect(4, 0, 7, 1), replace(source, byte_offset=64))
    a = ShapeWitness('li', Rect(0, 0, 1, 1), source, 'left', 'left-1', (cut,))
    b = replace(a, rect=Rect(1, 0, 4, 1), piece_id='left-2')
    c = replace(a, rect=Rect(7, 0, 9, 1), region_id='right', piece_id='right-1')
    operands = ((a, b), (c,))
    measured = PairMeasurement(c, b, 3, 0, 1, 2, False)
    assert not spacing_audit(LI_SPACING, operands, (measured,)).issues

    # Counting any constituent piece again counts the same two regions again.
    extra = PairMeasurement(a, c, 6, 0, 1, 2, False)
    duplicate, = spacing_audit(LI_SPACING, operands, (measured, extra)).issues
    assert duplicate.code == 'DuplicateSpacingPair'
    assert all(name in duplicate.message for name in (LI_SPACING, 'left', 'right'))
    assert {source, cut.source} <= set(duplicate.sources)

    # An unbound piece or an intra-region measurement cannot stand in for a pair.
    for wrong in (replace(measured, first=replace(c, piece_id='unbound')), replace(measured, first=a)):
        unexpected, missing = spacing_audit(LI_SPACING, operands, (wrong,)).issues
        assert (unexpected.code, missing.code) == ('UnexpectedSpacingPair', 'MissingSpacingPair')
        assert {source, cut.source} <= set(missing.sources)
