"""Read the versioned layout document and compare its owners to frozen records."""
from __future__ import annotations

from collections.abc import Mapping
from decimal import Decimal, InvalidOperation
from fractions import Fraction
import json

from layauto_v2.domain.artifacts import ref_value
from layauto_v2.domain.evidence import SourceFile
from layauto_v2.domain.policy import LIFECYCLE
from layauto_v2.domain.publication import RuleAudit

from .binding import ValidationInputs
from .result import CheckProblem


def read_layout(source: SourceFile) -> dict[str, object]:
    def pairs(items: list[tuple[str, object]]) -> dict[str, object]:
        fields: dict[str, object] = {}
        for key, value in items:
            if key in fields:
                raise ValueError(f'duplicate JSON object key {key!r}')
            fields[key] = value
        return fields

    def invalid_constant(spelling: str) -> object:
        raise ValueError(f'invalid JSON constant {spelling}')

    try:
        # Decimal retains the input number type and value for diagnostics.
        doc = json.loads(source.data.decode('utf-8'), object_pairs_hook=pairs,
                         parse_float=Decimal, parse_constant=invalid_constant)
    except json.JSONDecodeError as exc:
        raise CheckProblem('error', f'{source.uri}:{exc.lineno}:{exc.colno}', exc.msg) from exc
    except UnicodeDecodeError as exc:
        raise CheckProblem('error', f'{source.uri}@{exc.start}', 'layout is not UTF-8') from exc
    except (ValueError, RecursionError, InvalidOperation) as exc:
        raise CheckProblem('error', source.uri, str(exc)) from exc
    if not isinstance(doc, dict):
        raise CheckProblem('fail', source.uri, 'expected a layout object')
    return doc


def _segment(key: str) -> str:
    return key.replace('~', '~0').replace('/', '~1')


def _describe(value: object) -> object:
    if isinstance(value, Mapping):
        return f'object with {len(value)} fields'
    if isinstance(value, (tuple, list)):
        return f'array with {len(value)} elements'
    if isinstance(value, Decimal):
        return str(value) + ' (JSON decimal)'
    return value


def _compare(actual: object, expected: object, location: str, origin: str) -> None:
    # Interpret the two tagged scalars only where the frozen owner has that
    # type. A regular map may itself have numerator and denominator fields.
    if isinstance(expected, Fraction):
        expected = {'numerator': str(Decimal(expected.numerator)),
                    'denominator': str(Decimal(expected.denominator))}
    elif isinstance(expected, bytes):
        expected = {'$bytes': expected.hex()}
    if isinstance(actual, dict) and isinstance(expected, Mapping):
        for key in sorted(actual.keys() | expected.keys()):
            child = '/' + _segment(key)
            if key not in actual or key not in expected:
                reason = 'missing layout field' if key not in actual else 'unexpected layout field'
                raise CheckProblem('fail', location + child, reason, evidence_refs=(origin + child,))
            _compare(actual[key], expected[key], location + child, origin + child)
        return
    if isinstance(actual, list) and isinstance(expected, (tuple, list)) and len(actual) == len(expected):
        for i, (item, frozen) in enumerate(zip(actual, expected)):
            _compare(item, frozen, f'{location}/{i}', f'{origin}/{i}')
        return
    # bool compares equal to 0/1 in Python but has its own JSON wire type.
    if type(actual) is not type(expected) or actual != expected:
        raise CheckProblem('fail', location, 'layout value differs',
                           evidence_refs=(origin,),
                           details={'expected': _describe(expected), 'actual': _describe(actual)})


def _check_members(actual: dict[str, object], expected: Mapping[str, tuple[object, str]],
                   location: str, owner: str) -> None:
    for name in sorted(actual.keys() | expected.keys()):
        pointer = location + '/' + _segment(name)
        if name not in expected:
            raise CheckProblem('fail', pointer, 'unexpected layout field', evidence_refs=(owner,))
        value, origin = expected[name]
        if name not in actual:
            raise CheckProblem('fail', pointer, 'missing layout field', evidence_refs=(origin,))
        _compare(actual[name], value, pointer, origin)


def json_components(ctx: ValidationInputs, source: SourceFile, audit: RuleAudit) -> dict[str, object]:
    doc = read_layout(source)
    snapshot, record = ctx.snapshot, ctx.record
    rule_ref = record.rule_ref
    if rule_ref is None or audit.binding != record.binding:
        raise CheckProblem('error', ctx.record_ref.id + '#/rule_ref', 'missing bound lifecycle audit')
    from layauto_v2.domain.codec import FrozenMap
    from layauto_v2.domain.tech_roles import rule_evaluator_family
    rules = [
        (i, row) for i, row in enumerate(audit.checks)
        if row['id'] == LIFECYCLE or (
            isinstance((decl := row.get('declaration')), FrozenMap)
            and rule_evaluator_family(str(decl.get('exact_evaluator_ref', ''))) == 'no_change_lifecycle'
        )
    ]
    if len(rules) != 1:
        raise CheckProblem('error', rule_ref.id + '#/checks', 'expected one frozen lifecycle row')
    index, lifecycle = rules[0]
    record_id, snapshot_id = ctx.record_ref.id, record.final_snapshot_ref.id
    # Each value carries its real owner. The snapshot creator and the checking
    # run can differ on a reused baseline.
    links = {
        'run_id': (record.run_id, record_id + '#/run_id'),
        'snapshot_run_id': (snapshot.run_id, snapshot_id + '#/run_id'),
        'closure_ref': (ref_value(ctx.closure_ref), ctx.closure_ref.id),
        'run_record_ref': (ref_value(ctx.record_ref), ctx.closure_ref.id + '#/run_record_ref'),
        'context_ref': (ref_value(record.binding.context_ref), record_id + '#/binding/context_ref'),
        'head_ref': (ref_value(record.binding.head_ref), record_id + '#/binding/head_ref'),
        'final_snapshot_ref': (ref_value(record.final_snapshot_ref), record_id + '#/final_snapshot_ref'),
        'snapshot_checkpoint_ref': (ref_value(snapshot.checkpoint_ref), snapshot_id + '#/checkpoint_ref'),
        'ordered_commit_ids': ([ref_value(ref) for ref in record.ordered_commit_ids], record_id + '#/ordered_commit_ids'),
        'rule_ref': (ref_value(rule_ref), record_id + '#/rule_ref'),
    }
    lifecycle_origin = f'{rule_ref.id}#/checks/{index}'
    components = {
        'schema_version': ('layauto-layout-export/1', 'layauto-layout-export/1'),
        'snapshot_schema': (snapshot.schema_version, snapshot_id + '#/schema_version'),
        'version': (snapshot.version, snapshot_id + '#/version'),
        'binding': (snapshot.binding, snapshot_id + '#/binding'),
        'state': (snapshot.state, snapshot_id + '#/state'),
        'lifecycle': (lifecycle, lifecycle_origin),
    }
    pointer = source.uri + '#'
    linkage = doc.pop('linkage', None)
    if not isinstance(linkage, dict):
        raise CheckProblem('fail', pointer + '/linkage', 'expected layout linkage object', evidence_refs=(record_id,))
    _check_members(linkage, links, pointer + '/linkage', record_id)
    _check_members(doc, components, pointer, snapshot_id)
    return {'components': sorted(snapshot.state), 'run_id': record.run_id, 'snapshot_run_id': snapshot.run_id,
            'lifecycle_check': lifecycle_origin}
