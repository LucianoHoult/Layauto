"""Data-driven CDL parser supporting toy_literal_cdl/1 and layauto_cdl_dialect/1.

Written from the declared grammar without binary float parsing or implicit defaults.
"""
from __future__ import annotations

import hashlib
import re
from typing import NoReturn

from layauto_v2.domain.codec import FrozenMap, freeze_map
from layauto_v2.domain.evidence import SourceFile
from layauto_v2.domain.profile_dialects import (
    CdlLiteralError, parse_cdl_literal, resolve_cdl_dialect, strip_cdl_inline_comment,
)
from layauto_v2.domain.results import Category, InputError
from ._access import integer, mapping, sequence, string


def parse_cdl(source: SourceFile, tech: FrozenMap) -> FrozenMap:
    """Return all top documents; never compare source/target or admit NF=1."""
    formats = mapping(tech['formats'])
    limits = mapping(formats['limits'])
    try:
        dialect = resolve_cdl_dialect(formats)
    except ValueError as exc:
        raise InputError('unsupported', 'UnsupportedCdlProfile', 'unimplemented CDL profile', source.ref()) from exc
    if len(source.data) > integer(limits['max_bytes_per_text_file']):
        raise InputError('parse', 'TextSizeExceeded', 'CDL text byte limit exceeded', source.ref())
    try:
        text_content = source.data.decode('utf-8')
    except UnicodeDecodeError as exc:
        raise InputError('parse', 'InvalidTextEncoding', 'CDL is not UTF-8', source.ref(byte_offset=exc.start)) from exc
    models = mapping(mapping(tech['physical'])['models'])
    id_re = dialect.identifier_re

    # First pass: read physical lines, check control characters, and group + continuations.
    phys_lines: list[tuple[int, str, int]] = []
    offset = 0
    for line_no, with_ending in enumerate(text_content.splitlines(keepends=True), 1):
        raw_line = with_ending.rstrip('\r\n')
        if any(ord(ch) < 32 and ch != '\t' for ch in raw_line):
            raise InputError('parse', 'InvalidCdlCharacter', 'control character outside CDL whitespace',
                             source.ref(line=line_no, column=1, byte_offset=offset))
        phys_lines.append((line_no, raw_line, offset))
        offset += len(with_ending.encode('utf-8'))

    def fail_at(line_no: int, raw_line: str, line_offset: int, code: str, message: str,
                category: Category = 'parse', column: int = 1) -> NoReturn:
        raise InputError(category, code, message, source.ref(
            line=line_no, column=column,
            byte_offset=line_offset + len(raw_line[:column - 1].encode('utf-8')),
        ))

    def loc_at(line_no: int, raw_line: str, line_offset: int, token: str, column: int) -> dict[str, object]:
        return {
            'uri': source.uri, 'sha256': source.sha256, 'line': line_no, 'column': column,
            'byte_offset': line_offset + len(raw_line[:column - 1].encode('utf-8')), 'lexeme': token,
        }

    # Build logical records: each item is (lines_tuple, tokens_with_meta)
    # where each token meta is (token_str, line_no, raw_line, line_offset, column_1based).
    logical_records: list[tuple[tuple[int, ...], str, int, list[tuple[str, int, str, int, int]]]] = []
    for line_no, raw_line, line_offset in phys_lines:
        cleaned = strip_cdl_inline_comment(raw_line, dialect)
        stripped = cleaned.strip()
        if not stripped:
            continue
        if stripped.startswith('*'):
            if not dialect.full_line_star:
                fail_at(line_no, raw_line, line_offset, 'InvalidCdlStructure', 'star comments disabled in dialect')
            continue
        if stripped.startswith('+'):
            if dialect.continuation == 'unsupported':
                fail_at(line_no, raw_line, line_offset, 'UnsupportedCdlContinuation',
                        'continuation is outside selected dialect', 'unsupported')
            if not logical_records:
                fail_at(line_no, raw_line, line_offset, 'InvalidCdlStructure',
                        'leading continuation without preceding logical record')
            plus_idx = cleaned.index('+')
            rest = cleaned[plus_idx + 1:]
            cont_tokens = [
                (m.group(), line_no, raw_line, line_offset, plus_idx + 2 + m.start())
                for m in re.finditer(r'\S+', rest)
            ]
            prev_lines, prev_raw, prev_off, prev_tokens = logical_records[-1]
            logical_records[-1] = (prev_lines + (line_no,), prev_raw, prev_off, prev_tokens + cont_tokens)
            continue
        tokens = [
            (m.group(), line_no, raw_line, line_offset, m.start() + 1)
            for m in re.finditer(r'\S+', cleaned)
        ]
        logical_records.append(((line_no,), raw_line, line_offset, tokens))

    tops: list[dict[str, object]] = []
    names: set[str] = set()
    global_names: list[str] = []
    global_sources: list[dict[str, object]] = []
    devices: list[dict[str, object]] = []
    device_names: set[str] = set()
    current_name: str | None = None
    current_pins: tuple[str, ...] = ()
    start_line = 0
    top_sources: dict[str, object] = {}
    record_count = 0
    max_records = integer(limits['max_records'])

    for rec_lines, start_raw, start_off, tokens in logical_records:
        record_count += 1
        first_tok, first_line, first_raw, first_off, first_col = tokens[0]
        if record_count > max_records:
            fail_at(first_line, first_raw, first_off, 'RecordLimitExceeded', 'CDL logical record limit exceeded')

        def check_id(tok: str, lno: int, rline: str, loff: int, col: int) -> None:
            if id_re.fullmatch(tok) is None:
                fail_at(lno, rline, loff, 'InvalidCdlIdentifier', f'unsupported identifier {tok!r}', 'unsupported', col)

        directive = first_tok.upper() if dialect.directive_case == 'insensitive' else first_tok
        if directive == '.SUBCKT':
            if current_name is not None or len(tokens) < 2:
                fail_at(first_line, first_raw, first_off, 'InvalidCdlStructure', 'nested or incomplete .SUBCKT')
            current_name = tokens[1][0]
            for tok, lno, rline, loff, col in tokens[1:]:
                check_id(tok, lno, rline, loff, col)
            pin_names = [t[0] for t in tokens[2:]]
            if current_name in names or len(set(pin_names)) != len(pin_names):
                fail_at(first_line, first_raw, first_off, 'DuplicateCdlIdentity', 'duplicate top or ordered pin')
            names.add(current_name)
            current_pins = tuple(pin_names)
            devices, device_names = [], set()
            start_line = first_line
            top_sources = {
                'name': loc_at(tokens[1][1], tokens[1][2], tokens[1][3], tokens[1][0], tokens[1][4]),
                'pins': tuple(loc_at(t[1], t[2], t[3], t[0], t[4]) for t in tokens[2:]),
            }
        elif directive == '.ENDS':
            if current_name is None:
                fail_at(first_line, first_raw, first_off, 'InvalidCdlStructure', '.ENDS must match open .SUBCKT')
            if dialect.ends_name_policy == 'exact_matching':
                if len(tokens) != 2 or tokens[1][0] != current_name:
                    fail_at(first_line, first_raw, first_off, 'InvalidCdlStructure', '.ENDS must match open .SUBCKT')
            else:
                if len(tokens) not in (1, 2) or (len(tokens) == 2 and tokens[1][0] != current_name):
                    fail_at(first_line, first_raw, first_off, 'InvalidCdlStructure', '.ENDS must match open .SUBCKT')
            cell_field_sources: dict[str, object] = dict(top_sources)
            if global_names:
                cell_field_sources['globals'] = tuple(global_sources)
            tops.append({
                'name': current_name, 'pins': current_pins, 'globals': tuple(global_names),
                'devices': devices, 'start_line': start_line, 'end_line': rec_lines[-1],
                'field_sources': cell_field_sources,
            })
            current_name = None
        elif directive == '.GLOBAL' and '.GLOBAL' in dialect.optional_readonly_directives:
            if current_name is not None or len(tokens) < 2:
                fail_at(first_line, first_raw, first_off, 'InvalidCdlStructure', '.GLOBAL must appear at top level with net names')
            for tok, lno, rline, loff, col in tokens[1:]:
                check_id(tok, lno, rline, loff, col)
                if tok in global_names:
                    fail_at(lno, rline, loff, 'DuplicateCdlIdentity', f'duplicate global net {tok}', column=col)
                global_names.append(tok)
                global_sources.append(loc_at(lno, rline, loff, tok, col))
        elif first_tok.startswith('.'):
            upper = first_tok.upper() if dialect.directive_case == 'insensitive' else first_tok
            code = 'UnsupportedDependencyDirective' if upper in ('.INCLUDE', '.LIB') else 'UnsupportedCdlDirective'
            fail_at(first_line, first_raw, first_off, code, f'{first_tok} is outside {dialect.id}', 'unsupported')
        else:
            if current_name is None or not any(first_tok.startswith(p) for p in dialect.device_prefixes) or len(tokens) < 6:
                fail_at(first_line, first_raw, first_off, 'InvalidCdlStructure', 'expected full MOS record inside .SUBCKT')
            for tok, lno, rline, loff, col in tokens[:6]:
                check_id(tok, lno, rline, loff, col)
            if first_tok in device_names:
                fail_at(first_line, first_raw, first_off, 'DuplicateCdlIdentity', f'duplicate device {first_tok}')
            device_names.add(first_tok)
            model_tok, m_line, m_raw, m_off, m_col = tokens[5]
            if model_tok not in models:
                fail_at(m_line, m_raw, m_off, 'UnsupportedCdlModel', f'undeclared model {model_tok}', 'unsupported', m_col)
            model = mapping(models[model_tok])
            terminal_order = tuple(string(role) for role in sequence(model['terminal_order']))
            if len(tokens) < 2 + len(terminal_order):
                fail_at(first_line, first_raw, first_off, 'InvalidCdlStructure', 'incomplete device terminals/model')
            axes = mapping(model['parameter_axes'])
            required_keys = tuple(string(item) for item in sequence(model['required_parameters']))
            optional_keys = tuple(string(item) for item in sequence(model.get('optional_parameters', ())))
            allowed_keys = sorted(set(required_keys) | set(optional_keys))
            if dialect.parameter_key_case == 'insensitive':
                key_lookup: dict[str, str] = {}
                for k in allowed_keys:
                    low = k.lower()
                    if low in key_lookup:
                        fail_at(first_line, first_raw, first_off, 'ModelDeclarationConflict',
                                f'case-colliding model parameters {key_lookup[low]!r} and {k!r}', 'config')
                    key_lookup[low] = k
            else:
                key_lookup = {k: k for k in allowed_keys}
            allowed_tokens_map = mapping(model['allowed_tokens']) if 'allowed_tokens' in model else None
            defaults = mapping(model['default_parameters'])
            parameters: dict[str, object] = {}
            for tok, lno, rline, loff, col in tokens[6:]:
                if tok.count('=') != 1:
                    fail_at(lno, rline, loff, 'InvalidCdlParameter', 'parameter must be NAME=literal', column=col)
                raw_key, lexeme = tok.split('=', 1)
                lookup_key = raw_key.lower() if dialect.parameter_key_case == 'insensitive' else raw_key
                canon_key = key_lookup.get(lookup_key)
                if canon_key is None:
                    fail_at(lno, rline, loff, 'UnsupportedCdlParameter', f'unknown parameter {raw_key}', 'unsupported', col)
                if canon_key in parameters:
                    fail_at(lno, rline, loff, 'DuplicateCdlParameter', f'duplicate parameter {raw_key}', column=col)
                axis = string(axes[canon_key])
                allowed_toks: tuple[str, ...] | None = None
                if allowed_tokens_map is not None and canon_key in allowed_tokens_map:
                    allowed_toks = tuple(string(x) for x in sequence(allowed_tokens_map[canon_key]))
                try:
                    value, unit = parse_cdl_literal(axis, lexeme, dialect, allowed_toks)
                except CdlLiteralError as exc:
                    fail_at(lno, rline, loff, exc.code, str(exc), 'unsupported' if exc.unsupported else 'parse', col)
                parameters[canon_key] = {
                    'lexeme': lexeme, 'exact': value, 'unit': unit,
                    'axis': axis, 'source': loc_at(lno, rline, loff, tok, col),
                }
            for def_key, def_lexeme_raw in defaults.items():
                if def_key in parameters:
                    continue
                def_lexeme = string(def_lexeme_raw)
                axis = string(axes[def_key])
                allowed_toks = None
                if allowed_tokens_map is not None and def_key in allowed_tokens_map:
                    allowed_toks = tuple(string(x) for x in sequence(allowed_tokens_map[def_key]))
                try:
                    value, unit = parse_cdl_literal(axis, def_lexeme, dialect, allowed_toks)
                except CdlLiteralError as exc:
                    fail_at(first_line, first_raw, first_off, exc.code, str(exc), 'unsupported' if exc.unsupported else 'parse', first_col)
                def_loc = loc_at(first_line, first_raw, first_off, f'{def_key}={def_lexeme}', first_col)
                def_loc['origin'] = 'model_default'
                parameters[def_key] = {
                    'lexeme': def_lexeme, 'exact': value, 'unit': unit,
                    'axis': axis, 'source': def_loc,
                }
            if not set(required_keys) <= set(parameters):
                fail_at(first_line, first_raw, first_off, 'MissingCdlParameter', 'record must explicitly provide every model parameter')
            core_axes = {'fins_per_finger', 'finger_count', 'multiplicity', 'channel_length', 'fin_width'}
            present_axes = {string(axes[k]) for k in parameters}
            if not core_axes <= present_axes:
                fail_at(first_line, first_raw, first_off, 'MissingCdlParameter', 'record is missing a required core device parameter')
            field_labels = ('name', *terminal_order, 'model')
            field_sources = {
                label: loc_at(tokens[i][1], tokens[i][2], tokens[i][3], tokens[i][0], tokens[i][4])
                for i, label in enumerate(field_labels)
            }
            dev_entry: dict[str, object] = {
                'name': first_tok, 'model': model_tok,
                'terminals': tuple(t[0] for t in tokens[1:1 + len(terminal_order)]),
                'terminal_order': terminal_order, 'parameters': parameters,
                'line': first_line, 'source': loc_at(first_line, start_raw, start_off, start_raw, 1),
                'field_sources': field_sources,
            }
            if not dialect.is_legacy:
                dev_entry['lines'] = rec_lines
            devices.append(dev_entry)
    if current_name is not None:
        last_line, last_raw, last_off = phys_lines[-1]
        fail_at(last_line, last_raw, last_off, 'MissingCdlTerminator', 'open .SUBCKT missing .ENDS')
    if not tops:
        if phys_lines:
            last_line, last_raw, last_off = phys_lines[-1]
            fail_at(last_line, last_raw, last_off, 'MissingCdlTop', 'no .SUBCKT found')
        raise InputError('parse', 'MissingCdlTop', 'no .SUBCKT found', source.ref(line=1, column=1, byte_offset=0))
    final_globals = tuple(global_names)
    final_global_sources = tuple(global_sources)
    for top_entry in tops:
        top_entry['globals'] = final_globals
        if final_global_sources:
            fs = top_entry['field_sources']
            assert isinstance(fs, dict)
            fs['globals'] = final_global_sources
    return freeze_map({
        'schema_version': 'layauto-cdl-evidence/1', 'dialect': dialect.id,
        'tops': tops, 'globals': final_globals, 'raw_document': source.data,
        'source': {'uri': source.uri, 'sha256': source.sha256},
        'dependency_closure': (), 'preprocess': 'none',
        'empty_closure_sha256': hashlib.sha256(b'[]').hexdigest(),
        'logical_record_count': record_count,
    })
