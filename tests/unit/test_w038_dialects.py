"""W038 unit tests: generic dialects, sub-nm rational DBU, honesty invariants, and schema boundaries."""
from __future__ import annotations

from fractions import Fraction
import json
import struct
import pytest

from layauto_v2.domain.codec import FrozenMap, freeze_map
from layauto_v2.domain.evidence import SourceFile
from layauto_v2.domain.geometry import Rect, UnitBinding
from layauto_v2.domain.profile_dialects import (
    CdlLiteralError,
    HonestyError,
    parse_cdl_literal,
    reconstruct_cdl_logical_tokens,
    resolve_cdl_dialect,
    resolve_gds_capability,
    resolve_query_dialect,
    validate_evidence_honesty,
)
from layauto_v2.domain.results import InputError
from layauto_v2.domain.tech_roles import exact_nm, nonnegative_nm, positive_tick, resolve_tech_roles
from layauto_v2.domain.validation_result import EXTERNAL_CHECKS
from layauto_v2.importers.calibre import parse_query
from layauto_v2.importers.cdl import parse_cdl
from layauto_v2.importers.gds import parse_gds
from layauto_v2.state.local_connectivity import encloses_connector
from layauto_v2.tech.schema import SchemaError, validate_payload, validate_tech_payload


def _rat(num: int, den: int = 1) -> dict[str, str]:
    return {'numerator': str(num), 'denominator': str(den)}


def _gds_real8(value: Fraction) -> bytes:
    """Encode a positive exact Fraction into IBM GDSII 8-byte excess-64 base-16 floating point."""
    assert value > 0
    exp = 0
    scaled = value
    while scaled >= 1:
        scaled /= 16
        exp += 1
    while scaled < Fraction(1, 16):
        scaled *= 16
        exp -= 1
    mantissa = round(scaled * (1 << 56))
    if mantissa == (1 << 56):
        mantissa //= 16
        exp += 1
    header = (exp + 64) & 0x7F
    return bytes([header]) + mantissa.to_bytes(7, 'big')


def _gds_rec(record_type: int, data_type: int, payload: bytes = b'') -> bytes:
    length = 4 + len(payload)
    return struct.pack('>HBB', length, record_type, data_type) + payload


def _gds_str(record_type: int, text_value: str) -> bytes:
    raw = text_value.encode('ascii')
    if len(raw) % 2 == 1:
        raw += b'\x00'
    return _gds_rec(record_type, 0x06, raw)


def _gds_xy(points: list[tuple[int, int]]) -> bytes:
    payload = b''.join(struct.pack('>ii', x, y) for x, y in points)
    return _gds_rec(0x10, 0x03, payload)


def _gds_rect_boundary(layer: int, datatype: int, x0: int, y0: int, x1: int, y1: int) -> bytes:
    pts = [(x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0)]
    return b''.join([
        _gds_rec(0x08, 0x00),
        _gds_rec(0x0D, 0x02, struct.pack('>h', layer)),
        _gds_rec(0x0E, 0x02, struct.pack('>h', datatype)),
        _gds_xy(pts),
        _gds_rec(0x11, 0x00),
    ])


def _gds_poly_boundary(layer: int, datatype: int, pts: list[tuple[int, int]]) -> bytes:
    return b''.join([
        _gds_rec(0x08, 0x00),
        _gds_rec(0x0D, 0x02, struct.pack('>h', layer)),
        _gds_rec(0x0E, 0x02, struct.pack('>h', datatype)),
        _gds_xy(pts),
        _gds_rec(0x11, 0x00),
    ])


def _gds_text(layer: int, texttype: int, x: int, y: int, label: str) -> bytes:
    return b''.join([
        _gds_rec(0x0C, 0x00),
        _gds_rec(0x0D, 0x02, struct.pack('>h', layer)),
        _gds_rec(0x16, 0x02, struct.pack('>h', texttype)),
        _gds_xy([(x, y)]),
        _gds_str(0x19, label),
        _gds_rec(0x11, 0x00),
    ])


def _build_gds(
    elements: list[bytes],
    *,
    version: int = 600,
    top: str = 'CELL_A',
    user_per_dbu: Fraction = Fraction(1, 4000),
    metres_per_dbu: Fraction = Fraction(1, 4_000_000_000),
) -> bytes:
    ts = struct.pack('>12h', 2026, 1, 1, 0, 0, 0, 2026, 1, 1, 0, 0, 0)
    return b''.join([
        _gds_rec(0x00, 0x02, struct.pack('>h', version)),
        _gds_rec(0x01, 0x02, ts),
        _gds_str(0x02, 'LIB'),
        _gds_rec(0x03, 0x05, _gds_real8(user_per_dbu) + _gds_real8(metres_per_dbu)),
        _gds_rec(0x05, 0x02, ts),
        _gds_str(0x06, top),
        *elements,
        _gds_rec(0x07, 0x00),
        _gds_rec(0x04, 0x00),
    ])


def _generic_formats_payload(
    *,
    text_policy: str = 'reject',
    nonrect_policy: str = 'reject',
    unknown_policy: str = 'reject',
    passthrough_keys: list[dict[str, object]] | None = None,
) -> FrozenMap:
    return freeze_map({
        'schema_version': 'layauto-tech-owner/1',
        'owner': 'formats',
        'id': 'generic_formats/1',
        'unit_scale_contract': {
            'id': 'gds_real8_exact_rational/1',
            'nominal_tick_m': _rat(1, 4_000_000_000),
            'nominal_user_unit_m': _rat(1, 1_000_000),
            'canonical_tick_nm': _rat(1, 4),
            'gds_units_first_nominal': _rat(1, 4000),
            'encoding': 'ibm_real8',
            'equivalence': 'nearest_real8_ulp_half',
            'geometry_quantization': 'forbidden',
            'source_tick_policy': 'preserve_exact',
            'output_xy_range': 'int32',
            'output_nominal_selection': 'contract_nominal',
            'nominal_source': 'formats.json#/unit_scale_contract',
        },
        'geometry_capability': {
            'id': 'layauto_gds_flat_boundary/1',
            'allowed_versions': [5, 6, 7, 600],
            'output_version': 'preserve_source',
            'supported_elements': ['BOUNDARY', 'TEXT'] if text_policy == 'passthrough_readonly' else ['BOUNDARY'],
            'text_policy': text_policy,
            'nonrectangle_policy': nonrect_policy,
            'unknown_stream_key_policy': unknown_policy,
            'passthrough_stream_keys': passthrough_keys or [],
            'comparator': 'layauto_gds_flat_boundary/1',
        },
        'cdl_dialect': {
            'id': 'layauto_cdl_dialect/1',
            'case_sensitivity': 'sensitive',
            'directive_case': 'insensitive',
            'identifier_charset': 'standard_spice',
            'device_prefixes': ['M', 'X'],
            'continuation': 'leading_plus',
            'comments': {'full_line_star': True, 'inline_dollar': True, 'pininfo_comment': True},
            'supported_directives': ['.SUBCKT', '.ENDS'],
            'optional_readonly_directives': ['.GLOBAL'],
            'numeric_suffixes': {
                'f': _rat(1, 10**15),
                'p': _rat(1, 10**12),
                'n': _rat(1, 10**9),
                'u': _rat(1, 10**6),
                'm': _rat(1, 10**3),
            },
            'allow_decimal_literals': True,
            'allow_scientific_notation': True,
            'parameter_key_case': 'insensitive',
            'ends_name_policy': 'optional_or_matching',
            'dependency_closure': 'empty_only',
            'semantic_comparator': 'layauto_cdl_semantic/1',
            'models_ref': 'physical.json#/models',
        },
        'limits': {
            'max_records': 10000,
            'max_bytes_per_text_file': 5_000_000,
            'max_json_depth': 48,
        },
    })


def _layer(name: str, role: str, gds_layer: int, datatype: int = 0, **extra: object) -> dict[str, object]:
    row: dict[str, object] = {
        'name': name,
        'role': role,
        'stream_key': {'element': 'BOUNDARY', 'layer': gds_layer, 'datatype': datatype},
        'derived_layer_refs': [],
    }
    if role == 'cut':
        row['effective_geometry_operator'] = 'rectangle_set_difference/1'
    if role in ('contact', 'via', 'body_contact'):
        row['contact_predicate'] = 'cross_layer_contact/1'
    row.update(extra)
    return row


def _generic_drawn_payload() -> FrozenMap:
    return freeze_map({
        'schema_version': 'layauto-tech-owner/1',
        'owner': 'drawn',
        'id': 'generic_drawn/1',
        'layers': [
            _layer('PRBOUND', 'boundary', 100),
            _layer('FIN_S', 'fin', 2),
            _layer('ACT', 'diffusion', 11),
            _layer('GATE', 'gate', 7),
            _layer('GCUT', 'cut', 10, cut_target='GATE'),
            _layer('LISD', 'interconnect', 17),
            _layer('LISDCUT', 'cut', 18, cut_target='LISD'),
            _layer('M1_R', 'interconnect', 21),
            _layer('PWELL', 'body', 1),
            _layer('NWELL', 'body', 3),
            _layer('SDT', 'contact', 88, electrical_connects=['ACT', 'LISD'], enclosure_rule='R05.enclosure'),
            _layer('V0', 'via', 19, electrical_connects=['LISD', 'M1_R'], enclosure_rule='R05.enclosure'),
            _layer('PTAP', 'body_contact', 31, electrical_connects=['PWELL', 'M1_R'], enclosure_rule='R05.enclosure'),
            _layer('NTAP', 'body_contact', 32, electrical_connects=['NWELL', 'M1_R'], enclosure_rule='R05.enclosure'),
            _layer('MARK', 'marker', 251),
        ],
    })


# ---------------------------------------------------------------------------
# 1. Exact rational sub-nm DBU & UnitBinding
# ---------------------------------------------------------------------------

def test_sub_nm_exact_rational_unit_binding_and_enclosure() -> None:
    assert positive_tick(1) == 1 and type(positive_tick(1)) is int
    assert positive_tick(freeze_map(_rat(1, 4))) == Fraction(1, 4)
    assert exact_nm(freeze_map(_rat(13, 2))) == Fraction(13, 2)
    assert nonnegative_nm(0) == 0
    with pytest.raises(ValueError):
        positive_tick(0)
    with pytest.raises(ValueError):
        nonnegative_nm(Fraction(-1, 4))

    formats = _generic_formats_payload()
    tech = freeze_map({'formats': formats, 'drawn': _generic_drawn_payload()})
    gds_src = SourceFile('subnm.gds', _build_gds([_gds_rect_boundary(100, 0, 0, 0, 864, 1080)]))
    parsed = parse_gds(gds_src, tech)
    binding = UnitBinding(formats['unit_scale_contract'], parsed['units'], gds_src.ref())
    assert binding.canonical_tick_nm == Fraction(1, 4)
    assert type(binding.canonical_tick_nm) is Fraction
    assert binding.canonical_to_nm(41) == Fraction(41, 4)
    assert binding.canonical_to_nm(26) == Fraction(13, 2)

    # 1.5 nm enclosure at 0.25 nm tick = 6 ticks exact
    margin = Fraction(3, 2) / binding.canonical_tick_nm
    assert margin == Fraction(6, 1)
    assert encloses_connector((Rect(0, 0, 100, 100),), Rect(6, 6, 94, 94), margin) is True
    assert encloses_connector((Rect(0, 0, 100, 100),), Rect(5, 6, 94, 94), margin) is False


# ---------------------------------------------------------------------------
# 2. GDS capability policies: versions, TEXT, non-rectangles, unknown stream keys
# ---------------------------------------------------------------------------

def test_gds_generic_capability_policies() -> None:
    drawn = _generic_drawn_payload()
    l_shape = [(0, 0), (40, 0), (40, 20), (20, 20), (20, 40), (0, 40), (0, 0)]

    # 2a. Default policies reject TEXT, non-rect, unknown stream key, disallowed version
    tech_strict = freeze_map({'formats': _generic_formats_payload(), 'drawn': drawn})
    gds_v3 = SourceFile('v3.gds', _build_gds([_gds_rect_boundary(100, 0, 0, 0, 40, 40)], version=3))
    with pytest.raises(InputError) as exc_v3:
        parse_gds(gds_v3, tech_strict)
    assert exc_v3.value.issue.code == 'UnsupportedGdsVersion'

    gds_text = SourceFile('t.gds', _build_gds([
        _gds_rect_boundary(100, 0, 0, 0, 40, 40),
        _gds_text(21, 0, 10, 10, 'in_a'),
    ]))
    with pytest.raises(InputError) as exc_text:
        parse_gds(gds_text, tech_strict)
    assert exc_text.value.issue.code == 'UnsupportedGdsElement:TEXT'

    gds_nonrect_marker = SourceFile('nr.gds', _build_gds([
        _gds_rect_boundary(100, 0, 0, 0, 100, 100),
        _gds_poly_boundary(251, 0, l_shape),
    ]))
    with pytest.raises(InputError) as exc_nr:
        parse_gds(gds_nonrect_marker, tech_strict)
    assert exc_nr.value.issue.code == 'UnsupportedNonrectangle'

    # 2b. Opt-in passthrough_readonly for TEXT + non-conductor non-rect + whitelisted unknown stream key
    formats_open = _generic_formats_payload(
        text_policy='passthrough_readonly',
        nonrect_policy='passthrough_readonly_nonconductor',
        unknown_policy='passthrough_readonly',
        passthrough_keys=[{'element': 'BOUNDARY', 'layer': 250, 'datatype': 9}],
    )
    cap_open = resolve_gds_capability(formats_open)
    assert cap_open.text_policy == 'passthrough_readonly'
    tech_open = freeze_map({'formats': formats_open, 'drawn': drawn})
    gds_open = SourceFile('open.gds', _build_gds([
        _gds_rect_boundary(100, 0, 0, 0, 100, 100),
        _gds_text(21, 0, 10, 10, 'in_a'),
        _gds_poly_boundary(251, 0, l_shape),
        _gds_rect_boundary(250, 9, 4, 4, 20, 20),
    ], version=600))
    parsed = parse_gds(gds_open, tech_open)
    assert parsed['stream_version'] == 600
    assert len(parsed['elements']) == 1
    assert len(parsed['passthrough_records']) == 3
    kinds = {rec['element'] for rec in parsed['passthrough_records']}
    assert kinds == {'TEXT', 'BOUNDARY'}

    # 2c. Even with nonrect_policy='passthrough_readonly_nonconductor', conductor non-rect is STILL rejected!
    gds_nonrect_metal = SourceFile('bad_m1.gds', _build_gds([
        _gds_rect_boundary(100, 0, 0, 0, 100, 100),
        _gds_poly_boundary(21, 0, l_shape),
    ]))
    with pytest.raises(InputError) as exc_metal:
        parse_gds(gds_nonrect_metal, tech_open)
    assert exc_metal.value.issue.code == 'UnsupportedNonrectangle'

    # 2d. Non-whitelisted unknown stream key is STILL rejected
    gds_unknown_unlisted = SourceFile('bad_unk.gds', _build_gds([
        _gds_rect_boundary(100, 0, 0, 0, 100, 100),
        _gds_rect_boundary(250, 8, 4, 4, 20, 20),
    ]))
    with pytest.raises(InputError) as exc_unk:
        parse_gds(gds_unknown_unlisted, tech_open)
    assert exc_unk.value.issue.code == 'UnknownStreamKey'


# ---------------------------------------------------------------------------
# 3. Generic CDL dialect: +, $, .GLOBAL, X prefix, insensitive, defaults, exact decimal/sci
# ---------------------------------------------------------------------------

def test_cdl_generic_dialect_parsing_and_negatives() -> None:
    formats = _generic_formats_payload()
    dialect = resolve_cdl_dialect(formats)
    models = {
        'nmos_rvt': {
            'terminal_order': ['S', 'G', 'D', 'B'],
            'parameter_axes': {
                'nfin': 'fins_per_finger',
                'l': 'channel_length',
                'w': 'fin_width',
                'nf': 'finger_count',
                'm': 'multiplicity',
                'sa': 'stress_metric',
                'as': 'area_metric',
                'flavor': 'threshold_token',
            },
            'required_parameters': ['nfin', 'l', 'w'],
            'optional_parameters': ['nf', 'm', 'sa', 'as', 'flavor'],
            'default_parameters': {'nf': '1', 'm': '1', 'flavor': 'rvt'},
            'allowed_tokens': {'flavor': ['rvt', 'lvt']},
        },
    }
    tech = freeze_map({'formats': formats, 'physical': {'models': models}})

    # Exact literal checks (no float)
    val_u, unit_u = parse_cdl_literal('channel_length', '0.02u', dialect)
    assert val_u == Fraction(2, 100_000_000) and unit_u == 'metres'
    val_sci, unit_sci = parse_cdl_literal('channel_length', '1.5e-8', dialect)
    assert val_sci == Fraction(3, 200_000_000) and unit_sci == 'metres'
    val_area, unit_area = parse_cdl_literal('area_metric', '0', dialect)
    assert val_area == Fraction(0) and unit_area == 'square_metres'
    val_tok, unit_tok = parse_cdl_literal('threshold_token', 'rvt', dialect, ('rvt', 'lvt'))
    assert val_tok == 'rvt' and unit_tok == 'token'

    with pytest.raises(CdlLiteralError) as exc_expr:
        parse_cdl_literal('channel_length', '{20n}', dialect)
    assert exc_expr.value.code == 'UnsupportedCdlExpression'

    with pytest.raises(CdlLiteralError) as exc_suf:
        parse_cdl_literal('channel_length', '20q', dialect)
    assert exc_suf.value.code == 'InvalidCdlValue'

    with pytest.raises(CdlLiteralError) as exc_zero_len:
        parse_cdl_literal('channel_length', '0', dialect)
    assert exc_zero_len.value.code == 'InvalidCdlValue'

    with pytest.raises(CdlLiteralError) as exc_tok:
        parse_cdl_literal('threshold_token', 'hvt', dialect, ('rvt', 'lvt'))
    assert exc_tok.value.code == 'InvalidCdlValue'

    cdl_text = (
        '* Generic CDL test\n'
        '.global VDD VSS $ power rails\n'
        '.subckt INV_X1 in_a out_y VSS VDD\n'
        '*.PININFO in_a:I out_y:O VSS:B VDD:B\n'
        'XM_N0 VSS in_a out_y VSS nmos_rvt\n'
        '+ NFIN=3 L=0.02u W=6.5n $ continuation 1\n'
        '+ sa=2.7e-8 as=0 $ continuation 2\n'
        '.ends\n'
    )
    source = SourceFile('cell.cdl', cdl_text.encode('utf-8'))
    parsed = parse_cdl(source, tech)
    assert parsed['globals'] == ('VDD', 'VSS')
    cell = parsed['tops'][0]
    assert cell['name'] == 'INV_X1'
    dev = cell['devices'][0]
    assert dev['name'] == 'XM_N0'
    assert dev['lines'] == (5, 6, 7)
    assert dev['terminal_order'] == ('S', 'G', 'D', 'B')
    assert dev['terminals'] == ('VSS', 'in_a', 'out_y', 'VSS')
    params = dev['parameters']
    assert params['nfin']['exact'] == Fraction(3)
    assert params['nfin']['source']['line'] == 6
    assert params['l']['exact'] == Fraction(2, 100_000_000)
    assert params['w']['exact'] == Fraction(13, 2_000_000_000)
    assert params['as']['exact'] == Fraction(0)
    assert params['nf']['source']['origin'] == 'model_default'
    assert params['m']['source']['origin'] == 'model_default'
    assert params['flavor']['exact'] == 'rvt' and params['flavor']['source']['origin'] == 'model_default'

    # Logical token reconstruction across continuation lines
    raw_lines = tuple(cdl_text.splitlines())
    tokens = reconstruct_cdl_logical_tokens(raw_lines, (5, 6, 7), dialect)
    assert tokens == ['XM_N0', 'VSS', 'in_a', 'out_y', 'VSS', 'nmos_rvt',
                      'NFIN=3', 'L=0.02u', 'W=6.5n', 'sa=2.7e-8', 'as=0']

    # Orphan leading continuation fails
    bad_cont = SourceFile('bad.cdl', b'+ NFIN=3\n.SUBCKT A x\n.ENDS A\n')
    with pytest.raises(InputError) as exc_cont:
        parse_cdl(bad_cont, tech)
    assert exc_cont.value.issue.code == 'InvalidCdlStructure'


# ---------------------------------------------------------------------------
# 4. Generic Query dialect: x y axis order, precision=4000, CRLF + blank lines
# ---------------------------------------------------------------------------

def test_query_generic_dialect_xy_precision_and_blank_lines() -> None:
    dialect_raw = {
        'schema_version': 'layauto-calibre-query-dialect/1',
        'id': 'real_like_query/1',
        'classification': 'tool_captured',
        'tool_version': 'v2024.1',
        'production_verified': False,
        'encoding': {
            'charset': 'ascii',
            'line_endings': 'crlf_or_lf',
            'allow_blank_lines': True,
            'allow_leading_trailing_whitespace': False,
        },
        'xref': {
            'format_version': 1,
            'header_prefix': '# SVDB:',
            'layout_system': 'GDSII',
            'source_system': 'SPICE',
            'generator_line_prefix': '# SVDB: Generated by Calibre LVS',
            'end_of_header': '# SVDB: End of header.',
            'net_summary_prefix': '%',
            'identifier_charset': 'standard_spice',
        },
        'net_names': {
            'command_token': 'Net_Names',
            'opener_precision_mode': 'match_geometry_precision',
            'section_header': 'Nets:',
            'terminator': 'END OF RESPONSE',
        },
        'response': {
            'device_command_token': 'Device_Info',
            'net_command_token': 'Net_Shapes',
            'request_device_intent': 'DEVICE INFO',
            'request_net_intent': 'NET SHAPES',
            'info_header': 'Info:',
            'device_metadata_lines': 2,
            'net_metadata_lines': 1,
            'section_tuple': ['1', '1', '0'],
            'geometry_token': 'p',
            'vertex_count': 4,
            'terminator': 'END OF RESPONSE',
        },
        'geometry': {
            'raw_axis_order': ['x', 'y'],
            'precision': 4000,
            'raw_unit': 'micrometres / precision',
            'metres_per_unit': _rat(1, 1_000_000),
            'raw_tick_nm': _rat(1, 4),
            'rectangle_proof': 'four_distinct_orthogonal_corners',
            'quality': 'exact',
        },
    }
    dialect_doc = freeze_map(dialect_raw)
    validate_payload(dialect_doc, 'dialect')
    spec = resolve_query_dialect(dialect_doc)
    assert spec.net_names_expected_opener == 'Net_Names 4000'

    ixref_src = SourceFile('ixref.txt', (
        '# SVDB: Instance Cross Reference (ixf) (File format 1)\r\n'
        '# SVDB: Layout Primary CELL_A\r\n'
        '# SVDB: Source Primary CELL_A\r\n'
        '# SVDB: Layout system: GDSII\r\n'
        '# SVDB: Source system: SPICE\r\n'
        '# SVDB: Generated by Calibre LVS v2024.1\r\n'
        '# SVDB: End of header.\r\n'
        '\r\n'
        'CELL_A 1 CELL_A 1\r\n'
        '0 Q1 0 XM_N0\r\n'
    ).encode('ascii'))
    nxref_src = SourceFile('nxref.txt', (
        '# SVDB: Net Cross Reference (nxf) (File format 1)\r\n'
        '# SVDB: Layout Primary CELL_A\r\n'
        '# SVDB: Source Primary CELL_A\r\n'
        '# SVDB: Layout system: GDSII\r\n'
        '# SVDB: Source system: SPICE\r\n'
        '# SVDB: Generated by Calibre LVS v2024.1\r\n'
        '# SVDB: End of header.\r\n'
        '\r\n'
        '% CELL_A 1 CELL_A 1\r\n'
        '0 n_a 0 in_a\r\n'
    ).encode('ascii'))
    net_names_src = SourceFile('net_names.txt', (
        'Net_Names 4000\r\n'
        'Nets:\r\n'
        '0 0 1 May 07 03:00:00 2026\r\n'
        '\r\n'
        'n_a\r\n'
        'END OF RESPONSE\r\n'
    ).encode('ascii'))
    dev_resp_src = SourceFile('dev.txt', (
        'Device_Info 4000\r\n'
        'Info:\r\n'
        '0 0 2 May 07 03:00:00 2026\r\n'
        '0\r\n'
        'N_CH\r\n'
        '1 1 0 May 07 03:00:00 2026\r\n'
        'p 1 4\r\n'
        '80 120\r\n'
        '160 120\r\n'
        '160 240\r\n'
        '80 240\r\n'
        'END OF RESPONSE\r\n'
    ).encode('ascii'))
    net_resp_src = SourceFile('net.txt', (
        'Net_Shapes 4000\r\n'
        'Info:\r\n'
        '0 0 1 May 07 03:00:00 2026\r\n'
        'M1_R_NET\r\n'
        '1 1 0 May 07 03:00:00 2026\r\n'
        'p 1 4\r\n'
        '40 100\r\n'
        '120 100\r\n'
        '120 200\r\n'
        '40 200\r\n'
        'END OF RESPONSE\r\n'
    ).encode('ascii'))
    req_doc = {
        'schema_version': 'layauto-query-requests/1',
        'source': 'unit test request manifest',
        'requests': [
            {'capability': 'device_regions', 'path': 'dev.txt', 'object': 'Q1',
             'command_intent': 'DEVICE INFO', 'record_ids': ['D0']},
            {'capability': 'net_regions', 'path': 'net.txt', 'object': 'n_a',
             'command_intent': 'NET SHAPES', 'record_ids': ['R00']},
        ],
    }
    derived_doc = {
        'schema_version': 'layauto-tech-owner/1',
        'owner': 'derived',
        'id': 'drv/1',
        'derived_registry': [
            {'id': 'M1_R_NET', 'source': 'real_like_query/1', 'target_layer': 'M1_R',
             'trim_operator': 'identity', 'carries': ['net_id'],
             'quality': 'exact', 'accepted_geometry_kinds': ['rectangle']},
            {'id': 'N_CH', 'source': 'real_like_query/1', 'target_layer': 'ACT',
             'trim_operator': 'channel', 'carries': ['device_id'],
             'quality': 'exact', 'accepted_geometry_kinds': ['rectangle']},
        ],
    }
    header = freeze_map({
        'schema_version': 'layauto-query-header/1',
        'header_id': 'hdr/1',
        'query_run_id': 'qrun/1',
        'mode': 'dummy_fixture',
        'classification': 'tool_captured',
        'assurance': 'lvs_matched',
        'hierarchy_mode': 'flat',
        'top_identities': {'layout': 'CELL_A', 'source': 'CELL_A'},
        'query_dialect_version': 'real_like_query/1',
        'parser_contract_version': 'layauto-query-normalized/1',
        'query_unit': {
            'name': 'micrometres/precision',
            'geometry_precision': 4000,
            'axis_order': ['x', 'y'],
            'metres_per_unit': _rat(1, 1_000_000),
            'quality': 'exact',
        },
        'raw': [
            {'uri': 'ixref.txt', 'sha256': ixref_src.sha256, 'capability': 'instance_xref'},
            {'uri': 'nxref.txt', 'sha256': nxref_src.sha256, 'capability': 'net_xref'},
            {'uri': 'net_names.txt', 'sha256': net_names_src.sha256, 'capability': 'net_xref'},
            {'uri': 'dev.txt', 'sha256': dev_resp_src.sha256, 'capability': 'device_regions'},
            {'uri': 'net.txt', 'sha256': net_resp_src.sha256, 'capability': 'net_regions'},
        ],
    })
    tech = freeze_map({
        'formats': _generic_formats_payload(),
        'derived': derived_doc,
    })
    result = parse_query(
        (ixref_src, nxref_src, net_names_src, dev_resp_src, net_resp_src),
        header,
        SourceFile('requests.json', json.dumps(req_doc).encode('utf-8')),
        SourceFile('dialect.json', json.dumps(dialect_raw).encode('utf-8')),
        tech,
        derived_source=SourceFile('derived.json', json.dumps(derived_doc).encode('utf-8')),
    )
    # x y axis order: [40, 100, 120, 200] ticks * 0.25 nm = [10, 25, 30, 50] nm
    net_reg = result['net_regions']['records'][0]
    assert net_reg['bbox_nm'] == freeze_map({
        'x_min': _rat(10, 1), 'y_min': _rat(25, 1),
        'x_max': _rat(30, 1), 'y_max': _rat(50, 1),
    })
    # Blank line at physical line 4 in net_names.txt -> 'n_a' is on physical line 5!
    net_sources = result['net_xref']['records'][0]['field_sources']['lvs_name']['sources']
    assert any(src['path'] == 'net_names.txt' and src['line_1based'] == 5 for src in net_sources)


# ---------------------------------------------------------------------------
# 5. Evidence honesty invariants (D4 unified dummy_fixture mode)
# ---------------------------------------------------------------------------

def test_evidence_honesty_matrix() -> None:
    site = freeze_map({'mode': 'dummy_fixture'})
    synth_tech = freeze_map({'classification': 'synthetic', 'production_technology': None})
    synth_hdr = freeze_map({
        'mode': 'dummy_fixture', 'classification': 'synthetic', 'assurance': 'synthetic',
        'hierarchy_mode': 'flat', 'header_id': 'h1', 'query_run_id': 'q1',
        'tool': {'executed': False, 'name': None, 'version': None},
        'query_database_id': None, 'query_database_absence_reason': 'synthetic',
        'lvs_completion_status': 'not_run', 'lvs_match_status': 'not_run',
    })
    synth_lim = freeze_map({
        'classification': 'synthetic', 'tool_captured': False,
        'real_tool_executed': False, 'no_product_acceptance_claim': True,
    })
    synth_body = freeze_map({
        'classification': 'synthetic', 'read_only': True, 'exported': False,
        'lvs_status': 'not_run', 'production_matched_body_evidence': False,
    })
    validate_evidence_honesty(site=site, tech_bundle=synth_tech, header=synth_hdr,
                              limitations=synth_lim, body=synth_body)

    # Valid tool_captured + lvs_matched
    tc_tech = freeze_map({'classification': 'tool_captured', 'production_technology': 'asap7_capture'})
    tc_hdr = freeze_map({
        'mode': 'dummy_fixture', 'classification': 'tool_captured', 'assurance': 'lvs_matched',
        'hierarchy_mode': 'flat', 'header_id': 'h2', 'query_run_id': 'q2',
        'tool': {'executed': True, 'name': 'Calibre', 'version': '2024.1'},
        'query_database_id': 'svdb://run-42', 'query_database_absence_reason': None,
        'lvs_completion_status': 'completed', 'lvs_match_status': 'matched',
    })
    tc_lim = freeze_map({
        'classification': 'tool_captured', 'tool_captured': True,
        'real_tool_executed': True, 'no_product_acceptance_claim': True,
    })
    tc_body = freeze_map({
        'classification': 'tool_captured', 'read_only': True, 'exported': False,
        'lvs_status': 'matched', 'production_matched_body_evidence': True,
    })
    validate_evidence_honesty(site=site, tech_bundle=tc_tech, header=tc_hdr,
                              limitations=tc_lim, body=tc_body)

    # Reject mode != 'dummy_fixture'
    with pytest.raises(HonestyError):
        validate_evidence_honesty(site=freeze_map({'mode': 'calibre'}), tech_bundle=tc_tech, header=tc_hdr)

    # Reject synthetic claiming executed tool
    bad_hdr = freeze_map(dict(synth_hdr, tool={'executed': True, 'name': 'Calibre', 'version': '1'}))
    with pytest.raises(HonestyError):
        validate_evidence_honesty(site=site, tech_bundle=synth_tech, header=bad_hdr)

    # Reject tool_captured lvs_matched missing query_database_id
    bad_tc = freeze_map(dict(tc_hdr, query_database_id=None, query_database_absence_reason='missing'))
    with pytest.raises(HonestyError):
        validate_evidence_honesty(site=site, tech_bundle=tc_tech, header=bad_tc)

    # Reject bound_unverified claiming production_matched_body_evidence=True
    unv_hdr = freeze_map(dict(tc_hdr, assurance='bound_unverified', lvs_match_status='unknown'))
    with pytest.raises(HonestyError):
        validate_evidence_honesty(site=site, tech_bundle=tc_tech, header=unv_hdr, body=tc_body)

    # Reject limitations claiming product acceptance
    bad_lim = freeze_map(dict(tc_lim, no_product_acceptance_claim=False))
    with pytest.raises(HonestyError):
        validate_evidence_honesty(site=site, tech_bundle=tc_tech, header=tc_hdr, limitations=bad_lim)


# ---------------------------------------------------------------------------
# 6. TechRoleMap & Schema cross-checks (multi-cut, invalid targets, validation policy)
# ---------------------------------------------------------------------------

def test_tech_roles_and_validation_policy_schema_guards() -> None:
    roles = resolve_tech_roles(_generic_drawn_payload())
    assert roles.frame_layer == 'PRBOUND'
    assert roles.cut_layers_for('GATE') == ('GCUT',)
    assert roles.cut_layers_for('LISD') == ('LISDCUT',)
    assert roles.connector_pair('SDT') == ('ACT', 'LISD')
    assert roles.connector_pair('PTAP') == ('PWELL', 'M1_R')

    # Cut target pointing to marker must fail
    bad_cut = freeze_map({
        'layers': [
            _layer('PRBOUND', 'boundary', 1),
            _layer('MARK', 'marker', 2),
            _layer('BAD_CUT', 'cut', 3, cut_target='MARK'),
        ],
    })
    with pytest.raises(ValueError, match='interconnect or gate'):
        resolve_tech_roles(bad_cut)

    # Generic validation policy must require core 5 checks and reject production_acceptance=True
    req_checks = [
        'geometry_readback', 'cdl_semantics', 'json_components',
        'audit_readiness', 'all_mandatory_rules', 'human_report', 'machine_report',
    ]
    def_checks = list(EXTERNAL_CHECKS)
    obligations = [
        {'check_id': cid, 'inputs': ['manifest'], 'expected_proof': 'pass',
         'status': 'required_local', 'original_obligation': 'local'}
        for cid in req_checks
    ] + [
        {'check_id': cid, 'inputs': ['external'], 'expected_proof': 'deferred',
         'status': 'deferred', 'original_obligation': 'external'}
        for cid in def_checks
    ]
    valid_vp = freeze_map({
        'schema_version': 'layauto-validation-policy/1',
        'classification': 'synthetic_self_consistency',
        'fixture_oracle_required': False,
        'required': req_checks,
        'checks': req_checks,
        'deferred': def_checks,
        'deferred_coverage': 'none',
        'deferred_is_pass': False,
        'production_acceptance': False,
        'normal_terminal_disposition': 'requires_review',
        'required_violation_disposition': 'reject',
        'required_execution_error_disposition': 'reject',
        'check_obligations': obligations,
    })
    validate_payload(valid_vp, 'validation_policy')

    # Dropping all_mandatory_rules fails
    bad_vp = freeze_map(dict(valid_vp, required=[
        'geometry_readback', 'cdl_semantics', 'json_components',
        'audit_readiness', 'human_report', 'machine_report',
    ]))
    with pytest.raises(SchemaError):
        validate_payload(bad_vp, 'validation_policy')

    # Inconsistent fixture_oracle_required=True without 'fixture_oracle' in required fails
    bad_vp2 = freeze_map(dict(valid_vp, fixture_oracle_required=True))
    with pytest.raises(SchemaError):
        validate_payload(bad_vp2, 'validation_policy')

    # Mixing w004-tech-owner/2 and layauto-tech-owner/1 fails
    with pytest.raises(SchemaError):
        validate_tech_payload(freeze_map({
            'drawn': {'schema_version': 'w004-tech-owner/2'},
            'derived': {'schema_version': 'layauto-tech-owner/1'},
            'physical': {'schema_version': 'layauto-tech-owner/1'},
            'formats': {'schema_version': 'layauto-tech-owner/1'},
            'coordinate': {'schema_version': 'layauto-tech-owner/1'},
            'rules': {'schema_version': 'layauto-tech-owner/1'},
        }))


def test_review_regressions_cr04_cr05_cr06_cr08() -> None:
    # CR-04: validate_evidence_honesty rejects synthetic tech claiming pdk_declared or production_matched_body_evidence
    site = freeze_map({'mode': 'dummy_fixture'})
    synth_tech = freeze_map({'classification': 'synthetic', 'production_technology': None})
    synth_hdr = freeze_map({
        'mode': 'dummy_fixture', 'classification': 'synthetic', 'assurance': 'synthetic',
        'hierarchy_mode': 'flat', 'header_id': 'h1', 'query_run_id': 'q1',
        'tool': {'executed': False, 'name': None, 'version': None},
        'query_database_id': None, 'query_database_absence_reason': 'synthetic fixture',
        'lvs_completion_status': 'not_run', 'lvs_match_status': 'not_run',
    })
    bad_nom = freeze_map({'formats': {'unit_scale_contract': {'nominal_source': {'kind': 'pdk_declared'}}}})
    with pytest.raises(HonestyError) as e1:
        validate_evidence_honesty(site=site, tech_bundle=synth_tech, header=synth_hdr, tech=bad_nom)
    assert e1.value.code == 'EvidenceStatusConflict'

    bad_cap = freeze_map({'physical': {'capabilities': {'production_matched_body_evidence': True}}})
    with pytest.raises(HonestyError) as e2:
        validate_evidence_honesty(site=site, tech_bundle=synth_tech, header=synth_hdr, tech=bad_cap)
    assert e2.value.code == 'EvidenceStatusConflict'

    bad_rule_src = freeze_map({'rules': {'rules': [{'source': {'classification': 'pdk_declared'}}]}})
    with pytest.raises(HonestyError) as e3:
        validate_evidence_honesty(site=site, tech_bundle=synth_tech, header=synth_hdr, tech=bad_rule_src)
    assert e3.value.code == 'EvidenceStatusConflict'

    # CR-05: _validate_generic_rules rejects rules owner missing core non-spacing evaluators
    incomplete_rules = freeze_map({
        'schema_version': 'layauto-tech-owner/1',
        'rules': [{
            'id': 'R06.spacing', 'scope': 'spacing', 'predicate': 'spacing',
            'relation_basis': 'geometry_only', 'schema_version': 'layauto-rule/1',
            'unit': 'nm', 'parameters': {'min_distance_nm': 18},
            'source': {'classification': 'hand_authored_synthetic', 'version': '1'},
            'exact_evaluator_ref': 'layauto-predicate/raw_spacing/1',
            'target_layer': 'M1_R', 'required_relation_assurance': 'none',
            'missing_context_policy': 'reject_indeterminate', 'required': True,
        }],
        'mandatory_rule_policy': {
            'all_listed_rules_required': True, 'run_before_no_change_closure': True,
            'missing_operator_or_context': 'indeterminate_then_reject',
            'predicate_execution_error': 'error_then_reject',
            'scope': 'whole_cell', 'site_may_disable': False,
        },
    })
    with pytest.raises(SchemaError) as exc_rules:
        validate_payload(incomplete_rules, 'rules')
    assert exc_rules.value.code == 'RuleDeclarationConflict'

    # CR-06: validate_generic_tech_cross_fields rejects bad allowed_tokens axis and bad default_parameters literal
    from layauto_v2.tech._generic_schemas import validate_generic_tech_cross_fields

    def _minimal_generic_tech(*, bad_tok_axis: bool = False, bad_default: bool = False) -> FrozenMap:
        rule_src = {'classification': 'hand_authored_synthetic', 'version': '1'}
        def _r(rid: str, ev: str, params: dict[str, object], rel: str = 'geometry_only',
               ass: str = 'none', **extra: object) -> dict[str, object]:
            d: dict[str, object] = {
                'id': rid, 'scope': rid, 'predicate': rid, 'relation_basis': rel,
                'schema_version': 'layauto-rule/1', 'unit': 'nm', 'parameters': params,
                'source': rule_src, 'exact_evaluator_ref': ev, 'required_relation_assurance': ass,
                'missing_context_policy': 'reject_indeterminate', 'required': True,
            }
            d.update(extra)
            return d
        model_def: dict[str, object] = {
            'terminal_order': ['D', 'G', 'S', 'B'],
            'parameter_axes': {
                'nfin': 'fins_per_finger', 'l': 'channel_length', 'w': 'fin_width',
                'nf': 'finger_count', 'm': 'multiplicity', 'vt': 'threshold_token',
            },
            'required_parameters': ['nfin', 'l', 'w'],
            'optional_parameters': ['nf', 'm', 'vt'],
            'default_parameters': {'nf': 'bad_int' if bad_default else '1', 'm': '1', 'vt': 'rvt'},
            'allowed_tokens': {'l': ['rvt']} if bad_tok_axis else {'vt': ['rvt', 'lvt']},
        }
        ops = {
            'rectangle_set_difference/1': 'diff', 'same_layer_contact/1': 'same',
            'cross_layer_contact/1': 'cross', 'terminal_split/1': 'split',
            'body_context/2': 'body', 'spacing/1': 'space', 'lifecycle/1': 'life',
        }
        return freeze_map({
            'drawn': _generic_drawn_payload(),
            'derived': {'schema_version': 'layauto-tech-owner/1', 'derived_registry': []},
            'formats': _generic_formats_payload(),
            'physical': {
                'schema_version': 'layauto-tech-owner/1',
                'models': {'nmos_gen': model_def},
                'device_extraction_contract': {'body_operator_ref': 'body_context/2'},
                'body_context_profile': {'operator_ref': 'body_context/2', 'types': {'nmos_gen': ['PWELL', 'PTAP']}},
                'operators': ops,
                'required_operator_refs': list(ops),
            },
            'rules': {
                'schema_version': 'layauto-tech-owner/1',
                'rules': [
                    _r('R01', 'layauto-predicate/frame_containment/1', {'margin_nm': 0}),
                    _r('R02', 'layauto-predicate/fin_grid/1', {}, profile_ref='p'),
                    _r('R03', 'layauto-predicate/device_recognition/1', {}, profile_ref='p'),
                    _r('R04', 'layauto-predicate/body_context/1', {'active_enclosure_nm': 15},
                       'same_component', 'exact_local_components_plus_bound_context_association'),
                    _r('R05.enclosure', 'layauto-predicate/connector_enclosure/1', {'enclosure_nm': 1}),
                    _r('R06', 'layauto-predicate/effective_spacing/1', {'min_distance_nm': 18}, target_layer='LISD'),
                    _r('R09', 'layauto-predicate/terminal_graph/1', {'terminal_order': ['D', 'G', 'S', 'B']},
                       'same_component', 'exact_local_components_plus_bound_context_association'),
                    _r('R10', 'layauto-predicate/no_change_lifecycle/1', {'ordered_eco_commit_count': 0}),
                    _r('R11', 'layauto-predicate/annotation_coverage/1',
                       {'unknown_nonconductor_policy': 'preserve_disclose', 'disconnected_label_policy': 'keep_separate_disclose'},
                       'none'),
                ],
            },
        })

    validate_generic_tech_cross_fields(_minimal_generic_tech())
    with pytest.raises(SchemaError) as exc_tok_axis:
        validate_generic_tech_cross_fields(_minimal_generic_tech(bad_tok_axis=True))
    assert exc_tok_axis.value.code == 'ModelDeclarationConflict'
    with pytest.raises(SchemaError) as exc_bad_def:
        validate_generic_tech_cross_fields(_minimal_generic_tech(bad_default=True))
    assert exc_bad_def.value.code == 'ModelDeclarationConflict'

    # CR-08: .GLOBAL after .SUBCKT ... .ENDS propagates identically into top['globals'] and doc['globals']
    late_global_cdl = (
        '.subckt INV_X1 in_a out_y VSS VDD\n'
        'XM_N0 VSS in_a out_y VSS nmos_rvt NFIN=3 L=20n W=6.5n\n'
        '.ends\n'
        '.global VDD VSS\n'
    )
    cdl_tech = freeze_map({
        'formats': _generic_formats_payload(),
        'physical': {
            'models': {
                'nmos_rvt': {
                    'terminal_order': ['S', 'G', 'D', 'B'],
                    'parameter_axes': {
                        'nfin': 'fins_per_finger', 'l': 'channel_length', 'w': 'fin_width',
                        'nf': 'finger_count', 'm': 'multiplicity',
                    },
                    'required_parameters': ['nfin', 'l', 'w'],
                    'optional_parameters': ['nf', 'm'],
                    'default_parameters': {'nf': '1', 'm': '1'},
                },
            },
        },
    })
    parsed_late = parse_cdl(SourceFile('late.cdl', late_global_cdl.encode('utf-8')), cdl_tech)
    assert parsed_late['globals'] == ('VDD', 'VSS')
    assert parsed_late['tops'][0]['globals'] == ('VDD', 'VSS')
    assert len(parsed_late['tops'][0]['field_sources']['globals']) == 2


def test_r3_regressions_cut_cdl_and_gds_passthrough() -> None:
    from layauto_v2.tech._generic_schemas import validate_generic_tech_cross_fields

    # R3-01: cut_target pointing to diffusion or body is rejected by resolve_tech_roles and schema cross-check
    for bad_target in ('ACT', 'PWELL'):
        bad_drawn = freeze_map({
            'layers': [
                _layer('PRBOUND', 'boundary', 1),
                _layer('ACT', 'diffusion', 11),
                _layer('PWELL', 'body', 2),
                _layer('BAD_CUT', 'cut', 99, cut_target=bad_target),
            ],
        })
        with pytest.raises(ValueError, match='interconnect or gate'):
            resolve_tech_roles(bad_drawn)

    # R3-02: case-colliding CDL parameter names under parameter_key_case='insensitive' rejected deterministically
    colliding_model = {
        'terminal_order': ['S', 'G', 'D', 'B'],
        'parameter_axes': {
            'nfin': 'fins_per_finger', 'l': 'channel_length', 'L': 'area_metric',
            'w': 'fin_width', 'nf': 'finger_count', 'm': 'multiplicity',
        },
        'required_parameters': ['nfin', 'l', 'w'],
        'optional_parameters': ['nf', 'm', 'L'],
        'default_parameters': {'nf': '1', 'm': '1'},
    }
    colliding_cdl = (
        '.subckt INV_X1 in_a out_y VSS VDD\n'
        'XM_N0 VSS in_a out_y VSS nmos_col NFIN=3 L=20n W=6.5n\n'
        '.ends\n'
    )
    with pytest.raises(InputError) as exc_col:
        parse_cdl(
            SourceFile('col.cdl', colliding_cdl.encode('utf-8')),
            freeze_map({'formats': _generic_formats_payload(), 'physical': {'models': {'nmos_col': colliding_model}}}),
        )
    assert exc_col.value.issue.code == 'ModelDeclarationConflict'

    # Also rejected at tech bundle cross-owner schema admission
    rule_src = {'classification': 'hand_authored_synthetic', 'version': '1'}
    def _r(rid: str, ev: str, params: dict[str, object], rel: str = 'geometry_only',
           ass: str = 'none', **extra: object) -> dict[str, object]:
        d: dict[str, object] = {
            'id': rid, 'scope': rid, 'predicate': rid, 'relation_basis': rel,
            'schema_version': 'layauto-rule/1', 'unit': 'nm', 'parameters': params,
            'source': rule_src, 'exact_evaluator_ref': ev, 'required_relation_assurance': ass,
            'missing_context_policy': 'reject_indeterminate', 'required': True,
        }
        d.update(extra)
        return d
    ops = {
        'rectangle_set_difference/1': 'diff', 'same_layer_contact/1': 'same',
        'cross_layer_contact/1': 'cross', 'terminal_split/1': 'split',
        'body_context/2': 'body', 'spacing/1': 'space', 'lifecycle/1': 'life',
    }
    with pytest.raises(SchemaError) as exc_col_schema:
        validate_generic_tech_cross_fields(freeze_map({
            'drawn': _generic_drawn_payload(),
            'derived': {'schema_version': 'layauto-tech-owner/1', 'derived_registry': []},
            'formats': _generic_formats_payload(),
            'physical': {
                'schema_version': 'layauto-tech-owner/1',
                'models': {'nmos_col': colliding_model},
                'device_extraction_contract': {'body_operator_ref': 'body_context/2'},
                'body_context_profile': {'operator_ref': 'body_context/2', 'types': {'nmos_col': ['PWELL', 'PTAP']}},
                'operators': ops,
                'required_operator_refs': list(ops),
            },
            'rules': {
                'schema_version': 'layauto-tech-owner/1',
                'rules': [
                    _r('R01', 'layauto-predicate/frame_containment/1', {'margin_nm': 0}),
                    _r('R02', 'layauto-predicate/fin_grid/1', {}, profile_ref='p'),
                    _r('R03', 'layauto-predicate/device_recognition/1', {}, profile_ref='p'),
                    _r('R04', 'layauto-predicate/body_context/1', {'active_enclosure_nm': 15},
                       'same_component', 'exact_local_components_plus_bound_context_association'),
                    _r('R05.enclosure', 'layauto-predicate/connector_enclosure/1', {'enclosure_nm': 1}),
                    _r('R06', 'layauto-predicate/effective_spacing/1', {'min_distance_nm': 18}, target_layer='LISD'),
                    _r('R09', 'layauto-predicate/terminal_graph/1', {'terminal_order': ['D', 'G', 'S', 'B']},
                       'same_component', 'exact_local_components_plus_bound_context_association'),
                    _r('R10', 'layauto-predicate/no_change_lifecycle/1', {'ordered_eco_commit_count': 0}),
                    _r('R11', 'layauto-predicate/annotation_coverage/1',
                       {'unknown_nonconductor_policy': 'preserve_disclose', 'disconnected_label_policy': 'keep_separate_disclose'},
                       'none'),
                ],
            },
        }))
    assert exc_col_schema.value.code == 'ModelDeclarationConflict'

    # R3-03: core parameter placed in optional_parameters without default is rejected at physical schema & parse_cdl
    missing_core_model = {
        'terminal_order': ['S', 'G', 'D', 'B'],
        'parameter_axes': {
            'nfin': 'fins_per_finger', 'l': 'channel_length', 'w': 'fin_width',
            'nf': 'finger_count', 'm': 'multiplicity',
        },
        'required_parameters': ['nfin', 'l', 'w'],
        'optional_parameters': ['nf', 'm'],
        'default_parameters': {'m': '1'},  # nf omitted from both required and defaults!
        'sd_symmetry': False,
    }
    bad_physical = freeze_map({
        'schema_version': 'layauto-tech-owner/1',
        'fin_count_profile': {
            'id': 'static_fin_crossing/1', 'fin_representation': 'explicit_static_fin_plus_active_window',
            'effective_fin_operator': 'id', 'effective_active_operator': 'id',
            'recognized_channel_operator': 'id', 'qualification': 'q', 'count': 'c',
            'finger_count_required': 1, 'multiplicity_required': 1,
            'fin_width_nm': 6, 'fin_pitch_nm': 27, 'fin_lower_edge_offset_nm': 10, 'fin_axis': 'y',
        },
        'models': {'nmos_bad': missing_core_model},
        'device_extraction_contract': {
            'id': 'device_terminal_context/1', 'cardinality': 'one_to_one', 'device_reduction': 'forbidden',
            'layout_instance_names': 'x', 'sd_policy': 'x_left_s_right_d', 'sd_split_axis': 'x_left_s_right_d',
            'body_operator': 'body_context/2', 'gate_operator': 'g',
            'mapping_missing_or_ambiguous': 'typed_fail', 'body_operator_ref': 'body_context/2',
        },
        'body_context_profile': {
            'id': 'readonly_tapcell_context/1', 'operator_ref': 'body_context/2', 'coordinates': 'local',
            'geometry_scope': 'ro', 'source_binding': 'gds', 'types': {'nmos_bad': ['PWELL', 'PTAP']},
            'missing_support': 'r', 'geometry_failure': 'r', 'unique_matches_required': True,
        },
        'operators': ops,
        'capabilities': {
            'no_change': True, 'resize': False, 'production_matched_body_evidence': False,
            'production_abutment': False, 'body_complete_for_profile': True,
        },
        'required_operator_refs': list(ops),
    })
    with pytest.raises(SchemaError) as exc_core_schema:
        validate_payload(bad_physical, 'physical')
    assert exc_core_schema.value.code == 'ModelDeclarationConflict'

    with pytest.raises(InputError) as exc_core_cdl:
        parse_cdl(
            SourceFile('miss.cdl', colliding_cdl.replace('nmos_col', 'nmos_bad').encode('utf-8')),
            freeze_map({'formats': _generic_formats_payload(), 'physical': {'models': {'nmos_bad': missing_core_model}}}),
        )
    assert exc_core_cdl.value.issue.code == 'MissingCdlParameter'

    # R3-04: GDS passthrough validates BOUNDARY polygon validity and TEXT sub-record structure
    formats_pt = _generic_formats_payload(
        text_policy='passthrough_readonly',
        nonrect_policy='passthrough_readonly_nonconductor',
        unknown_policy='passthrough_readonly',
        passthrough_keys=[{'element': 'BOUNDARY', 'layer': 250, 'datatype': 9}],
    )
    tech_pt = freeze_map({'formats': formats_pt, 'drawn': _generic_drawn_payload()})
    frame = _gds_rect_boundary(100, 0, 0, 0, 100, 100)

    # Single-point, unclosed, and zero-area polygons must all be rejected
    for label, bad_pts in (
        ('single_pt', [(10, 10)]),
        ('unclosed', [(0, 0), (40, 0), (40, 20), (0, 20)]),
        ('zero_area', [(0, 0), (40, 0), (20, 0), (0, 0)]),
    ):
        gds_bad_poly = SourceFile(f'{label}.gds', _build_gds([frame, _gds_poly_boundary(251, 0, bad_pts)]))
        with pytest.raises(InputError) as exc_p:
            parse_gds(gds_bad_poly, tech_pt)
        assert exc_p.value.issue.code == 'InvalidGdsPolygon', (label, exc_p.value.issue)

    # Illegal TEXT sub-records: MAG without STRANS, wrong PRESENTATION size, orphan PROPATTR, non-positive MAG
    def _custom_text(body_recs: list[bytes]) -> bytes:
        return b''.join([
            _gds_rec(12, 0),
            _gds_rec(13, 2, struct.pack('>h', 21)),
            _gds_rec(22, 2, struct.pack('>h', 0)),
            *body_recs,
            _gds_rec(17, 0),
        ])

    xy_one = _gds_rec(16, 3, struct.pack('>2i', 10, 10))
    str_ok = _gds_rec(25, 6, b'in_a')
    mag_one = _gds_rec(27, 5, _gds_real8(Fraction(1)))
    mag_zero = _gds_rec(27, 5, bytes(8))
    strans_ok = _gds_rec(26, 1, struct.pack('>H', 0))

    for label, bad_text, expected_code in (
        ('mag_without_strans', _custom_text([mag_one, xy_one, str_ok]), 'InvalidGdsStructure'),
        ('dup_strans', _custom_text([strans_ok, strans_ok, xy_one, str_ok]), 'InvalidGdsStructure'),
        ('bad_presentation_size', _custom_text([_gds_rec(23, 1, b'\x00\x00\x00\x00'), xy_one, str_ok]), 'InvalidGdsRecordType'),
        ('bad_pathtype', _custom_text([_gds_rec(33, 2, struct.pack('>h', 9)), xy_one, str_ok]), 'InvalidGdsRecordType'),
        ('zero_mag', _custom_text([strans_ok, mag_zero, xy_one, str_ok]), 'InvalidGdsRecordType'),
        ('orphan_propattr', _custom_text([xy_one, str_ok, _gds_rec(43, 2, struct.pack('>h', 1))]), 'InvalidGdsStructure'),
        ('orphan_propvalue', _custom_text([xy_one, str_ok, _gds_rec(44, 6, b'val\x00')]), 'InvalidGdsStructure'),
    ):
        gds_bad_txt = SourceFile(f'{label}.gds', _build_gds([frame, bad_text]))
        with pytest.raises(InputError) as exc_t:
            parse_gds(gds_bad_txt, tech_pt)
        assert exc_t.value.issue.code == expected_code, (label, exc_t.value.issue)

    # Valid TEXT with full ordered GDSII optional sub-records + paired PROPATTR/PROPVALUE succeeds
    valid_rich_text = _custom_text([
        _gds_rec(23, 1, struct.pack('>H', 0x0005)),
        _gds_rec(33, 2, struct.pack('>h', 0)),
        _gds_rec(15, 3, struct.pack('>i', 100)),
        strans_ok,
        mag_one,
        _gds_rec(28, 5, _gds_real8(Fraction(90))),
        xy_one,
        str_ok,
        _gds_rec(43, 2, struct.pack('>h', 1)),
        _gds_rec(44, 6, b'pin\x00'),
    ])
    parsed_rich = parse_gds(SourceFile('rich_txt.gds', _build_gds([frame, valid_rich_text])), tech_pt)
    assert len(parsed_rich['passthrough_records']) == 1
    assert parsed_rich['passthrough_records'][0]['text_string'] == 'in_a'


