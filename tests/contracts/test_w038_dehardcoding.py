"""W038 end-to-end de-hardcoding contract tests on a non-W003 generic layauto-*/1 profile.

Exercises Gaps 1-4 simultaneously through the real public pipeline and analysis APIs
without depending on tests/fixtures/w003_m1/ or any fixture_oracle/expected/ files:
- 0.25 nm (1/4 nm) sub-nm exact Fraction DBU (gds_real8_exact_rational/1)
- Zero W003 layer names, model names, or T01..T10 rule IDs
- Dual cut layers (GCUT -> GATE and LISDCUT -> LISD), including isolated dummy gate segment check
- Multi-layer spacing rules (LISD effective, LIG raw, M1_MET raw) and 1.5 nm exact enclosure
- Generic CDL dialect (.GLOBAL, + continuation, $ inline comment, X prefix, insensitive keys,
  optional + default parameters, custom S G D B terminal_order, decimal/scientific literals)
- Generic Query dialect (precision=4000, x y axis order, custom generator prefix)
- GDS TEXT + non-conductor L-shaped marker passthrough_records round-trip & readback guard
- Golden-free Stage 6 (layauto-validation-policy/1, all_mandatory_rules, no expected/ dir)
- Unified mode='dummy_fixture' with both classification='synthetic' and classification='tool_captured'
"""
from __future__ import annotations

from fractions import Fraction
import hashlib
import json
from pathlib import Path
import struct

import pytest

from layauto_v2 import pipeline
from layauto_v2.analysis import AnalysisRequest, analyze_cell
from layauto_v2.domain.publication import FinalizePipelineRequest, InputsReady, RunRequest, Stage2Request, Stage5Request
from layauto_v2.domain.validation_result import EXTERNAL_CHECKS
from layauto_v2.repository import PublicationRepository


def _rat(num: int, den: int = 1) -> dict[str, str]:
    return {'numerator': str(num), 'denominator': str(den)}


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _gds_real8(value: Fraction) -> bytes:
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
    return bytes([(exp + 64) & 0x7F]) + mantissa.to_bytes(7, 'big')


def _gds_rec(record_type: int, data_type: int, payload: bytes = b'') -> bytes:
    return struct.pack('>HBB', 4 + len(payload), record_type, data_type) + payload


def _gds_str(record_type: int, text_value: str) -> bytes:
    raw = text_value.encode('ascii')
    if len(raw) % 2 == 1:
        raw += b'\x00'
    return _gds_rec(record_type, 0x06, raw)


def _gds_xy(points: list[tuple[int, int]]) -> bytes:
    return _gds_rec(0x10, 0x03, b''.join(struct.pack('>ii', x, y) for x, y in points))


def _rect_nm(layer: int, x0: Fraction | int, y0: Fraction | int,
             x1: Fraction | int, y1: Fraction | int, dt: int = 0) -> bytes:
    """Convert exact nm coordinates to 0.25 nm DBU integer ticks (ticks = 4 * nm)."""
    ix0, iy0 = int(Fraction(x0) * 4), int(Fraction(y0) * 4)
    ix1, iy1 = int(Fraction(x1) * 4), int(Fraction(y1) * 4)
    pts = [(ix0, iy0), (ix1, iy0), (ix1, iy1), (ix0, iy1), (ix0, iy0)]
    return b''.join([
        _gds_rec(0x08, 0x00),
        _gds_rec(0x0D, 0x02, struct.pack('>h', layer)),
        _gds_rec(0x0E, 0x02, struct.pack('>h', dt)),
        _gds_xy(pts),
        _gds_rec(0x11, 0x00),
    ])


def _poly_ticks(layer: int, pts: list[tuple[int, int]], dt: int = 0) -> bytes:
    return b''.join([
        _gds_rec(0x08, 0x00),
        _gds_rec(0x0D, 0x02, struct.pack('>h', layer)),
        _gds_rec(0x0E, 0x02, struct.pack('>h', dt)),
        _gds_xy(pts),
        _gds_rec(0x11, 0x00),
    ])


def _text_nm(layer: int, x: Fraction | int, y: Fraction | int, label: str, tt: int = 0) -> bytes:
    ix, iy = int(Fraction(x) * 4), int(Fraction(y) * 4)
    return b''.join([
        _gds_rec(0x0C, 0x00),
        _gds_rec(0x0D, 0x02, struct.pack('>h', layer)),
        _gds_rec(0x16, 0x02, struct.pack('>h', tt)),
        _gds_xy([(ix, iy)]),
        _gds_str(0x19, label),
        _gds_rec(0x11, 0x00),
    ])


def _write_json(path: Path, data: object) -> bytes:
    path.parent.mkdir(parents=True, exist_ok=True)
    raw = (json.dumps(data, indent=2, sort_keys=False) + '\n').encode('utf-8')
    path.write_bytes(raw)
    return raw


def _build_gds_bytes(elements: list[bytes], *, top: str = 'INVx1_GEN', version: int = 600) -> bytes:
    ts = struct.pack('>12h', 2026, 1, 1, 0, 0, 0, 2026, 1, 1, 0, 0, 0)
    return b''.join([
        _gds_rec(0x00, 0x02, struct.pack('>h', version)),
        _gds_rec(0x01, 0x02, ts),
        _gds_str(0x02, 'GEN_LIB'),
        _gds_rec(0x03, 0x05, _gds_real8(Fraction(1, 4000)) + _gds_real8(Fraction(1, 4_000_000_000))),
        _gds_rec(0x05, 0x02, ts),
        _gds_str(0x06, top),
        *elements,
        _gds_rec(0x07, 0x00),
        _gds_rec(0x04, 0x00),
    ])


def _query_poly(layer_name: str, x0: Fraction | int, y0: Fraction | int,
                x1: Fraction | int, y1: Fraction | int) -> str:
    """Format one Calibre query polygon block in x y axis order at precision=4000 (0.25 nm/tick)."""
    ix0, iy0 = int(Fraction(x0) * 4), int(Fraction(y0) * 4)
    ix1, iy1 = int(Fraction(x1) * 4), int(Fraction(y1) * 4)
    return (
        f'{layer_name}\n'
        '1 1 0 May 07 03:00:00 2026\n'
        'p 1 4\n'
        f'{ix0} {iy0}\n'
        f'{ix1} {iy0}\n'
        f'{ix1} {iy1}\n'
        f'{ix0} {iy1}\n'
    )


def _materialize_generic_cell(
    root: Path,
    *,
    classification: str = 'synthetic',
    include_passthrough: bool = False,
    split_dummy_gate: bool = False,
    extra_gds_elements: list[bytes] | None = None,
    lisd_cut_y: tuple[int, int] = (106, 136),
    v0_g_y: tuple[Fraction, Fraction] = (Fraction(231, 2), Fraction(257, 2)),
    sd_split_axis: str = 'x_left_s_right_d',
    export_gds_tick_nm: object | None = None,
    nominal_source_kind: str | None = None,
    all_integer_nm_coords: bool = False,
) -> Path:
    """Create a complete non-W003 generic layauto-*/1 cell package in root."""
    root.mkdir(parents=True, exist_ok=True)
    top = 'INVx1_GEN'
    is_tc = classification == 'tool_captured'
    fin_w = Fraction(6) if all_integer_nm_coords else Fraction(13, 2)
    fin_off = Fraction(10) if all_integer_nm_coords else Fraction(41, 4)

    # 1. GDS geometry (all in 0.25 nm exact DBU)
    elements: list[bytes] = [
        _rect_nm(100, 0, 0, 216, 270),  # PRBOUND
    ]
    for i in range(10):
        y0 = fin_off + 27 * i
        y1 = y0 + fin_w
        elements.append(_rect_nm(2, 16, y0, 200, y1))  # FIN_S
    elements.extend([
        _rect_nm(11, 40, 35, 176, 100),    # ACT_N (fins #1,#2,#3 -> 3 fins)
        _rect_nm(11, 40, 143, 176, 235),   # ACT_P (fins #5,#6,#7,#8 -> 4 fins)
        _rect_nm(7, 98, 10, 118, 260),     # GATE_0 (width 20 nm = 0.02u)
        _rect_nm(10, 90, 10, 126, 22),     # GCUT_BOT
    ])
    if split_dummy_gate:
        # Leave an isolated dummy gate stub at y in [254, 260] nm cut off from active channel by GCUT at [244, 254]!
        elements.append(_rect_nm(10, 90, 244, 126, 254))
    else:
        elements.append(_rect_nm(10, 90, 248, 126, 260))  # GCUT_TOP
    elements.extend([
        _rect_nm(17, 54, 32, 78, 238),     # LISD_S_RAW
        _rect_nm(18, 50, lisd_cut_y[0], 82, lisd_cut_y[1]),  # LISDCUT_MID
        _rect_nm(17, 142, 32, 166, 238),   # LISD_D
        _rect_nm(16, 86, 114, 118, 130),   # LIG_A
        _rect_nm(21, 0, 16, 216, 48),      # M1_VSS
        _rect_nm(21, 0, 222, 216, 254),    # M1_VDD
        _rect_nm(21, 84, 110, 118, 134),   # M1_A
        _rect_nm(21, 140, 80, 172, 190),   # M1_Y
        _rect_nm(88, 58, 56, 74, 86),      # SDT_NS
        _rect_nm(88, 58, 160, 74, 210),    # SDT_PS
        _rect_nm(88, 146, 56, 162, 86),    # SDT_ND
        _rect_nm(88, 146, 160, 162, 210),  # SDT_PD
        _rect_nm(15, 102, 118, 114, 126),  # V_GATE_A
        _rect_nm(19, 60, 34, 72, 46),      # V0_SD_VSS
        _rect_nm(19, 60, 224, 72, 236),    # V0_SD_VDD
        _rect_nm(19, 148, 124, 160, 146),  # V0_SD_Y
        _rect_nm(20, 90, v0_g_y[0], 100, v0_g_y[1]),  # V0_G_A (exact 1.5 nm Y margin on LIG_A!)
        _rect_nm(1, 0, 16, 200, 118),      # PWELL_0
        _rect_nm(3, 0, 126, 200, 254),     # NWELL_0
        _rect_nm(251, 184, 116, 196, 128), # LABEL_AUX rect marker
    ])
    if include_passthrough:
        # Read-only TEXT pin label + L-shaped non-rectangular marker on LABEL_AUX (251/0)
        elements.append(_text_nm(21, 100, 122, 'in_a'))
        l_marker = [(740, 200), (780, 200), (780, 220), (760, 220), (760, 240), (740, 240), (740, 200)]
        elements.append(_poly_ticks(251, l_marker))
    if extra_gds_elements:
        elements.extend(extra_gds_elements)

    gds_bytes = _build_gds_bytes(elements, top=top, version=600)
    (root / 'source.gds').write_bytes(gds_bytes)

    # 2. CDL (generic dialect: .global, +, $, X prefix, custom S G D B order, defaults, decimal/sci)
    w_lit = '6n' if all_integer_nm_coords else '6.5n'
    cdl_text = (
        '* Generic non-W003 inverter for W038 contract test\n'
        '.global VDD VSS $ power rails\n'
        f'.subckt {top} in_a out_y VSS VDD\n'
        '*.PININFO in_a:I out_y:O VSS:B VDD:B\n'
        'XM_N0 VSS in_a out_y VSS nmos_rvt_gen\n'
        f'+ NFIN=3 L=0.02u W={w_lit} sa=2.7e-8 $ NMOS 3-fin\n'
        'XM_P0 VDD in_a out_y VDD pmos_rvt_gen\n'
        f'+ NFIN=4 L=0.02u W={w_lit} sa=2.7e-8 $ PMOS 4-fin\n'
        '.ends\n'
    ).encode('utf-8')
    (root / 'source.cdl').write_bytes(cdl_text)
    (root / 'target.cdl').write_bytes(cdl_text)

    # 3. Tech owners (layauto-tech-owner/1)
    def layer_row(name: str, gds_l: int, role: str, *, tier: str = 'A',
                  derived: list[str] | None = None, **extra: object) -> dict[str, object]:
        row: dict[str, object] = {
            'name': name,
            'stream_key': {'element': 'BOUNDARY', 'layer': gds_l, 'datatype': 0},
            'purpose': 'drawing',
            'tier': tier,
            'role': role,
            'lifecycle': 'frame_static' if role == 'boundary' else 'preserve_drawn',
            'edit_policy': 'fixed_for_this_no_change_capability' if role == 'boundary' else 'no_direct_edit',
            'projection_kind': 'none',
            'derived_layer_refs': derived or [],
        }
        row.update(extra)
        return row

    drawn = {
        'schema_version': 'layauto-tech-owner/1',
        'layers': [
            layer_row('PRBOUND', 100, 'boundary', tier='C1'),
            layer_row('FIN_S', 2, 'fin', tier='C1'),
            layer_row('ACT', 11, 'diffusion'),
            layer_row('GATE', 7, 'gate', derived=['GATE_NET', 'NGATE_CH', 'PGATE_CH']),
            layer_row('GCUT', 10, 'cut', cut_target='GATE', effective_geometry_operator='rectangle_set_difference/1'),
            layer_row('LISD', 17, 'interconnect', derived=['LISD_NET']),
            layer_row('LISDCUT', 18, 'cut', cut_target='LISD', effective_geometry_operator='rectangle_set_difference/1'),
            layer_row('LIG', 16, 'interconnect', derived=['LIG_NET']),
            layer_row('M1_MET', 21, 'interconnect', derived=['M1_NET']),
            layer_row('SDT', 88, 'contact', electrical_connects=['ACT', 'LISD'],
                      contact_predicate='positive_area_overlap_with_exactly_one_effective_region_on_each_side',
                      enclosure_rule='R05.enclosure'),
            layer_row('V_GATE', 15, 'via', electrical_connects=['GATE', 'LIG'],
                      contact_predicate='positive_area_overlap_with_exactly_one_effective_region_on_each_side',
                      enclosure_rule='R05.enclosure'),
            layer_row('V0_SD', 19, 'via', electrical_connects=['LISD', 'M1_MET'],
                      contact_predicate='positive_area_overlap_with_exactly_one_effective_region_on_each_side',
                      enclosure_rule='R05.enclosure'),
            layer_row('V0_G', 20, 'via', electrical_connects=['LIG', 'M1_MET'],
                      contact_predicate='positive_area_overlap_with_exactly_one_effective_region_on_each_side',
                      enclosure_rule='R05.enclosure'),
            layer_row('PWELL', 1, 'body', tier='B'),
            layer_row('NWELL', 3, 'body', tier='B'),
            layer_row('PTAP', 31, 'body_contact', tier='B', electrical_connects=['PWELL', 'M1_MET'],
                      contact_predicate='positive_area_overlap_with_exactly_one_effective_region_on_each_side',
                      enclosure_rule='R05.enclosure'),
            layer_row('NTAP', 32, 'body_contact', tier='B', electrical_connects=['NWELL', 'M1_MET'],
                      contact_predicate='positive_area_overlap_with_exactly_one_effective_region_on_each_side',
                      enclosure_rule='R05.enclosure'),
            layer_row('LABEL_AUX', 251, 'marker', tier='C2'),
        ],
    }

    dialect_id = 'gen_calibre_query/1'
    derived = {
        'schema_version': 'layauto-tech-owner/1',
        'derived_registry': [
            {'id': 'NGATE_CH', 'target_layer': 'GATE', 'carries': ['device_id'],
             'accepted_geometry_kinds': ['rectangle'], 'quality': 'exact',
             'annotation_match_tolerance_nm': 0, 'trim_operator': 'recognized_channel_intersection',
             'conflict_policy': 'reject_ambiguous', 'source': dialect_id},
            {'id': 'PGATE_CH', 'target_layer': 'GATE', 'carries': ['device_id'],
             'accepted_geometry_kinds': ['rectangle'], 'quality': 'exact',
             'annotation_match_tolerance_nm': 0, 'trim_operator': 'recognized_channel_intersection',
             'conflict_policy': 'reject_ambiguous', 'source': dialect_id},
            {'id': 'GATE_NET', 'target_layer': 'GATE', 'carries': ['net_id'],
             'accepted_geometry_kinds': ['rectangle'], 'quality': 'exact',
             'annotation_match_tolerance_nm': 0, 'trim_operator': 'cut_effective_intersection',
             'conflict_policy': 'reject_ambiguous', 'source': dialect_id},
            {'id': 'LISD_NET', 'target_layer': 'LISD', 'carries': ['net_id'],
             'accepted_geometry_kinds': ['rectangle'], 'quality': 'exact',
             'annotation_match_tolerance_nm': 0, 'trim_operator': 'cut_effective_intersection',
             'conflict_policy': 'reject_ambiguous', 'source': dialect_id},
            {'id': 'LIG_NET', 'target_layer': 'LIG', 'carries': ['net_id'],
             'accepted_geometry_kinds': ['rectangle'], 'quality': 'exact',
             'annotation_match_tolerance_nm': 0, 'trim_operator': 'identity',
             'conflict_policy': 'reject_ambiguous', 'source': dialect_id},
            {'id': 'M1_NET', 'target_layer': 'M1_MET', 'carries': ['net_id'],
             'accepted_geometry_kinds': ['rectangle'], 'quality': 'exact',
             'annotation_match_tolerance_nm': 0, 'trim_operator': 'identity',
             'conflict_policy': 'reject_ambiguous', 'source': dialect_id},
        ],
    }

    model_def = {
        'terminal_order': ['S', 'G', 'D', 'B'],
        'parameter_axes': {
            'nfin': 'fins_per_finger',
            'l': 'channel_length',
            'w': 'fin_width',
            'nf': 'finger_count',
            'm': 'multiplicity',
            'sa': 'stress_metric',
        },
        'required_parameters': ['nfin', 'l', 'w'],
        'optional_parameters': ['nf', 'm', 'sa'],
        'default_parameters': {'nf': '1', 'm': '1'},
        'sd_symmetry': False,
    }
    physical = {
        'schema_version': 'layauto-tech-owner/1',
        'fin_count_profile': {
            'id': 'static_fin_crossing/1',
            'fin_representation': 'explicit_static_fin_plus_active_window',
            'effective_fin_operator': 'identity_FIN_S',
            'effective_active_operator': 'identity_ACT',
            'recognized_channel_operator': 'effective_gate_intersection_ACT',
            'qualification': 'FIN spans channel X and lies wholly within active Y',
            'count': 'qualified_crossing_count',
            'finger_count_required': 1,
            'multiplicity_required': 1,
            'fin_width_nm': 6 if all_integer_nm_coords else _rat(13, 2),
            'fin_pitch_nm': 27,
            'fin_lower_edge_offset_nm': 10 if all_integer_nm_coords else _rat(41, 4),
            'fin_axis': 'y',
        },
        'models': {'nmos_rvt_gen': model_def, 'pmos_rvt_gen': model_def},
        'device_extraction_contract': {
            'id': 'device_terminal_context/1',
            'cardinality': 'one_to_one',
            'device_reduction': 'forbidden',
            'layout_instance_names': 'opaque query IDs mapped via iXref',
            'sd_policy': sd_split_axis,
            'sd_split_axis': sd_split_axis,
            'body_operator': 'body_context/2',
            'gate_operator': 'effective_gate_contact',
            'mapping_missing_or_ambiguous': 'typed_fail',
            'body_operator_ref': 'body_context/2',
        },
        'body_context_profile': {
            'id': 'readonly_tapcell_context/1',
            'operator_ref': 'body_context/2',
            'coordinates': 'source local frame',
            'geometry_scope': 'read_only external tapcell context',
            'source_binding': 'bound to captured source GDS',
            'types': {'nmos_rvt_gen': ['PWELL', 'PTAP'], 'pmos_rvt_gen': ['NWELL', 'NTAP']},
            'missing_support': 'pre_context reject',
            'geometry_failure': 'sealed_no_publication reject',
            'unique_matches_required': True,
        },
        'operators': {
            'rectangle_set_difference/1': 'exact orthogonal difference on cut-targeted layers',
            'same_layer_contact/1': 'exact closed positive-area or positive-length overlap',
            'cross_layer_contact/1': 'exact connector overlap and enclosure audit',
            'terminal_split/1': 'split active by effective gate',
            'body_context/2': 'read-only external well/tap/rail continuation',
            'spacing/1': 'exact pairwise Euclidean spacing on bound operands',
            'lifecycle/1': 'exact no-change geometry and passthrough preservation',
        },
        'capabilities': {
            'no_change': True,
            'resize': False,
            'production_matched_body_evidence': is_tc,
            'production_abutment': False,
            'body_complete_for_profile': True,
        },
        'required_operator_refs': [
            'rectangle_set_difference/1', 'same_layer_contact/1', 'cross_layer_contact/1',
            'terminal_split/1', 'body_context/2', 'spacing/1', 'lifecycle/1',
        ],
    }

    formats = {
        'schema_version': 'layauto-tech-owner/1',
        'geometry_capability': {
            'id': 'layauto_gds_flat_boundary/1',
            'stream': 'GDSII',
            'allowed_versions': [5, 6, 7, 600],
            'output_version': 'preserve_source',
            'top': 'one_reachable_flat_cell',
            'supported_elements': ['BOUNDARY', 'TEXT'] if include_passthrough else ['BOUNDARY'],
            'text_policy': 'passthrough_readonly' if include_passthrough else 'reject',
            'nonrectangle_policy': 'passthrough_readonly_nonconductor' if include_passthrough else 'reject',
            'unknown_stream_key_policy': 'reject',
            'handling': 'typed_fail_before_baseline',
            'comparator': 'layauto_gds_flat_boundary/1',
        },
        'unit_scale_contract': {
            'id': 'gds_real8_exact_rational/1',
            'nominal_tick_m': _rat(1, 4_000_000_000),
            'nominal_user_unit_m': _rat(1, 1_000_000),
            'canonical_tick_nm': _rat(1, 4),
            'gds_units_first_nominal': _rat(1, 4000),
            'encoding': 'GDS base16 REAL8 round-nearest ties-to-even 56-bit mantissa',
            'equivalence': 'nearest_real8_ulp_half',
            'geometry_quantization': 'forbidden',
            'source_tick_policy': 'preserve integers without snap',
            'output_xy_range': [-2147483648, 2147483647],
            'output_nominal_selection': 'contract_nominal',
            'nominal_source': {
                'identity': 'w038_generic_test_dbu',
                'kind': nominal_source_kind if nominal_source_kind is not None else (
                    'tool_captured_declared' if is_tc else 'hand_authored_test_choice'
                ),
                'basis': '0.25 nm sub-nm exact rational DBU test contract',
            },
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
            'max_records': 20000,
            'max_bytes_per_text_file': 5_000_000,
            'max_json_depth': 48,
            'safe_json_yaml_subset_only': True,
            'duplicate_unknown_keys': 'reject',
            'floats_nan_inf_executable_tags': 'reject',
        },
    }

    coordinate = {
        'schema_version': 'layauto-tech-owner/1',
        'coordinate_projection': {
            'id': 'layauto-layer-discretization/1',
            'classification': classification,
            'units_ref': 'formats#/unit_scale_contract',
            'frame_origin_nm': [0, 0],
            'layers': {
                'FIN_S': {
                    'projection': '1d_track',
                    'index_axis': 'y',
                    'pitch_nm_ref': 'physical#/fin_count_profile/fin_pitch_nm',
                    'first_centre': {
                        'basis': 'lower_edge_plus_half_width',
                        'lower_edge_nm_ref': 'physical#/fin_count_profile/fin_lower_edge_offset_nm',
                        'width_nm_ref': 'physical#/fin_count_profile/fin_width_nm',
                    },
                    'index_range_inclusive': [0, 9],
                },
                'M1_MET': {
                    'projection': '2d_cells',
                    'x_edges': {'pitch_dbu': 72, 'offset_dbu': 0, 'cells': 12},
                    'y_edges': {'pitch_dbu': 108, 'offset_dbu': 0, 'cells': 10},
                },
                'PRBOUND': {'projection': 'none'},
                'LABEL_AUX': {'projection': 'none'},
            },
        },
    }

    rule_src = {'classification': 'tool_captured_declared' if is_tc else 'hand_authored_synthetic', 'version': '1'}

    def rule(rid: str, ev: str, params: dict[str, object], *,
             rel: str = 'geometry_only', ass: str = 'none', **extra: object) -> dict[str, object]:
        row: dict[str, object] = {
            'id': rid,
            'scope': f'rule {rid}',
            'predicate': f'predicate for {rid}',
            'relation_basis': rel,
            'schema_version': 'layauto-rule/1',
            'unit': 'nm',
            'parameters': params,
            'source': rule_src,
            'exact_evaluator_ref': ev,
            'required_relation_assurance': ass,
            'missing_context_policy': 'reject_indeterminate',
            'required': True,
        }
        row.update(extra)
        return row

    rules = {
        'schema_version': 'layauto-tech-owner/1',
        'rules': [
            rule('R01.frame', 'layauto-predicate/frame_containment/1', {'margin_nm': 0}),
            rule('R02.fin_grid', 'layauto-predicate/fin_grid/1', {}, profile_ref='physical.json#/fin_count_profile'),
            rule('R03.recognition', 'layauto-predicate/device_recognition/1', {}, profile_ref='physical.json#/fin_count_profile'),
            rule('R04.body', 'layauto-predicate/body_context/1', {'active_enclosure_nm': 15},
                 rel='same_component', ass='exact_local_components_plus_bound_context_association'),
            rule('R05.enclosure', 'layauto-predicate/connector_enclosure/1', {'enclosure_nm': _rat(3, 2)}),
            rule('R06.lisd_spacing', 'layauto-predicate/effective_spacing/1', {'min_distance_nm': 18}, target_layer='LISD'),
            rule('R07.lig_spacing', 'layauto-predicate/raw_spacing/1', {'min_distance_nm': 18}, target_layer='LIG'),
            rule('R08.m1_spacing', 'layauto-predicate/raw_spacing/1', {'min_distance_nm': 18}, target_layer='M1_MET'),
            rule('R09.terminals', 'layauto-predicate/terminal_graph/1', {'terminal_order': ['D', 'G', 'S', 'B']},
                 rel='same_component', ass='exact_local_components_plus_bound_context_association'),
            rule('R10.lifecycle', 'layauto-predicate/no_change_lifecycle/1', {'ordered_eco_commit_count': 0}),
            rule('R11.coverage', 'layauto-predicate/annotation_coverage/1',
                 {'unknown_nonconductor_policy': 'preserve_disclose', 'disconnected_label_policy': 'keep_separate_disclose'},
                 rel='none'),
        ],
        'mandatory_rule_policy': {
            'all_listed_rules_required': True,
            'run_before_no_change_closure': True,
            'missing_operator_or_context': 'indeterminate_then_reject',
            'predicate_execution_error': 'error_then_reject',
            'scope': 'whole_cell',
            'site_may_disable': False,
        },
    }

    _write_json(root / 'tech/drawn.json', drawn)
    _write_json(root / 'tech/derived.json', derived)
    _write_json(root / 'tech/physical.json', physical)
    _write_json(root / 'tech/formats.json', formats)
    _write_json(root / 'tech/coordinate.json', coordinate)
    _write_json(root / 'tech/rules.json', rules)

    tech_bundle = {
        'schema_version': 'layauto-tech-bundle/1',
        'profile_id': 'w038_generic_subnm_profile/1',
        'classification': classification,
        'production_technology': {'name': 'generic_captured_tech', 'version': '1.0'} if is_tc else None,
        'owners': {
            'drawn': {'path': 'tech/drawn.json', 'keys': ['layers']},
            'derived': {'path': 'tech/derived.json', 'keys': ['derived_registry']},
            'physical': {'path': 'tech/physical.json', 'keys': [
                'fin_count_profile', 'models', 'device_extraction_contract',
                'body_context_profile', 'operators', 'capabilities', 'required_operator_refs',
            ]},
            'formats': {'path': 'tech/formats.json', 'keys': [
                'geometry_capability', 'unit_scale_contract', 'cdl_dialect', 'limits',
            ]},
            'coordinate': {'path': 'tech/coordinate.json', 'keys': ['coordinate_projection']},
            'rules': {'path': 'tech/rules.json', 'keys': ['rules', 'mandatory_rule_policy']},
        },
    }
    _write_json(root / 'tech.json', tech_bundle)

    # 4. Policies (layauto-*/1, NO fixture_oracle, NO expected/)
    export_policy = {
        'schema_version': 'layauto-export-policy/1',
        'profile_id': 'w038_generic_subnm_profile/1',
        'classification': classification,
        'required_artifacts': [
            {'kind': 'gds', 'name': 'output.gds'},
            {'kind': 'cdl', 'name': 'output.cdl'},
            {'kind': 'json', 'name': 'layout.json'},
        ],
        'optional_artifacts': [],
        'output_directory': 'outputs',
        'object_path_template': 'outputs/{run_id}/{snapshot_id}/{export_attempt_id}/{name}',
        'manifest_path_template': 'outputs/{run_id}/{snapshot_id}/{export_attempt_id}/manifest.json',
        'path_token_policy': 'ASCII [A-Za-z0-9_-]+ opaque identifiers',
        'relative_path_base': 'site_config.yaml parent',
        'overwrite': 'reject_existing_final_objects',
        'publish': 'complete immutable required core set then manifest',
        'gds_tick_nm': export_gds_tick_nm if export_gds_tick_nm is not None else _rat(1, 4),
        'rounding': 'forbidden',
        'representability': 'exact integer ticks in signed 32-bit range',
        'unit_equivalence_contract': 'gds_real8_exact_rational/1',
        'cdl_dialect': 'layauto_cdl_dialect/1',
        'hash': 'SHA-256 over actual written bytes',
    }
    _write_json(root / 'export_policy.json', export_policy)

    req_checks = [
        'geometry_readback', 'cdl_semantics', 'json_components',
        'audit_readiness', 'all_mandatory_rules', 'human_report', 'machine_report',
    ]
    def_checks = list(EXTERNAL_CHECKS)
    validation_policy = {
        'schema_version': 'layauto-validation-policy/1',
        'classification': 'tool_captured_self_consistency' if is_tc else 'synthetic_self_consistency',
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
        'check_obligations': [
            {'check_id': c, 'inputs': ['manifest'], 'expected_proof': 'pass',
             'status': 'required_local', 'original_obligation': 'local'}
            for c in req_checks
        ] + [
            {'check_id': c, 'inputs': ['external'], 'expected_proof': 'deferred',
             'status': 'deferred', 'original_obligation': 'external'}
            for c in def_checks
        ],
    }
    _write_json(root / 'validation_policy.json', validation_policy)

    limitations = {
        'schema_version': 'layauto-limitations/1',
        'classification': classification,
        'tool_captured': is_tc,
        'real_tool_executed': is_tc,
        'production_checks': {
            'model': 'test_only', 'unit_binding': 'exact_rational', 'query_dialect': dialect_id,
            'tool_version': '2024.1' if is_tc else 'none', 'pdk': 'none', 'body': 'readonly_context',
            'abutment': 'not_covered', 'real_lvs_match': 'matched' if is_tc else 'not_run',
            'real_drc': 'not_run', 'downstream_open_syntax': 'not_run',
            'virtuoso_dry_run': 'not_run', 'legacy_virtuoso_readback_scope': 'deferred',
        },
        'query_assurance': 'lvs_matched' if is_tc else 'synthetic',
        'parser_status': 'generic layauto-*/1 parser',
        'normal_terminal': 'requires_review',
        'local_only': True,
        'unknown_permissions': ['none'],
        'intentional_geometry_cases': ['dual_cut_gcut_lisdcut', 'sub_nm_dbu'],
        'unsupported': ['resize', 'production_acceptance'],
        'truth_inputs': ['source.gds', 'source.cdl', 'target.cdl', 'query/header.json'],
        'oracle_not_input': [],
        'generation': 'W038 contract test generator',
        'no_product_acceptance_claim': True,
    }
    _write_json(root / 'limitations.json', limitations)

    # 5. External body context (layauto-body-context/1)
    body = {
        'schema_version': 'layauto-body-context/1',
        'classification': classification,
        'author': 'w038-test',
        'source': 'external tapcell context',
        'read_only': True,
        'exported': False,
        'top': top,
        'frame_id': 'LOCAL_FRAME',
        'frame_bbox_nm': [0, 0, 216, 270],
        'coordinate_frame': 'source local frame; identity transform',
        'unit': {'name': 'nm', 'metres_per_tick': _rat(1, 4_000_000_000)},
        'profile_ref': 'readonly_tapcell_context/1',
        'operator_ref': 'body_context/2',
        'production_matched_body_evidence': is_tc,
        'lvs_status': 'matched' if is_tc else 'not_run',
        'local_bindings': [
            {'id': 'LOCAL_FRAME', 'layer': 'PRBOUND', 'bbox': [0, 0, 216, 270]},
            {'id': 'LOCAL_PWELL', 'layer': 'PWELL', 'bbox': [0, 16, 200, 118]},
            {'id': 'LOCAL_NWELL', 'layer': 'NWELL', 'bbox': [0, 126, 200, 254]},
            {'id': 'LOCAL_VSS', 'layer': 'M1_MET', 'bbox': [0, 16, 216, 48]},
            {'id': 'LOCAL_VDD', 'layer': 'M1_MET', 'bbox': [0, 222, 216, 254]},
        ],
        'shapes': [
            {'id': 'PWELL_EXT', 'layer': 'PWELL', 'bbox': [-108, 16, 0, 118]},
            {'id': 'NWELL_EXT', 'layer': 'NWELL', 'bbox': [-108, 126, 0, 254]},
            {'id': 'M1_VSS_EXT', 'layer': 'M1_MET', 'bbox': [-108, 16, 0, 48]},
            {'id': 'M1_VDD_EXT', 'layer': 'M1_MET', 'bbox': [-108, 222, 0, 254]},
            {'id': 'PTAP_EXT', 'layer': 'PTAP', 'bbox': [-64, 22, -44, 42]},
            {'id': 'NTAP_EXT', 'layer': 'NTAP', 'bbox': [-64, 228, -44, 248]},
        ],
        'associations': [
            {'device': 'XM_N0', 'local_body': 'LOCAL_PWELL', 'external_body': 'PWELL_EXT',
             'tap': 'PTAP_EXT', 'external_rail': 'M1_VSS_EXT', 'local_rail': 'LOCAL_VSS',
             'expected_semantic_rail': 'VSS'},
            {'device': 'XM_P0', 'local_body': 'LOCAL_NWELL', 'external_body': 'NWELL_EXT',
             'tap': 'NTAP_EXT', 'external_rail': 'M1_VDD_EXT', 'local_rail': 'LOCAL_VDD',
             'expected_semantic_rail': 'VDD'},
        ],
        'source_gds': {'uri': 'source.gds', 'sha256': _sha(gds_bytes)},
    }
    _write_json(root / 'body/context.json', body)

    # 6. Query raw captures (x y axis order, precision=4000, custom generator line)
    gen_line = ('# SVDB: Generated by Calibre LVS v2024.1' if is_tc
                else '# SVDB: Generated by Calibre LVS (w038 generic test)')
    raw_dir = root / 'query/raw'
    raw_dir.mkdir(parents=True, exist_ok=True)
    raw_files: dict[str, tuple[str, bytes]] = {
        'query/raw/iXref.temp': ('instance_xref', (
            '# SVDB: Instance Cross Reference (ixf) (File format 1)\n'
            f'# SVDB: Layout Primary {top}\n'
            f'# SVDB: Source Primary {top}\n'
            '# SVDB: Layout system: GDSII\n'
            '# SVDB: Source system: SPICE\n'
            f'{gen_line}\n'
            '# SVDB: End of header.\n'
            f'{top} 4 {top} 4\n'
            '0 DEV_N 0 XM_N0\n'
            '0 DEV_P 0 XM_P0\n'
        ).encode('ascii')),
        'query/raw/nXref.temp': ('net_xref', (
            '# SVDB: Net Cross Reference (nxf) (File format 1)\n'
            f'# SVDB: Layout Primary {top}\n'
            f'# SVDB: Source Primary {top}\n'
            '# SVDB: Layout system: GDSII\n'
            '# SVDB: Source system: SPICE\n'
            f'{gen_line}\n'
            '# SVDB: End of header.\n'
            f'% {top} 4 {top} 4\n'
            '0 ln_a 0 in_a\n'
            '0 ln_y 0 out_y\n'
            '0 ln_vss 0 VSS\n'
            '0 ln_vdd 0 VDD\n'
        ).encode('ascii')),
        'query/raw/net_names.txt': ('net_xref', (
            'Net_Names 4000\n'
            'Nets:\n'
            '0 0 4 May 07 03:00:00 2026\n'
            'ln_a\n'
            'ln_y\n'
            'ln_vss\n'
            'ln_vdd\n'
            'END OF RESPONSE\n'
        ).encode('ascii')),
        'query/raw/dev_n.txt': ('device_regions', (
            'Device_Info 4000\n'
            'Info:\n'
            '0 0 2 May 07 03:00:00 2026\n'
            '0\n'
            + _query_poly('NGATE_CH', 98, 35, 118, 100)
            + 'END OF RESPONSE\n'
        ).encode('ascii')),
        'query/raw/dev_p.txt': ('device_regions', (
            'Device_Info 4000\n'
            'Info:\n'
            '0 0 2 May 07 03:00:00 2026\n'
            '1\n'
            + _query_poly('PGATE_CH', 98, 143, 118, 235)
            + 'END OF RESPONSE\n'
        ).encode('ascii')),
        'query/raw/net_a.txt': ('net_regions', (
            'Net_Shapes 4000\n'
            'Info:\n'
            '0 0 1 May 07 03:00:00 2026\n'
            + _query_poly('GATE_NET', 98, 22, 118, 244 if split_dummy_gate else 248)
            + _query_poly('LIG_NET', 86, 114, 118, 130)
            + _query_poly('M1_NET', 84, 110, 118, 134)
            + 'END OF RESPONSE\n'
        ).encode('ascii')),
        'query/raw/net_y.txt': ('net_regions', (
            'Net_Shapes 4000\n'
            'Info:\n'
            '0 0 1 May 07 03:00:00 2026\n'
            + _query_poly('LISD_NET', 142, 32, 166, 238)
            + _query_poly('M1_NET', 140, 80, 172, 190)
            + 'END OF RESPONSE\n'
        ).encode('ascii')),
        'query/raw/net_vss.txt': ('net_regions', (
            'Net_Shapes 4000\n'
            'Info:\n'
            '0 0 1 May 07 03:00:00 2026\n'
            + _query_poly('LISD_NET', 54, 32, 78, lisd_cut_y[0])
            + _query_poly('M1_NET', 0, 16, 216, 48)
            + 'END OF RESPONSE\n'
        ).encode('ascii')),
        'query/raw/net_vdd.txt': ('net_regions', (
            'Net_Shapes 4000\n'
            'Info:\n'
            '0 0 1 May 07 03:00:00 2026\n'
            + _query_poly('LISD_NET', 54, lisd_cut_y[1], 78, 238)
            + _query_poly('M1_NET', 0, 222, 216, 254)
            + 'END OF RESPONSE\n'
        ).encode('ascii')),
    }
    for rel_uri, (_cap, content) in raw_files.items():
        (root / rel_uri).write_bytes(content)

    dialect_doc = {
        'schema_version': 'layauto-calibre-query-dialect/1',
        'id': dialect_id,
        'classification': classification,
        'tool_version': '2024.1' if is_tc else None,
        'production_verified': False,
        'encoding': {'charset': 'ascii', 'line_endings': 'lf',
                     'allow_blank_lines': False, 'allow_leading_trailing_whitespace': False},
        'xref': {'format_version': 1, 'header_prefix': '# SVDB:', 'layout_system': 'GDSII',
                 'source_system': 'SPICE', 'generator_line_prefix': '# SVDB: Generated by Calibre LVS',
                 'end_of_header': '# SVDB: End of header.', 'net_summary_prefix': '%',
                 'identifier_charset': 'standard_spice'},
        'net_names': {'command_token': 'Net_Names', 'opener_precision_mode': 'match_geometry_precision',
                      'section_header': 'Nets:', 'terminator': 'END OF RESPONSE'},
        'response': {'device_command_token': 'Device_Info', 'net_command_token': 'Net_Shapes',
                     'request_device_intent': 'DEVICE INFO', 'request_net_intent': 'NET SHAPES',
                     'info_header': 'Info:', 'device_metadata_lines': 2, 'net_metadata_lines': 1,
                     'section_tuple': ['1', '1', '0'], 'geometry_token': 'p', 'vertex_count': 4,
                     'terminator': 'END OF RESPONSE'},
        'geometry': {'raw_axis_order': ['x', 'y'], 'precision': 4000,
                     'raw_unit': 'micrometres / precision',
                     'metres_per_unit': _rat(1, 1_000_000),
                     'raw_tick_nm': _rat(1, 4),
                     'rectangle_proof': 'four_distinct_orthogonal_corners', 'quality': 'exact'},
    }
    _write_json(root / 'query/dialect.json', dialect_doc)

    requests_doc = {
        'schema_version': 'layauto-query-requests/1',
        'source': 'w038 contract test query requests',
        'requests': [
            {'capability': 'device_regions', 'path': 'query/raw/dev_n.txt', 'object': 'DEV_N',
             'command_intent': 'DEVICE INFO', 'record_ids': ['D0']},
            {'capability': 'device_regions', 'path': 'query/raw/dev_p.txt', 'object': 'DEV_P',
             'command_intent': 'DEVICE INFO', 'record_ids': ['D1']},
            {'capability': 'net_regions', 'path': 'query/raw/net_a.txt', 'object': 'ln_a',
             'command_intent': 'NET SHAPES', 'record_ids': ['R00', 'R01', 'R02']},
            {'capability': 'net_regions', 'path': 'query/raw/net_y.txt', 'object': 'ln_y',
             'command_intent': 'NET SHAPES', 'record_ids': ['R03', 'R04']},
            {'capability': 'net_regions', 'path': 'query/raw/net_vss.txt', 'object': 'ln_vss',
             'command_intent': 'NET SHAPES', 'record_ids': ['R05', 'R06']},
            {'capability': 'net_regions', 'path': 'query/raw/net_vdd.txt', 'object': 'ln_vdd',
             'command_intent': 'NET SHAPES', 'record_ids': ['R07', 'R08']},
        ],
    }
    _write_json(root / 'query/requests.json', requests_doc)

    # 7. Site config (layauto-site/1)
    site_doc = {
        'schema_version': 'layauto-site/1',
        'mode': 'dummy_fixture',
        'relative_path_base': 'this_file_parent',
        'inputs': {
            'gds': 'source.gds',
            'source_cdl': 'source.cdl',
            'target_cdl': 'target.cdl',
            'query_header': 'query/header.json',
            'body_context': 'body/context.json',
        },
        'tech_ref': 'tech.json',
        'export_policy_ref': 'export_policy.json',
        'validation_policy_ref': 'validation_policy.json',
        'limitation_ref': 'limitations.json',
        'outputs': {
            'directory': 'outputs',
            'core': ['output.gds', 'output.cdl', 'layout.json'],
            'reports': ['report.md', 'report.json'],
        },
        'tool': {
            'binary': 'calibre' if is_tc else None,
            'version': '2024.1' if is_tc else None,
            'query_database': 'svdb://run-42' if is_tc else None,
            'production_platform': None,
        },
        'note': 'W038 generic profile contract test site',
    }
    _write_json(root / 'site_config.yaml', site_doc)

    # 8. Closure & query/header.json (layauto-query-header/1)
    closure_uris = sorted([
        'site_config.yaml', 'tech.json',
        'tech/drawn.json', 'tech/derived.json', 'tech/physical.json',
        'tech/formats.json', 'tech/coordinate.json', 'tech/rules.json',
        'export_policy.json', 'validation_policy.json', 'limitations.json',
        'source.gds', 'source.cdl', 'target.cdl', 'body/context.json',
        'query/requests.json', 'query/dialect.json',
    ])
    closure_entries = [{'uri': u, 'sha256': _sha((root / u).read_bytes())} for u in closure_uris]
    closure_sha = _sha(json.dumps(closure_entries, sort_keys=True, separators=(',', ':')).encode('utf-8'))

    header = {
        'schema_version': 'layauto-query-header/1',
        'header_id': f'w038.{classification}.hdr.1',
        'query_run_id': f'w038.{classification}.run.1',
        'query_database_id': 'svdb://run-42' if is_tc else None,
        'query_database_absence_reason': None if is_tc else 'synthetic test input without SVDB',
        'mode': 'dummy_fixture',
        'classification': classification,
        'assurance': 'lvs_matched' if is_tc else 'synthetic',
        'lvs_completion_status': 'completed' if is_tc else 'not_run',
        'lvs_match_status': 'matched' if is_tc else 'not_run',
        'top_identities': {'layout': top, 'source': top},
        'hierarchy_mode': 'flat',
        'layout': {'uri': 'source.gds', 'sha256': _sha(gds_bytes)},
        'source_netlist': {
            'uri': 'source.cdl',
            'sha256': _sha(cdl_text),
            'include_library_preprocess_closure': [],
            'empty_closure_sha256': _sha(b'[]'),
            'preprocess': 'none',
        },
        'target': {'uri': 'target.cdl', 'sha256': _sha(cdl_text)},
        'closure': {
            'entries': closure_entries,
            'canonical_encoding': 'UTF-8 sorted-key compact JSON, array sorted by uri, no LF',
            'sha256': closure_sha,
        },
        'tool': {
            'name': 'Calibre' if is_tc else None,
            'version': '2024.1' if is_tc else None,
            'executed': is_tc,
        },
        'query_dialect_version': dialect_id,
        'parser_contract_version': 'layauto-query-normalized/1',
        'product_parser_version': None,
        'query_unit': {
            'name': 'micrometres/precision',
            'metres_per_unit': _rat(1, 1_000_000),
            'geometry_precision': 4000,
            'axis_order': ['x', 'y'],
        },
        'geometry_unit_contract': 'gds_real8_exact_rational/1',
        'raw': [
            {'capability': cap, 'uri': uri, 'sha256': _sha(content)}
            for uri, (cap, content) in raw_files.items()
        ],
        'limitations_ref': 'limitations.json',
    }
    _write_json(root / 'query/header.json', header)

    # 9. Single-cell analysis manifest + local query header (for analyze_cell tests)
    analysis_manifest = {
        'schema_version': 'layauto-cell-analysis-request/1',
        'purpose': 'local_readonly',
        'mode': 'dummy_fixture',
        'inputs': {'gds': 'source.gds', 'source_cdl': 'source.cdl', 'query_header': 'query/local-header.json'},
        'tech_ref': 'tech.json',
        'limitation_ref': 'limitations.json',
        'external_body': {'kind': 'not_selected'},
    }
    _write_json(root / 'analysis.json', analysis_manifest)
    local_closure_uris = sorted([
        'analysis.json', 'tech.json',
        'tech/drawn.json', 'tech/derived.json', 'tech/physical.json',
        'tech/formats.json', 'tech/coordinate.json', 'tech/rules.json',
        'limitations.json', 'source.gds', 'source.cdl',
        'query/requests.json', 'query/dialect.json',
    ])
    local_entries = [{'uri': u, 'sha256': _sha((root / u).read_bytes())} for u in local_closure_uris]
    local_header = dict(header)
    local_header['schema_version'] = 'layauto-analysis-query-header/1'
    local_header['header_id'] = local_header['query_run_id'] = f'w038.{classification}.local.1'
    local_header.pop('target')
    local_header['closure'] = {
        'entries': local_entries,
        'canonical_encoding': 'UTF-8 sorted-key compact JSON, array sorted by uri, no LF',
        'sha256': _sha(json.dumps(local_entries, sort_keys=True, separators=(',', ':')).encode('utf-8')),
    }
    _write_json(root / 'query/local-header.json', local_header)
    return root


def _run_full_pipeline(root: Path, run_id: str = 'w038-run') -> tuple[PublicationRepository, object, object, object]:
    repo = PublicationRepository()
    req = RunRequest(
        run_id,
        'w038-lineage',
        'create-' + run_id,
        str(root / 'site_config.yaml'),
        expected_state_head=None,
    )
    ready = pipeline.prepare_inputs(repo, req)
    if not isinstance(ready, InputsReady):
        closure = repo.read(ready.closure_ref)
        failure = repo.read(closure.failure_ref)
        raise AssertionError(f'prepare_inputs rejected: {failure}')
    pub = Stage2Request.from_ready(ready, idempotency_key='publish-' + run_id, fragment_budget=400)
    context = pipeline.publish_stage2(repo, pub)
    if hasattr(context, 'closure_ref'):
        closure = repo.read(context.closure_ref)
        failure = repo.read(closure.failure_ref)
        raise AssertionError(f'publish_stage2 rejected: {failure}')
    stage5 = Stage5Request.from_sealed(repo.load_attempt(run_id), context, idempotency_key='close')
    stage5_res = pipeline.run_stage5(repo, stage5)
    return repo, stage5_res, context, pub


def _stage5_status(repo: PublicationRepository, stage5_res: object) -> tuple[str, list[dict[str, object]]]:
    record = repo.read(stage5_res.run_record_ref)  # type: ignore[attr-defined]
    failing: list[dict[str, object]] = []
    if record.rule_ref is not None:
        audit = repo.read(record.rule_ref)
        for row in audit.checks:
            if row.get('status') != 'pass':
                failing.append(dict(row))
    return record.status, failing


def test_full_pipeline_generic_profile_sub_nm_dual_cut_passthrough_and_golden_free_stage6(tmp_path: Path) -> None:
    """End-to-end Stage 1 -> Stage 6 -> Report -> Finalize on non-W003 generic profile."""
    root = _materialize_generic_cell(tmp_path / 'cell', include_passthrough=True)
    assert not (root / 'expected').exists()
    assert not (root / 'oracle.json').exists()

    repo, stage5_res, _ctx, _pub = _run_full_pipeline(root, 'w038-e2e')
    status, failing = _stage5_status(repo, stage5_res)
    assert status == 'no_change', (status, failing)

    manifest = pipeline.export_core_artifacts(repo, 'w038-e2e', 'attempt-1')
    validation = pipeline.validate_core_artifacts(repo, 'w038-e2e', manifest.uri)
    assert validation.aggregate_disposition == 'requires_review', validation
    check_ids = {c.check_id: c.execution_status for c in validation.checks}
    assert 'fixture_oracle' not in check_ids
    assert check_ids['all_mandatory_rules'] == 'pass'
    assert check_ids['geometry_readback'] == 'pass'
    assert check_ids['cdl_semantics'] == 'pass'
    assert check_ids['json_components'] == 'pass'
    assert check_ids['audit_readiness'] == 'pass'
    for ext in EXTERNAL_CHECKS:
        assert check_ids[ext] == 'deferred'

    # Exported GDS preserves TEXT & non-conductor L-shape passthrough records; dropping TEXT fails readback!
    gds_obj = next(o for o in manifest.objects if o.type == 'gds')
    gds_path = root / gds_obj.uri
    assert b'in_a' in gds_path.read_bytes()

    receipt = pipeline.report_success(repo, 'w038-e2e', manifest.uri, validation, 'report-1')
    report_json_obj = next(o for o in receipt.reports if o.role == 'machine_report')
    report_doc = json.loads((root / report_json_obj.uri).read_text(encoding='utf-8'))
    assert report_doc['policy']['production_acceptance'] is False
    assert report_doc['inputs']['provenance']['classification'] == 'synthetic'
    assert report_doc['inputs']['provenance']['assurance'] == 'synthetic'
    assert report_doc['inputs']['provenance']['header_tool']['executed'] is False

    # Tamper exported GDS by removing the passthrough TEXT record BEFORE finalize -> geometry_readback MUST reject!
    from layauto_v2.domain.evidence import SourceFile
    from layauto_v2.validation.binding import open_validation
    from layauto_v2.validation.gds import geometry_readback
    from layauto_v2.validation.result import CheckProblem

    original_gds = gds_path.read_bytes()
    text_bytes = _text_nm(21, 100, 122, 'in_a')
    assert text_bytes in original_gds
    tampered_bytes = original_gds.replace(text_bytes, b'', 1)
    ctx = open_validation(repo, 'w038-e2e', manifest.uri)
    with pytest.raises(CheckProblem) as exc_pt:
        geometry_readback(ctx, SourceFile(gds_obj.uri, tampered_bytes))
    assert 'passthrough' in str(exc_pt.value).lower()
    gds_path.chmod(0o644)
    gds_path.write_bytes(tampered_bytes)
    tampered = pipeline.validate_core_artifacts(repo, 'w038-e2e', manifest.uri)
    assert tampered.aggregate_disposition == 'reject'
    gds_path.write_bytes(original_gds)
    gds_path.chmod(0o444)

    closed = repo.load_attempt('w038-e2e')
    fin_req = FinalizePipelineRequest.from_closed(
        closed, idempotency_key='final', manifest=manifest, validation=validation, reporting=receipt,
    )
    terminal = pipeline.finalize_pipeline(repo, fin_req)
    assert terminal.lifecycle_status == 'terminal'
    assert terminal.deployment_disposition == 'requires_review'


def test_tool_captured_provenance_flows_through_unified_mode_honestly(tmp_path: Path) -> None:
    """tool_captured + lvs_matched flows through mode='dummy_fixture' without claiming production acceptance."""
    root = _materialize_generic_cell(tmp_path / 'tc_cell', classification='tool_captured')
    # 1. Single-cell analyze_cell without external body
    analysis = analyze_cell(AnalysisRequest(root / 'analysis.json'))
    assert analysis.request_status == 'completed', analysis.findings
    assert analysis.local is not None
    # 2. Full pipeline Stage 1 -> Stage 6 -> Report
    repo, stage5_res, _ctx, _pub = _run_full_pipeline(root, 'w038-tc')
    status, failing = _stage5_status(repo, stage5_res)
    assert status == 'no_change', (status, failing)
    manifest = pipeline.export_core_artifacts(repo, 'w038-tc', 'tc-1')
    validation = pipeline.validate_core_artifacts(repo, 'w038-tc', manifest.uri)
    assert validation.aggregate_disposition == 'requires_review'
    receipt = pipeline.report_success(repo, 'w038-tc', manifest.uri, validation, 'tc-rep')
    report_json_obj = next(o for o in receipt.reports if o.role == 'machine_report')
    report_doc = json.loads((root / report_json_obj.uri).read_text(encoding='utf-8'))
    assert report_doc['policy']['production_acceptance'] is False
    prov = report_doc['inputs']['provenance']
    assert prov['classification'] == 'tool_captured'
    assert prov['assurance'] == 'lvs_matched'
    assert prov['header_tool']['executed'] is True
    assert prov['header_tool']['name'] == 'Calibre'
    assert prov['lvs_match_status'] == 'matched'


def test_dual_cut_gcut_isolates_disconnected_gate_segment_from_channel(tmp_path: Path) -> None:
    """PR-05: GCUT splitting GATE into 2 effective pieces must NOT attach the isolated dummy segment to channel."""
    root = _materialize_generic_cell(tmp_path / 'split_gate', split_dummy_gate=True)
    analysis = analyze_cell(AnalysisRequest(root / 'analysis.json'))
    assert analysis.request_status == 'completed', analysis.findings
    assert analysis.local is not None
    local_graph = analysis.local.facets.local_graph.value
    gate_nodes = [n for n in local_graph.nodes if n.layer == 'GATE']
    assert len(gate_nodes) == 2  # Active gate segment + isolated dummy stub!
    channel_topologies = analysis.local.facets.channel_fin.value.topology
    assert len(channel_topologies) == 2
    for topo in channel_topologies:
        # Each channel attaches ONLY the 1 effective gate node intersecting its channel, NEVER the isolated dummy stub!
        assert len(topo.gate_nodes) == 1


def test_generic_profile_spacing_and_enclosure_violations_rejected(tmp_path: Path) -> None:
    """Violating effective spacing on LISD (<18 nm) or 1.5 nm enclosure on V0_G must fail Stage 5."""
    # Case A: LISD cut shrunk to [110, 126] -> 16 nm < 18 nm effective spacing violation
    root_sp = _materialize_generic_cell(tmp_path / 'sp_viol', lisd_cut_y=(110, 126))
    repo_sp, res_sp, _ctx_sp, _pub_sp = _run_full_pipeline(root_sp, 'w038-sp-fail')
    status_sp, failing_sp = _stage5_status(repo_sp, res_sp)
    assert status_sp == 'sealed_no_publication'
    assert any(r.get('id') == 'R06.lisd_spacing' and r.get('status') == 'violation' for r in failing_sp), failing_sp

    # Case B: V0_G_A expanded Y to [115.25, 128.75] -> 1.25 nm < 1.5 nm enclosure violation
    root_enc = _materialize_generic_cell(
        tmp_path / 'enc_viol',
        v0_g_y=(Fraction(461, 4), Fraction(515, 4)),
    )
    repo_enc, res_enc, _ctx_enc, _pub_enc = _run_full_pipeline(root_enc, 'w038-enc-fail')
    status_enc, failing_enc = _stage5_status(repo_enc, res_enc)
    assert status_enc == 'sealed_no_publication'
    assert any(r.get('id') == 'R05.enclosure' and r.get('status') == 'violation' for r in failing_enc), failing_enc


def test_conductor_nonrectangle_strictly_rejected_even_with_marker_passthrough(tmp_path: Path) -> None:
    """D2: Even when nonrectangle_policy='passthrough_readonly_nonconductor', M1_MET non-rect is rejected."""
    l_metal = [(600, 40), (640, 40), (640, 60), (620, 60), (620, 80), (600, 80), (600, 40)]
    root = _materialize_generic_cell(
        tmp_path / 'bad_metal_poly',
        include_passthrough=True,
        extra_gds_elements=[_poly_ticks(21, l_metal)],
    )
    repo = PublicationRepository()
    req = RunRequest(
        'w038-bad-poly',
        'w038-lineage',
        'create-bad-poly',
        str(root / 'site_config.yaml'),
        expected_state_head=None,
    )
    res = pipeline.prepare_inputs(repo, req)
    assert not isinstance(res, InputsReady)


def test_sd_split_axis_and_neutral_connectivity_coverage_labels(tmp_path: Path) -> None:
    """CR-01 & CR-07: sd_split_axis='x_left_d_right_s' flips S/D regions, y_bottom_s_top_d is dispatched, and generic coverage drops toy labels."""
    root = _materialize_generic_cell(tmp_path / 'flipped_sd', sd_split_axis='x_left_d_right_s')
    analysis = analyze_cell(AnalysisRequest(root / 'analysis.json'))
    assert analysis.request_status == 'completed', analysis.findings
    assert analysis.local is not None

    # CR-01: effective regions assign D to the left (x0=160) and S to the right (x0=472)
    eff = analysis.local.facets.effective.value
    all_regs = [r for rec in eff.records for r in rec.regions]
    s_bounds = sorted(r.rectangles[0].bounds for r in all_regs if r.role == 'S')
    d_bounds = sorted(r.rectangles[0].bounds for r in all_regs if r.role == 'D')
    assert s_bounds == [(472, 140, 704, 400), (472, 572, 704, 940)]
    assert d_bounds == [(160, 140, 392, 400), (160, 572, 392, 940)]

    # CR-01: y_bottom_s_top_d on horizontal active hits UnsupportedTerminalSplit (proving live dispatch)
    root_y = _materialize_generic_cell(tmp_path / 'y_sd', sd_split_axis='y_bottom_s_top_d')
    analysis_y = analyze_cell(AnalysisRequest(root_y / 'analysis.json'))
    assert analysis_y.local is not None
    assert analysis_y.local.facets.effective.status == 'error'
    assert any(f.code == 'UnsupportedTerminalSplit' for f in analysis_y.local.facets.effective.issues)

    # CR-07: generic layauto-tech-owner/1 deferred coverage contains zero toy layer/rule names
    deferred = analysis.local.facets.local_graph.value.coverage['deferred']
    for label in deferred:
        assert 'BTAP' not in label and 'T05' not in label and not label.startswith('FIN_')


def test_export_integer_gds_tick_and_passthrough_cross_tick_rejection(tmp_path: Path) -> None:
    """CR-02 & CR-03: Native integer export gds_tick_nm=1 succeeds; cross-tick passthrough export fails closed."""
    from layauto_v2.domain.artifacts import ExportError

    # CR-02: Native int gds_tick_nm=1 with integer-nm coordinates exports and passes Stage 6 readback
    root_int = _materialize_generic_cell(
        tmp_path / 'int_tick',
        include_passthrough=False,
        all_integer_nm_coords=True,
        v0_g_y=(Fraction(116), Fraction(128)),
        export_gds_tick_nm=1,
    )
    repo_int, res_int, _ctx_int, _pub_int = _run_full_pipeline(root_int, 'w038-int-tick')
    status_int, failing_int = _stage5_status(repo_int, res_int)
    assert status_int == 'no_change', (status_int, failing_int)
    manifest_int = pipeline.export_core_artifacts(repo_int, 'w038-int-tick', 'exp-int-1')
    val_int = pipeline.validate_core_artifacts(repo_int, 'w038-int-tick', manifest_int.uri)
    assert val_int.aggregate_disposition == 'requires_review'
    checks_int = {c.check_id: c.execution_status for c in val_int.checks}
    assert checks_int['geometry_readback'] == 'pass'

    # CR-03: Non-empty passthrough_records with export gds_tick_nm (1/8) != source tick (1/4) MUST fail closed
    root_pt = _materialize_generic_cell(
        tmp_path / 'pt_rescale',
        include_passthrough=True,
        export_gds_tick_nm=_rat(1, 8),
    )
    repo_pt, res_pt, _ctx_pt, _pub_pt = _run_full_pipeline(root_pt, 'w038-pt-rescale')
    status_pt, failing_pt = _stage5_status(repo_pt, res_pt)
    assert status_pt == 'no_change', (status_pt, failing_pt)
    with pytest.raises(ExportError) as exc_exp:
        pipeline.export_core_artifacts(repo_pt, 'w038-pt-rescale', 'exp-pt-1')
    assert exc_exp.value.code == 'OutputCoordinateNotRepresentable'


def test_synthetic_pdk_declared_rejected_by_read_inputs(tmp_path: Path) -> None:
    """CR-04: Synthetic bundle declaring nominal_source.kind='pdk_declared' is rejected at Stage 1."""
    from layauto_v2.importers.reader import read_inputs

    root = _materialize_generic_cell(
        tmp_path / 'bad_synth_pdk',
        classification='synthetic',
        nominal_source_kind='pdk_declared',
    )
    result = read_inputs(root / 'site_config.yaml')
    assert result.status == 'error'
    assert any(issue.code == 'EvidenceStatusConflict' for issue in result.issues), result.issues


def test_r3_diffusion_cut_rejected_and_query_provenance_matches_dialect(tmp_path: Path) -> None:
    """R3-01 & R3-05: diffusion cut is rejected at schema admission; (x,y) query provenance records raw(x,y)."""
    from layauto_v2.importers.reader import read_inputs

    # R3-05: read_inputs on generic (x,y) dialect records raw(x,y) provenance (never hardcoded raw(y,x))
    root_ok = _materialize_generic_cell(tmp_path / 'prov_ok')
    res_ok = read_inputs(root_ok / 'site_config.yaml')
    assert res_ok.status == 'success', res_ok.issues
    assert res_ok.value is not None
    query = res_ok.value['query']
    for cap in ('device_regions', 'net_regions'):
        for rec in query[cap]['records']:
            v_deriv = rec['field_sources']['vertices_nm']['derivation']
            u_deriv = rec['field_sources']['unit']['derivation']
            assert v_deriv.startswith('raw(x,y) * 1000 / precision nm'), v_deriv
            assert 'raw(y,x)' not in v_deriv
            assert 'micrometres / precision' in u_deriv

    # R3-01: Adding a cut layer targeting diffusion layer ACT MUST be rejected at Stage 1 admission
    root_diff_cut = _materialize_generic_cell(tmp_path / 'diff_cut')
    drawn_path = root_diff_cut / 'tech/drawn.json'
    drawn_doc = json.loads(drawn_path.read_text(encoding='utf-8'))
    drawn_doc['layers'].append({
        'name': 'ACTCUT',
        'stream_key': {'element': 'BOUNDARY', 'layer': 99, 'datatype': 0},
        'purpose': 'drawing', 'tier': 'A', 'role': 'cut',
        'lifecycle': 'preserve_drawn', 'edit_policy': 'no_direct_edit',
        'projection_kind': 'none', 'derived_layer_refs': [],
        'cut_target': 'ACT', 'effective_geometry_operator': 'rectangle_set_difference/1',
    })
    drawn_path.write_text(json.dumps(drawn_doc, indent=2) + '\n', encoding='utf-8')
    res_cut = read_inputs(root_diff_cut / 'site_config.yaml')
    assert res_cut.status == 'error'
    assert any(issue.code == 'LayerMapConflict' for issue in res_cut.issues), res_cut.issues


