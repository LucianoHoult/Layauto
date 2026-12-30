"""Compare the literal CDL read from disk to the selected circuit or fixture."""
from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction

from layauto_v2.domain.codec import FrozenMap, Value
from layauto_v2.domain.evidence import SourceFile
from layauto_v2.domain.geometry import integer, mapping, sequence, text
from layauto_v2.importers.cdl import parse_cdl

from .binding import ValidationInputs
from .result import CheckProblem


@dataclass(frozen=True)
class _Field:
    value: object
    location: str


_Fields = dict[str, _Field]


def _rows(value: Value) -> tuple[FrozenMap, ...]:
    return tuple(mapping(entry) for entry in sequence(value))


def _name(identity: Value) -> str:
    return text(mapping(identity)['name'])


def _line(location: Value) -> str:
    ref = mapping(location)
    return f"{text(ref['uri'])}:{integer(ref['line'])}:{integer(ref['column'])}"


def _parameter(row: FrozenMap) -> dict[str, object]:
    value = row['exact']
    return {'axis': row['axis'], 'unit': row['unit'],
            'value': str(value) if isinstance(value, Fraction) else value}


def _read(source: SourceFile, tech: FrozenMap) -> _Fields:
    doc = parse_cdl(source, tech)
    fields = {'dialect': _Field(doc['dialect'], source.uri)}
    for top in _rows(doc['tops']):
        cell = text(top['name'])
        loc = mapping(top['field_sources'])
        fields[cell + '/pins'] = _Field(list(sequence(top['pins'])), _line(loc['name']))
        fields[cell + '/globals'] = _Field(sorted(text(g) for g in sequence(top['globals'])), _line(loc['name']))
        for device in _rows(top['devices']):
            path = cell + '/' + text(device['name'])
            loc = mapping(device['field_sources'])
            fields[path + '/model'] = _Field(device['model'], _line(loc['model']))
            for role, net in zip(sequence(device['terminal_order']), sequence(device['terminals'])):
                fields[f'{path}/terminals/{text(role)}'] = _Field(net, _line(loc[text(role)]))
            for token, param in mapping(device['parameters']).items():
                row = mapping(param)
                fields[f'{path}/parameters/{token}'] = _Field(_parameter(row), _line(row['source']))
    return fields


def _current(ctx: ValidationInputs) -> _Fields:
    root = ctx.record.final_snapshot_ref.id + '#/state/current'
    current = mapping(ctx.snapshot.state['current'])
    fields = {'dialect': _Field(current['dialect'], root + '/dialect')}
    for i, top in enumerate(_rows(current['cells'])):
        cell = _name(top['id'])
        path = f'{root}/cells/{i}'
        fields[f'{cell}/pins'] = _Field([_name(p) for p in _rows(top['ports'])], f'{path}/ports')
        fields[f'{cell}/globals'] = _Field(sorted(_name(p) for p in _rows(top['globals'])), f'{path}/globals')
        for j, device in enumerate(_rows(top['devices'])):
            name = cell + '/' + _name(device['id'])
            origin = f'{path}/devices/{j}'
            fields[name + '/model'] = _Field(device['model'], origin + '/model')
            for k, terminal in enumerate(_rows(device['terminals'])):
                fields[f"{name}/terminals/{text(terminal['role'])}"] = _Field(
                    _name(terminal['net_id']), f'{origin}/terminals/{k}/net_id/name')
            for k, param in enumerate(_rows(device['parameters'])):
                fields[f"{name}/parameters/{text(param['token'])}"] = _Field(
                    _parameter(param), f'{origin}/parameters/{k}')
    return fields


def _compare(actual: _Fields, expected: _Fields, source: SourceFile, basis: str) -> dict[str, object]:
    for name in sorted(actual.keys() | expected.keys()):
        found, wanted = actual.get(name), expected.get(name)
        if found is None or wanted is None or found.value != wanted.value:
            observed = found.value if found else None
            required = wanted.value if wanted else None
            raise CheckProblem('fail', found.location if found else source.uri,
                               f'CDL field {name} differs', evidence_refs=(wanted.location if wanted else basis,),
                               details={'field': name, 'expected': required, 'actual': observed})
    return {'basis': basis, 'fields': {name: field.value for name, field in actual.items()}}


def cdl_semantics(ctx: ValidationInputs, source: SourceFile) -> dict[str, object]:
    return _compare(_read(source, mapping(ctx.inputs['tech'])), _current(ctx), source,
                    ctx.record.final_snapshot_ref.id + '#/state/current')


def fixture_cdl(ctx: ValidationInputs, actual: SourceFile, golden: SourceFile) -> dict[str, object]:
    tech = mapping(ctx.inputs['tech'])
    return _compare(_read(actual, tech), _read(golden, tech), actual, golden.uri)
