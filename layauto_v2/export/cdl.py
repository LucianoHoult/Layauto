"""Serialize the committed current circuit in the frozen toy literal dialect."""
from __future__ import annotations

import re
from fractions import Fraction
from hashlib import sha256

from layauto_v2.domain.codec import FrozenMap, rational
from layauto_v2.domain.geometry import integer, mapping, sequence, text
from layauto_v2.domain.publication import BaselineSnapshot
from .facts import at


def _rows(value: object) -> tuple[FrozenMap, ...]:
    return tuple(mapping(item) for item in sequence(value))


def _name(identity: object) -> str:
    return text(mapping(identity)['name'])


def _parameter(param: FrozenMap, axes: FrozenMap, suffix: Fraction) -> tuple[int, str]:
    """Return the original token only when it spells the current exact value."""
    token, literal = text(param['token']), text(param['lexeme'])
    evidence = mapping(param['field_evidence'])
    spelling = text(evidence['lexeme'])
    if axes[token] != param['axis'] or spelling != f'{token}={literal}':
        raise ValueError('parameter token or axis conflicts with its frozen model and field evidence')

    unit, exact = param['unit'], param['exact']
    if unit == 'count' and re.fullmatch('[1-9][0-9]*', literal):
        matches = isinstance(exact, Fraction) and exact == int(literal)
    elif unit == 'metres' and re.fullmatch('[1-9][0-9]*n', literal):
        matches = isinstance(exact, Fraction) and exact == int(literal[:-1]) * suffix
    else:
        matches = unit == 'token' and exact == literal == 'toy'
    if not matches:
        raise ValueError('preserved literal cannot represent the current parameter value')
    return integer(evidence['column']), spelling


def _device(row: FrozenMap, models: FrozenMap, suffix: Fraction, path: str) -> str:
    with at(path):
        name, model_name = _name(row['id']), text(row['model'])
        terminals = _rows(row['terminals'])
        params = _rows(row['parameters'])
    with at('/tech/physical/models/' + model_name):
        model = mapping(models[model_name])
        roles = sequence(model['terminal_order'])
        axes = mapping(model['parameter_axes'])
        required = sequence(model['required_parameters'])
    with at(path + '/terminals'):
        if tuple(t['role'] for t in terminals) != roles:
            raise ValueError('terminal order conflicts with the selected model')
        nets = tuple(_name(t['net_id']) for t in terminals)
    ordered_tokens = []
    with at(path + '/parameters'):
        tokens = tuple(p['token'] for p in params)
        if len(set(tokens)) != len(tokens) or set(tokens) != set(required):
            raise ValueError('parameter set differs from the explicit model requirements')
    for i, param in enumerate(params):
        with at(f'{path}/parameters/{i}'):
            ordered_tokens.append(_parameter(param, axes, suffix))
    return ' '.join((name, *nets, model_name, *(token for _, token in sorted(ordered_tokens))))


def encode_cdl(snapshot: BaselineSnapshot, tech: FrozenMap, policy: FrozenMap) -> bytes:
    """Write every frozen subcircuit, preserving pin/terminal order and token spelling."""
    with at('/tech/formats/cdl_dialect'):
        dialect = mapping(mapping(tech['formats'])['cdl_dialect'])
        suffix = rational(mapping(dialect['numeric_suffixes'])['n'])
        dialect_id = dialect['id']
    with at('/export_policy/cdl_dialect'):
        if policy['cdl_dialect'] != dialect_id or dialect_id != 'toy_literal_cdl/1':
            raise ValueError('incompatible source/output CDL dialect')
    with at('/tech/physical/models'):
        models = mapping(mapping(tech['physical'])['models'])
    with at('/current'):
        current = mapping(snapshot.state['current'])
        selected = _name(current['selected_cell'])
        cells = _rows(current['cells'])
        names = tuple(_name(cell['id']) for cell in cells)
        if current['dialect'] != dialect_id or names.count(selected) != 1:
            raise ValueError('missing selected cell or incompatible current dialect')
    with at('/current/preservation'):
        preservation = mapping(current['preservation'])
        payload = mapping(preservation['payload'])
        if preservation['kind'] != 'source_cdl' or payload['dialect'] != dialect_id:
            raise ValueError('missing source CDL preservation in the selected dialect')
        if (payload['globals'] != () or payload['dependency_closure'] != () or payload['preprocess'] != 'none'
                or payload['empty_closure_sha256'] != sha256(b'[]').hexdigest()):
            raise ValueError('toy literal CDL requires empty globals and a frozen empty dependency closure')
        source, = _rows(preservation['sources'])
        if mapping(snapshot.binding['sources']).get(text(source['uri'])) != text(source['sha256']):
            raise ValueError('source CDL preservation is outside the snapshot binding')
        declarations = {text(top['name']): top for top in _rows(payload['tops'])}
        if len(names) != len(declarations) or set(names) != set(declarations):
            raise ValueError('current subcircuits differ from the preserved source declarations')

    lines = []
    for i, cell in enumerate(cells):
        path = f'/current/cells/{i}'
        with at(path):
            if cell['globals'] != ():
                raise ValueError('global declarations are outside toy literal CDL')
            name = names[i]
            pins = tuple(_name(port) for port in _rows(cell['ports']))
            devices = _rows(cell['devices'])
            declaration = declarations[name]
            if pins != declaration['pins']:
                raise ValueError('pin order conflicts with the preserved .SUBCKT declaration')
            device_names = sorted(_name(device['id']) for device in devices)
            if device_names != sorted(text(device['name']) for device in _rows(declaration['devices'])):
                raise ValueError('current devices differ from the preserved source declarations')
            lines.append(' '.join(('.SUBCKT', name, *pins)))
        for j, row in enumerate(devices):
            lines.append(_device(row, models, suffix, f'{path}/devices/{j}'))
        lines.append('.ENDS ' + name)
    return ('\n'.join(lines) + '\n').encode('utf-8')
