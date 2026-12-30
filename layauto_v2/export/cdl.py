"""Serialize the committed current circuit in the frozen toy literal dialect."""
from __future__ import annotations

from hashlib import sha256

from layauto_v2.domain.codec import FrozenMap
from layauto_v2.domain.geometry import integer, mapping, sequence, text
from layauto_v2.domain.profile_dialects import (
    CdlDialectSpec, CdlLiteralError, SUPPORTED_CDL_DIALECTS, parse_cdl_literal, resolve_cdl_dialect,
)
from layauto_v2.domain.publication import BaselineSnapshot
from .facts import at


def _rows(value: object) -> tuple[FrozenMap, ...]:
    return tuple(mapping(item) for item in sequence(value))


def _name(identity: object) -> str:
    return text(mapping(identity)['name'])


def _parameter(param: FrozenMap, axes: FrozenMap, dialect: CdlDialectSpec,
               allowed_tokens: tuple[str, ...] | None) -> tuple[tuple[int, int], str] | None:
    """Return the original token only when it spells the current exact value."""
    token, literal = text(param['token']), text(param['lexeme'])
    evidence = mapping(param['field_evidence'])
    spelling = text(evidence['lexeme'])
    axis = text(axes[token])
    if axis != param['axis']:
        raise ValueError('parameter token or axis conflicts with its frozen model and field evidence')
    if evidence.get('origin') == 'model_default':
        if dialect.is_legacy:
            raise ValueError('model_default parameter is unsupported in legacy CDL dialect')
        return None
    k_part, eq_part, v_part = spelling.partition('=')
    key_ok = (k_part.lower() == token.lower()) if dialect.parameter_key_case == 'insensitive' else (k_part == token)
    if eq_part != '=' or not key_ok or v_part != literal:
        raise ValueError('parameter token or axis conflicts with its frozen model and field evidence')

    try:
        expected_exact, expected_unit = parse_cdl_literal(axis, literal, dialect, allowed_tokens)
    except CdlLiteralError as exc:
        raise ValueError('preserved literal cannot represent the current parameter value') from exc
    if param['unit'] != expected_unit or param['exact'] != expected_exact:
        raise ValueError('preserved literal cannot represent the current parameter value')
    return (integer(evidence['line']), integer(evidence['column'])), spelling


def _device(row: FrozenMap, models: FrozenMap, dialect: CdlDialectSpec, path: str) -> str:
    with at(path):
        name, model_name = _name(row['id']), text(row['model'])
        terminals = _rows(row['terminals'])
        params = _rows(row['parameters'])
    with at('/tech/physical/models/' + model_name):
        model = mapping(models[model_name])
        roles = sequence(model['terminal_order'])
        axes = mapping(model['parameter_axes'])
        required = {text(item) for item in sequence(model['required_parameters'])}
        defaults = set(mapping(model['default_parameters']))
        allowed_tokens_map = mapping(model['allowed_tokens']) if 'allowed_tokens' in model else None
    with at(path + '/terminals'):
        if tuple(t['role'] for t in terminals) != roles:
            raise ValueError('terminal order conflicts with the selected model')
        nets = tuple(_name(t['net_id']) for t in terminals)
    ordered_tokens: list[tuple[tuple[int, int], str]] = []
    with at(path + '/parameters'):
        tokens = tuple(text(p['token']) for p in params)
        if dialect.is_legacy:
            if len(set(tokens)) != len(tokens) or set(tokens) != required:
                raise ValueError('parameter set differs from the explicit model requirements')
        else:
            if len(set(tokens)) != len(tokens) or not (required | defaults <= set(tokens) <= set(axes)):
                raise ValueError('parameter set differs from the explicit model requirements')
    for i, param in enumerate(params):
        with at(f'{path}/parameters/{i}'):
            tok_name = text(param['token'])
            allowed_toks: tuple[str, ...] | None = None
            if allowed_tokens_map is not None and tok_name in allowed_tokens_map:
                allowed_toks = tuple(text(x) for x in sequence(allowed_tokens_map[tok_name]))
            emitted = _parameter(param, axes, dialect, allowed_toks)
            if emitted is not None:
                ordered_tokens.append(emitted)
    return ' '.join((name, *nets, model_name, *(token for _, token in sorted(ordered_tokens))))


def encode_cdl(snapshot: BaselineSnapshot, tech: FrozenMap, policy: FrozenMap) -> bytes:
    """Write every frozen subcircuit, preserving pin/terminal order and token spelling."""
    with at('/tech/formats/cdl_dialect'):
        dialect_spec = resolve_cdl_dialect(mapping(tech['formats']))
        dialect_id = dialect_spec.id
    with at('/export_policy/cdl_dialect'):
        if policy['cdl_dialect'] != dialect_id or dialect_id not in SUPPORTED_CDL_DIALECTS:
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
        doc_globals = tuple(text(g) for g in sequence(payload['globals']))
        if ((dialect_spec.is_legacy and doc_globals) or payload['dependency_closure'] != ()
                or payload['preprocess'] != 'none'
                or payload['empty_closure_sha256'] != sha256(b'[]').hexdigest()):
            raise ValueError('CDL dialect requires frozen empty dependency closure')
        source, = _rows(preservation['sources'])
        if mapping(snapshot.binding['sources']).get(text(source['uri'])) != text(source['sha256']):
            raise ValueError('source CDL preservation is outside the snapshot binding')
        declarations = {text(top['name']): top for top in _rows(payload['tops'])}
        if len(names) != len(declarations) or set(names) != set(declarations):
            raise ValueError('current subcircuits differ from the preserved source declarations')

    lines: list[str] = []
    if doc_globals:
        lines.append(' '.join(('.GLOBAL', *doc_globals)))
    for i, cell in enumerate(cells):
        path = f'/current/cells/{i}'
        with at(path):
            cell_globals = tuple(_name(g) for g in _rows(cell['globals']))
            if dialect_spec.is_legacy and cell_globals:
                raise ValueError('global declarations are outside toy literal CDL')
            if sorted(cell_globals) != sorted(doc_globals):
                raise ValueError('cell global nets disagree with preserved source globals')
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
            lines.append(_device(row, models, dialect_spec, f'{path}/devices/{j}'))
        lines.append('.ENDS ' + name)
    return ('\n'.join(lines) + '\n').encode('utf-8')
