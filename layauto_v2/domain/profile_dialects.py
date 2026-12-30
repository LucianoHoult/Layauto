"""Pure data-driven dialect, honesty, and exact literal resolvers (no IO or tech/state imports)."""
from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction
import re
from typing import Literal

from .codec import FrozenMap, freeze_map, rational
from .geometry import integer, mapping, sequence, text

LEGACY_MAX_RECORDS = 1000
LEGACY_MAX_TEXT_BYTES = 1_000_000
LEGACY_MAX_JSON_DEPTH = 32

GLOBAL_MAX_RECORDS = 500_000
GLOBAL_MAX_TEXT_BYTES = 50_000_000
GLOBAL_MAX_JSON_DEPTH = 64

LEGACY_IDENTIFIER_RE = re.compile(r'[A-Za-z_][A-Za-z0-9_]*\Z')
STANDARD_SPICE_IDENTIFIER_RE = re.compile(r'[A-Za-z_$!][A-Za-z0-9_$!<>[\]/.-]*\Z')
_POSITIVE_INT_RE = re.compile(r'[1-9][0-9]*\Z')
_LEGACY_LENGTH_RE = re.compile(r'([1-9][0-9]*)n\Z')
_DECIMAL_SCI_RE = re.compile(r'([0-9]+(?:\.[0-9]+)?|\.[0-9]+)(?:[eE]([+-]?[0-9]+))?([A-Za-z]*)\Z')
_EXPRESSION_CHARS = '{}()+*/'

LEGACY_GEOMETRY_COMPARATOR = ('exact canonical coordinate multiset per (layer,datatype,element) plus '
                              'STRNAME and bound nominal unit contract; record order/timestamps/winding '
                              'and byte-equivalent encoding outside semantic equality')
LEGACY_SEMANTIC_COMPARATOR = ('cell, ordered pins, globals, device identities, models, ordered terminals and every '
                              'parameter axis equal; line/parameter order, full-line comments and whitespace irrelevant')
GENERIC_SEMANTIC_COMPARATOR = 'layauto_cdl_semantic/1'

SUPPORTED_UNIT_CONTRACTS = frozenset({'toy_gds_real8_nm/1', 'gds_real8_exact_rational/1'})
SUPPORTED_GDS_CAPABILITIES = frozenset({'flat_boundary_rectangles/1', 'layauto_gds_flat_boundary/1'})
SUPPORTED_CDL_DIALECTS = frozenset({'toy_literal_cdl/1', 'layauto_cdl_dialect/1'})
SUPPORTED_NORMALIZED_QUERY_SCHEMAS = frozenset({'w004-query-normalized/2', 'layauto-query-normalized/1'})
SUPPORTED_FIN_PROFILES = frozenset({'toy_fin_crossing/1', 'static_fin_crossing/1'})
SUPPORTED_EXTRACTION_CONTRACTS = frozenset({'toy_device_terminal_context/2', 'device_terminal_context/1'})
SUPPORTED_BODY_PROFILES = frozenset({'toy_readonly_tapcell_context/2', 'readonly_tapcell_context/1'})

CDL_COUNT_AXES = frozenset({'fins_per_finger', 'finger_count', 'multiplicity'})
CDL_POSITIVE_LENGTH_AXES = frozenset({'channel_length', 'fin_width'})
CDL_NONNEGATIVE_METRIC_AXES = frozenset({'area_metric', 'perimeter_metric', 'stress_metric'})
CDL_TOKEN_AXES = frozenset({'threshold_token', 'opaque_token'})
CDL_ALL_AXES = CDL_COUNT_AXES | CDL_POSITIVE_LENGTH_AXES | CDL_NONNEGATIVE_METRIC_AXES | CDL_TOKEN_AXES

SD_SPLIT_AXES = frozenset({'x_left_s_right_d', 'x_left_d_right_s', 'y_bottom_s_top_d'})


def identifier_pattern(charset: str) -> re.Pattern[str]:
    if charset == 'legacy_alnum':
        return LEGACY_IDENTIFIER_RE
    if charset == 'standard_spice':
        return STANDARD_SPICE_IDENTIFIER_RE
    raise ValueError(f'unsupported identifier charset: {charset}')


class HonestyError(ValueError):
    """Located governance/honesty conflict between site, tech, header, limitations, or body."""

    def __init__(self, code: str, message: str, field: str) -> None:
        self.code = code
        self.field = field
        super().__init__(message)


def validate_evidence_honesty(
    *,
    site: FrozenMap,
    tech_bundle: FrozenMap,
    header: FrozenMap,
    limitations: FrozenMap | None = None,
    body: FrozenMap | None = None,
    tech: FrozenMap | None = None,
) -> None:
    """Enforce unified mode and honest classification/assurance/tool/LVS invariants."""
    site_mode = text(site['mode'])
    if site_mode != 'dummy_fixture':
        raise HonestyError('EvidenceStatusConflict', 'unsupported acquisition mode', '/mode')
    if header['mode'] != site_mode:
        raise HonestyError('EvidenceStatusConflict', 'header mode differs from selected site mode', '/mode')
    if header.get('hierarchy_mode') != 'flat':
        raise HonestyError('EvidenceStatusConflict', 'unsupported hierarchy_mode', '/hierarchy_mode')
    if not header.get('header_id') or not header.get('query_run_id'):
        raise HonestyError('EvidenceStatusConflict', 'missing header or query run identity', '/query_run_id')

    classification = text(tech_bundle['classification'])
    if classification not in ('synthetic', 'tool_captured'):
        raise HonestyError('EvidenceStatusConflict', f'unsupported classification {classification!r}', '/classification')
    if header['classification'] != classification:
        raise HonestyError('EvidenceStatusConflict', 'header classification disagrees with tech bundle', '/classification')
    if limitations is not None and limitations['classification'] != classification:
        raise HonestyError('EvidenceStatusConflict', 'limitations classification disagrees with tech bundle', '/classification')

    tool = mapping(header['tool'])
    completion = text(header['lvs_completion_status'])
    match = text(header['lvs_match_status'])
    assurance = text(header['assurance'])
    db_id = header.get('query_database_id')
    absence = header.get('query_database_absence_reason')

    if classification == 'synthetic':
        if tech_bundle.get('production_technology') is not None:
            raise HonestyError('EvidenceStatusConflict', 'synthetic tech cannot claim production_technology', '/production_technology')
        if assurance != 'synthetic':
            raise HonestyError('EvidenceStatusConflict', 'invalid synthetic assurance', '/assurance')
        if tool['executed'] is not False or tool['name'] is not None or tool['version'] is not None:
            raise HonestyError('EvidenceStatusConflict', 'synthetic input cannot claim tool execution', '/tool')
        if db_id is not None or not absence:
            raise HonestyError('EvidenceStatusConflict', 'synthetic input must preserve database absence', '/query_database_id')
        if (completion, match) not in (('not_run', 'not_run'), ('unknown', 'unknown')):
            raise HonestyError('EvidenceStatusConflict', 'synthetic LVS status conflicts with acquisition', '/lvs_match_status')
        if limitations is not None and (
            limitations['tool_captured'] is not False
            or limitations['real_tool_executed'] is not False
            or limitations['no_product_acceptance_claim'] is not True
        ):
            raise HonestyError('EvidenceStatusConflict', 'synthetic limitations cannot claim tool execution or acceptance', '/limitations')
        if tech is not None:
            formats_owner = tech.get('formats')
            if isinstance(formats_owner, FrozenMap):
                unit_scale = formats_owner.get('unit_scale_contract')
                if isinstance(unit_scale, FrozenMap):
                    nom_source = unit_scale.get('nominal_source')
                    if isinstance(nom_source, FrozenMap) and nom_source.get('kind') == 'pdk_declared':
                        raise HonestyError(
                            'EvidenceStatusConflict',
                            'synthetic tech cannot declare pdk_declared nominal_source',
                            '/formats/unit_scale_contract/nominal_source/kind',
                        )
            physical_owner = tech.get('physical')
            if isinstance(physical_owner, FrozenMap):
                caps = physical_owner.get('capabilities')
                if isinstance(caps, FrozenMap) and caps.get('production_matched_body_evidence') is True:
                    raise HonestyError(
                        'EvidenceStatusConflict',
                        'synthetic tech cannot claim production_matched_body_evidence',
                        '/physical/capabilities/production_matched_body_evidence',
                    )
            rules_owner = tech.get('rules')
            if isinstance(rules_owner, FrozenMap) and 'rules' in rules_owner:
                for idx, item in enumerate(sequence(rules_owner['rules'])):
                    src = mapping(item).get('source')
                    if isinstance(src, FrozenMap) and src.get('classification') == 'pdk_declared':
                        raise HonestyError(
                            'EvidenceStatusConflict',
                            'synthetic tech cannot declare pdk_declared rule source',
                            f'/rules/rules/{idx}/source/classification',
                        )
    else:
        if assurance not in ('lvs_matched', 'bound_unverified'):
            raise HonestyError('EvidenceStatusConflict', 'tool_captured assurance must be lvs_matched or bound_unverified', '/assurance')
        if tool['executed'] is not True or not tool.get('name') or not tool.get('version'):
            raise HonestyError('EvidenceStatusConflict', 'tool_captured header must record upstream tool name and version', '/tool')
        if assurance == 'lvs_matched':
            if not db_id:
                raise HonestyError('EvidenceStatusConflict', 'lvs_matched capture requires query_database_id', '/query_database_id')
            if (completion, match) != ('completed', 'matched'):
                raise HonestyError('EvidenceStatusConflict', 'lvs_matched requires completed+matched LVS status', '/lvs_match_status')
        else:
            if not db_id and not absence:
                raise HonestyError('EvidenceStatusConflict', 'bound_unverified capture requires database id or absence reason', '/query_database_id')
            if (completion, match) not in (('completed', 'matched'), ('completed', 'unknown'),
                                           ('unknown', 'unknown'), ('not_run', 'not_run')):
                raise HonestyError('EvidenceStatusConflict', 'rejected LVS failure/mismatch status', '/lvs_match_status')
        if limitations is not None and (
            limitations['tool_captured'] is not True
            or limitations['real_tool_executed'] is not True
            or limitations['no_product_acceptance_claim'] is not True
        ):
            raise HonestyError('EvidenceStatusConflict', 'tool_captured limitations must record upstream capture and no acceptance claim', '/limitations')

    if body is not None:
        if body['classification'] != classification:
            raise HonestyError('EvidenceStatusConflict', 'body classification disagrees with tech/header', '/classification')
        if body['read_only'] is not True or body['exported'] is not False:
            raise HonestyError('EvidenceStatusConflict', 'body context must be read_only and non-exported', '/read_only')
        b_lvs = text(body['lvs_status'])
        b_matched = body['production_matched_body_evidence']
        if classification == 'synthetic':
            if b_matched is not False or b_lvs not in ('not_run', 'unknown'):
                raise HonestyError('EvidenceStatusConflict', 'invalid synthetic body status', '/classification')
        else:
            if b_matched is True and not (b_lvs == 'matched' and assurance == 'lvs_matched'):
                raise HonestyError('EvidenceStatusConflict', 'production_matched_body_evidence requires matched LVS and lvs_matched assurance', '/production_matched_body_evidence')
            if b_lvs not in ('not_run', 'unknown', 'matched'):
                raise HonestyError('EvidenceStatusConflict', 'unsupported body lvs_status', '/lvs_status')


@dataclass(frozen=True)
class GdsCapabilitySpec:
    id: str
    is_legacy: bool
    allowed_versions: tuple[int, ...]
    output_version: int | Literal['preserve_source']
    supported_elements: tuple[str, ...]
    text_policy: Literal['reject', 'passthrough_readonly']
    nonrectangle_policy: Literal['reject', 'passthrough_readonly_nonconductor']
    unknown_stream_key_policy: Literal['reject', 'passthrough_readonly']
    passthrough_stream_keys: frozenset[tuple[str, int, int]]
    comparator: str


def resolve_gds_capability(formats_payload: FrozenMap) -> GdsCapabilitySpec:
    cap = mapping(formats_payload['geometry_capability'])
    cap_id = text(cap['id'])
    if cap_id == 'flat_boundary_rectangles/1':
        ver = integer(cap['version'])
        return GdsCapabilitySpec(
            id=cap_id,
            is_legacy=True,
            allowed_versions=(ver,),
            output_version=ver,
            supported_elements=('BOUNDARY',),
            text_policy='reject',
            nonrectangle_policy='reject',
            unknown_stream_key_policy='reject',
            passthrough_stream_keys=frozenset(),
            comparator=text(cap['comparator']),
        )
    if cap_id == 'layauto_gds_flat_boundary/1':
        allowed = tuple(integer(v) for v in sequence(cap['allowed_versions']))
        out_raw = cap['output_version']
        out_ver: int | Literal['preserve_source'] = (
            'preserve_source' if out_raw == 'preserve_source' else integer(out_raw)
        )
        elements = tuple(text(e) for e in sequence(cap['supported_elements']))
        text_policy = text(cap.get('text_policy', 'reject'))
        nonrect_policy = text(cap.get('nonrectangle_policy', 'reject'))
        unk_policy = text(cap.get('unknown_stream_key_policy', 'reject'))
        if text_policy not in ('reject', 'passthrough_readonly'):
            raise ValueError('invalid text_policy')
        if nonrect_policy not in ('reject', 'passthrough_readonly_nonconductor'):
            raise ValueError('invalid nonrectangle_policy')
        if unk_policy not in ('reject', 'passthrough_readonly'):
            raise ValueError('invalid unknown_stream_key_policy')
        keys: set[tuple[str, int, int]] = set()
        for item in sequence(cap.get('passthrough_stream_keys', ())):
            row = mapping(item)
            keys.add((text(row['element']), integer(row['layer']), integer(row['datatype'])))
        return GdsCapabilitySpec(
            id=cap_id,
            is_legacy=False,
            allowed_versions=allowed,
            output_version=out_ver,
            supported_elements=elements,
            text_policy=text_policy,  # type: ignore[arg-type]
            nonrectangle_policy=nonrect_policy,  # type: ignore[arg-type]
            unknown_stream_key_policy=unk_policy,  # type: ignore[arg-type]
            passthrough_stream_keys=frozenset(keys),
            comparator=text(cap['comparator']),
        )
    raise ValueError(f'unsupported GDS geometry capability: {cap_id}')


@dataclass(frozen=True)
class CdlDialectSpec:
    id: str
    is_legacy: bool
    case_sensitivity: Literal['sensitive']
    directive_case: Literal['sensitive', 'insensitive']
    identifier_charset: str
    device_prefixes: tuple[str, ...]
    continuation: Literal['unsupported', 'leading_plus']
    full_line_star: bool
    inline_dollar: bool
    pininfo_comment: bool
    supported_directives: tuple[str, ...]
    optional_readonly_directives: tuple[str, ...]
    numeric_suffixes: FrozenMap
    allow_decimal_literals: bool
    allow_scientific_notation: bool
    parameter_key_case: Literal['sensitive', 'insensitive']
    ends_name_policy: Literal['exact_matching', 'optional_or_matching']
    dependency_closure: Literal['empty_only']
    semantic_comparator: str

    @property
    def identifier_re(self) -> re.Pattern[str]:
        return identifier_pattern(self.identifier_charset)

    def suffix_scale(self, suffix: str) -> Fraction | None:
        if not suffix:
            return Fraction(1)
        raw = self.numeric_suffixes.get(suffix)
        if raw is None and self.parameter_key_case == 'insensitive':
            raw = self.numeric_suffixes.get(suffix.lower())
        if raw is None:
            return None
        return rational(raw)


def resolve_cdl_dialect(formats_payload: FrozenMap) -> CdlDialectSpec:
    d = mapping(formats_payload['cdl_dialect'])
    did = text(d['id'])
    suffixes = mapping(d['numeric_suffixes'])
    if did == 'toy_literal_cdl/1':
        return CdlDialectSpec(
            id=did,
            is_legacy=True,
            case_sensitivity='sensitive',
            directive_case='sensitive',
            identifier_charset='legacy_alnum',
            device_prefixes=('M',),
            continuation='unsupported',
            full_line_star=True,
            inline_dollar=False,
            pininfo_comment=False,
            supported_directives=('.SUBCKT', '.ENDS'),
            optional_readonly_directives=(),
            numeric_suffixes=suffixes,
            allow_decimal_literals=False,
            allow_scientific_notation=False,
            parameter_key_case='sensitive',
            ends_name_policy='exact_matching',
            dependency_closure='empty_only',
            semantic_comparator=text(d['semantic_comparator']),
        )
    if did == 'layauto_cdl_dialect/1':
        comments = mapping(d['comments'])
        return CdlDialectSpec(
            id=did,
            is_legacy=False,
            case_sensitivity='sensitive',
            directive_case=text(d['directive_case']),  # type: ignore[arg-type]
            identifier_charset=text(d['identifier_charset']),
            device_prefixes=tuple(text(p) for p in sequence(d['device_prefixes'])),
            continuation=text(d['continuation']),  # type: ignore[arg-type]
            full_line_star=bool(comments['full_line_star']),
            inline_dollar=bool(comments['inline_dollar']),
            pininfo_comment=bool(comments['pininfo_comment']),
            supported_directives=tuple(text(x) for x in sequence(d['supported_directives'])),
            optional_readonly_directives=tuple(text(x) for x in sequence(d['optional_readonly_directives'])),
            numeric_suffixes=suffixes,
            allow_decimal_literals=bool(d['allow_decimal_literals']),
            allow_scientific_notation=bool(d['allow_scientific_notation']),
            parameter_key_case=text(d['parameter_key_case']),  # type: ignore[arg-type]
            ends_name_policy=text(d['ends_name_policy']),  # type: ignore[arg-type]
            dependency_closure='empty_only',
            semantic_comparator=text(d['semantic_comparator']),
        )
    raise ValueError(f'unsupported CDL dialect: {did}')


class CdlLiteralError(ValueError):
    def __init__(self, code: str, message: str, *, unsupported: bool = False) -> None:
        self.code = code
        self.unsupported = unsupported
        super().__init__(message)


def _decimal_string_to_fraction(mantissa: str, exponent_text: str | None) -> Fraction:
    """Exact decimal/scientific expansion to Fraction without binary float."""
    if '.' in mantissa:
        whole, frac = mantissa.split('.', 1)
        digits = (whole or '0') + frac
        exp = -len(frac)
    else:
        digits = mantissa
        exp = 0
    if exponent_text is not None:
        exp += int(exponent_text)
    if abs(exp) > 1000:
        raise CdlLiteralError('InvalidCdlValue', 'exponent out of exact decoder range')
    numerator = int(digits)
    if exp >= 0:
        return Fraction(numerator * (10 ** exp), 1)
    return Fraction(numerator, 10 ** (-exp))


def parse_cdl_literal(
    axis: str,
    lexeme: str,
    dialect: CdlDialectSpec,
    allowed_tokens: tuple[str, ...] | None = None,
) -> tuple[Fraction | str, str]:
    """Parse one CDL parameter value under dialect rules without binary float."""
    if dialect.is_legacy:
        if axis in CDL_COUNT_AXES:
            if _POSITIVE_INT_RE.fullmatch(lexeme) is None:
                is_expr = any(c in lexeme for c in _EXPRESSION_CHARS)
                raise CdlLiteralError(
                    'UnsupportedCdlExpression' if is_expr else 'InvalidCdlValue',
                    f'{axis} requires a positive integer literal',
                    unsupported=is_expr,
                )
            try:
                return Fraction(int(lexeme)), 'count'
            except ValueError as exc:
                raise CdlLiteralError('InvalidCdlValue', 'integer literal exceeds decoder capacity') from exc
        if axis in CDL_POSITIVE_LENGTH_AXES:
            match = _LEGACY_LENGTH_RE.fullmatch(lexeme)
            if match is None:
                is_expr = any(c in lexeme for c in _EXPRESSION_CHARS)
                raise CdlLiteralError(
                    'UnsupportedCdlExpression' if is_expr else 'InvalidCdlValue',
                    f'{axis} requires a positive integer with n suffix',
                    unsupported=is_expr,
                )
            try:
                suffix_val = dialect.suffix_scale('n')
                assert suffix_val is not None
                return int(match.group(1)) * suffix_val, 'metres'
            except ValueError as exc:
                raise CdlLiteralError('InvalidCdlValue', 'length literal exceeds decoder capacity') from exc
        if axis == 'threshold_token' and lexeme == 'toy':
            return lexeme, 'token'
        raise CdlLiteralError('InvalidCdlValue', f'unsupported literal for {axis}')

    # Generic layauto_cdl_dialect/1
    if axis in CDL_TOKEN_AXES:
        if any(c in lexeme for c in _EXPRESSION_CHARS) or not lexeme or any(ch.isspace() for ch in lexeme):
            is_expr = any(c in lexeme for c in _EXPRESSION_CHARS)
            raise CdlLiteralError(
                'UnsupportedCdlExpression' if is_expr else 'InvalidCdlValue',
                f'invalid token literal for {axis}',
                unsupported=is_expr,
            )
        if allowed_tokens is not None and lexeme not in allowed_tokens:
            raise CdlLiteralError('InvalidCdlValue', f'token {lexeme!r} outside allowed_tokens for {axis}')
        return lexeme, 'token'

    if axis in CDL_COUNT_AXES:
        if _POSITIVE_INT_RE.fullmatch(lexeme) is None:
            is_expr = any(c in lexeme for c in _EXPRESSION_CHARS)
            raise CdlLiteralError(
                'UnsupportedCdlExpression' if is_expr else 'InvalidCdlValue',
                f'{axis} requires a positive integer literal',
                unsupported=is_expr,
            )
        try:
            return Fraction(int(lexeme)), 'count'
        except ValueError as exc:
            raise CdlLiteralError('InvalidCdlValue', 'integer literal exceeds decoder capacity') from exc

    if axis in CDL_POSITIVE_LENGTH_AXES or axis in CDL_NONNEGATIVE_METRIC_AXES:
        if any(c in lexeme for c in '{}()*/'):
            raise CdlLiteralError('UnsupportedCdlExpression', f'expression unsupported for {axis}', unsupported=True)
        match = _DECIMAL_SCI_RE.fullmatch(lexeme)
        if match is None:
            is_expr = any(c in lexeme for c in _EXPRESSION_CHARS)
            raise CdlLiteralError(
                'UnsupportedCdlExpression' if is_expr else 'InvalidCdlValue',
                f'invalid numeric literal {lexeme!r} for {axis}',
                unsupported=is_expr,
            )
        mantissa, exp_text, suffix = match.group(1), match.group(2), match.group(3)
        if '.' in mantissa and not dialect.allow_decimal_literals:
            raise CdlLiteralError('InvalidCdlValue', f'decimal literal disabled for {axis}')
        if exp_text is not None and not dialect.allow_scientific_notation:
            raise CdlLiteralError('InvalidCdlValue', f'scientific notation disabled for {axis}')
        if suffix:
            scale = dialect.suffix_scale(suffix)
            if scale is None:
                raise CdlLiteralError('InvalidCdlValue', f'unknown numeric suffix {suffix!r}')
        else:
            scale = Fraction(1)
        try:
            exact_val = _decimal_string_to_fraction(mantissa, exp_text) * scale
        except ValueError as exc:
            raise CdlLiteralError('InvalidCdlValue', 'numeric literal exceeds decoder capacity') from exc
        if axis in CDL_POSITIVE_LENGTH_AXES:
            if exact_val <= 0:
                raise CdlLiteralError('InvalidCdlValue', f'{axis} must be positive')
            return exact_val, 'metres'
        if exact_val < 0:
            raise CdlLiteralError('InvalidCdlValue', f'{axis} must be nonnegative')
        unit_name = 'square_metres' if axis == 'area_metric' else ('metres' if axis == 'perimeter_metric' else 'dimensionless')
        return exact_val, unit_name

    raise CdlLiteralError('InvalidCdlValue', f'unsupported axis {axis}')


def strip_cdl_inline_comment(raw_line: str, dialect: CdlDialectSpec) -> str:
    """Strip inline $ comment (when enabled by dialect) without altering earlier columns."""
    if not dialect.inline_dollar:
        return raw_line
    for idx, ch in enumerate(raw_line):
        if ch == '$' and (idx == 0 or raw_line[idx - 1].isspace()):
            return raw_line[:idx]
    return raw_line


def reconstruct_cdl_logical_tokens(
    raw_lines: tuple[str, ...],
    line_numbers: tuple[int, ...],
    dialect: CdlDialectSpec,
) -> list[str]:
    """Reconstruct ordered tokens across one device's physical lines (handling + and $)."""
    tokens: list[str] = []
    for pos, line_no in enumerate(line_numbers):
        raw = raw_lines[line_no - 1]
        cleaned = strip_cdl_inline_comment(raw, dialect)
        if pos > 0:
            stripped = cleaned.lstrip(' \t')
            if not stripped.startswith('+'):
                raise ValueError('continuation line must start with +')
            cleaned = stripped[1:]
        tokens.extend(cleaned.split())
    return tokens


@dataclass(frozen=True)
class QueryDialectSpec:
    id: str
    is_legacy: bool
    charset: Literal['ascii', 'utf-8']
    line_endings: Literal['lf', 'crlf_or_lf']
    allow_blank_lines: bool
    allow_leading_trailing_whitespace: bool
    xref_format_version: int
    xref_header_prefix: str
    layout_system: str
    source_system: str
    generator_line_exact: str | None
    generator_line_prefix: str
    end_of_header: str
    net_summary_prefix: str
    identifier_charset: str
    net_names_command: str
    net_names_opener_precision_mode: Literal['fixed_20000', 'match_geometry_precision']
    net_names_section_header: str
    net_names_terminator: str
    device_command: str
    net_command: str
    request_device_intent: str
    request_net_intent: str
    info_header: str
    device_metadata_lines: int
    net_metadata_lines: int
    section_tuple: tuple[str, str, str]
    geometry_token: str
    vertex_count: int
    response_terminator: str
    raw_axis_order: tuple[str, str]
    precision: int
    raw_unit: str
    metres_per_unit: Fraction
    raw_tick_nm: Fraction

    @property
    def identifier_re(self) -> re.Pattern[str]:
        return identifier_pattern(self.identifier_charset)

    @property
    def polygon_line_stride(self) -> int:
        return 3 + self.vertex_count

    @property
    def net_names_expected_opener(self) -> str:
        val = 20000 if self.net_names_opener_precision_mode == 'fixed_20000' else self.precision
        return f'{self.net_names_command} {val}'


def resolve_query_dialect(dialect_payload: FrozenMap) -> QueryDialectSpec:
    schema_version = text(dialect_payload['schema_version'])
    geom = mapping(dialect_payload['geometry'])
    precision = integer(geom['precision'])
    axis_seq = sequence(geom['raw_axis_order'])
    axis_order = (text(axis_seq[0]), text(axis_seq[1]))
    raw_tick_nm = rational(geom['raw_tick_nm'])

    if schema_version == 'w004-calibre-like-dialect/2':
        return QueryDialectSpec(
            id=text(dialect_payload['id']),
            is_legacy=True,
            charset='ascii',
            line_endings='lf',
            allow_blank_lines=False,
            allow_leading_trailing_whitespace=False,
            xref_format_version=1,
            xref_header_prefix='# SVDB:',
            layout_system='GDSII',
            source_system='SPICE',
            generator_line_exact='# SVDB: Generated by Calibre LVS (synthetic fixture; not executed)',
            generator_line_prefix='# SVDB: Generated by Calibre LVS',
            end_of_header='# SVDB: End of header.',
            net_summary_prefix='%',
            identifier_charset='legacy_alnum',
            net_names_command='Net_Names',
            net_names_opener_precision_mode='fixed_20000',
            net_names_section_header='Nets:',
            net_names_terminator='END OF RESPONSE',
            device_command='Device_Info',
            net_command='Net_Shapes',
            request_device_intent='DEVICE INFO',
            request_net_intent='NET SHAPES',
            info_header='Info:',
            device_metadata_lines=2,
            net_metadata_lines=1,
            section_tuple=('1', '1', '0'),
            geometry_token='p',
            vertex_count=4,
            response_terminator='END OF RESPONSE',
            raw_axis_order=axis_order,
            precision=precision,
            raw_unit=text(geom['raw_unit']),
            metres_per_unit=Fraction(1, 1_000_000),
            raw_tick_nm=raw_tick_nm,
        )

    if schema_version == 'layauto-calibre-query-dialect/1':
        enc = mapping(dialect_payload['encoding'])
        xref = mapping(dialect_payload['xref'])
        nn = mapping(dialect_payload['net_names'])
        resp = mapping(dialect_payload['response'])
        sec = sequence(resp['section_tuple'])
        return QueryDialectSpec(
            id=text(dialect_payload['id']),
            is_legacy=False,
            charset=text(enc['charset']),  # type: ignore[arg-type]
            line_endings=text(enc['line_endings']),  # type: ignore[arg-type]
            allow_blank_lines=bool(enc['allow_blank_lines']),
            allow_leading_trailing_whitespace=bool(enc['allow_leading_trailing_whitespace']),
            xref_format_version=integer(xref['format_version']),
            xref_header_prefix=text(xref['header_prefix']),
            layout_system=text(xref['layout_system']),
            source_system=text(xref['source_system']),
            generator_line_exact=None,
            generator_line_prefix=text(xref['generator_line_prefix']),
            end_of_header=text(xref['end_of_header']),
            net_summary_prefix=text(xref['net_summary_prefix']),
            identifier_charset=text(xref['identifier_charset']),
            net_names_command=text(nn['command_token']),
            net_names_opener_precision_mode=text(nn['opener_precision_mode']),  # type: ignore[arg-type]
            net_names_section_header=text(nn['section_header']),
            net_names_terminator=text(nn['terminator']),
            device_command=text(resp['device_command_token']),
            net_command=text(resp['net_command_token']),
            request_device_intent=text(resp['request_device_intent']),
            request_net_intent=text(resp['request_net_intent']),
            info_header=text(resp['info_header']),
            device_metadata_lines=integer(resp['device_metadata_lines']),
            net_metadata_lines=integer(resp['net_metadata_lines']),
            section_tuple=(text(sec[0]), text(sec[1]), text(sec[2])),
            geometry_token=text(resp['geometry_token']),
            vertex_count=integer(resp['vertex_count']),
            response_terminator=text(resp['terminator']),
            raw_axis_order=axis_order,
            precision=precision,
            raw_unit=text(geom['raw_unit']),
            metres_per_unit=rational(geom['metres_per_unit']),
            raw_tick_nm=raw_tick_nm,
        )
    raise ValueError(f'unsupported query dialect schema: {schema_version}')
