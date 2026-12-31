"""Complete-consumption parser for declared Calibre query text grammars."""
from __future__ import annotations

import re
from dataclasses import dataclass
from fractions import Fraction
from typing import NoReturn

from layauto_v2.domain.codec import FrozenMap, freeze_map
from layauto_v2.domain.evidence import SourceFile
from layauto_v2.domain.profile_dialects import LEGACY_IDENTIFIER_RE, QueryDialectSpec
from layauto_v2.domain.results import Category, InputError

_INTEGER = re.compile(r'(?:0|-?[1-9][0-9]*)\Z')


@dataclass(frozen=True)
class Text:
    source: SourceFile
    lines: tuple[str, ...]
    line_numbers: tuple[int, ...] = ()

    def __post_init__(self) -> None:
        if not self.line_numbers and self.lines:
            object.__setattr__(self, 'line_numbers', tuple(range(1, len(self.lines) + 1)))

    @classmethod
    def read(cls, source: SourceFile, max_bytes: int, dialect: QueryDialectSpec | None = None) -> Text:
        if len(source.data) > max_bytes:
            raise InputError('parse', 'InputSizeLimit', f'text exceeds {max_bytes} bytes', source.ref())
        charset = 'ascii' if dialect is None else dialect.charset
        line_endings = 'lf' if dialect is None else dialect.line_endings
        allow_blank = False if dialect is None else dialect.allow_blank_lines
        allow_ws = False if dialect is None else dialect.allow_leading_trailing_whitespace
        try:
            decoded = source.data.decode(charset)
        except UnicodeDecodeError as exc:
            raise InputError('parse', 'RawEncoding', f'query dialect requires {charset.upper()}', source.ref(byte_offset=exc.start)) from exc
        if line_endings == 'lf':
            if not decoded.endswith('\n') or '\r' in decoded or any(ord(char) < 32 and char not in ('\t', '\n') for char in decoded):
                raise InputError('parse', 'RawEncoding', 'query dialect requires LF and final LF', source.ref())
            raw_lines = decoded[:-1].split('\n')
        else:
            if not decoded.endswith('\n') or any(ord(char) < 32 and char not in ('\t', '\n', '\r') for char in decoded):
                raise InputError('parse', 'RawEncoding', 'query dialect requires newline-terminated text', source.ref())
            text_norm = decoded.replace('\r\n', '\n')
            if '\r' in text_norm:
                raise InputError('parse', 'RawEncoding', 'bare carriage return in query text', source.ref())
            raw_lines = text_norm[:-1].split('\n')
        lines: list[str] = []
        line_numbers: list[int] = []
        for index, line in enumerate(raw_lines):
            if not line:
                if not allow_blank:
                    raise InputError('parse', 'RawEncoding', 'blank or padded query record', source.ref(line=index + 1))
                continue
            if line.strip() != line:
                if not allow_ws:
                    raise InputError('parse', 'RawEncoding', 'blank or padded query record', source.ref(line=index + 1))
                line = line.strip()
                if not line and not allow_blank:
                    raise InputError('parse', 'RawEncoding', 'blank or padded query record', source.ref(line=index + 1))
                if not line:
                    continue
            lines.append(line)
            line_numbers.append(index + 1)
        if not lines:
            raise InputError('parse', 'RawEncoding', 'empty query capture', source.ref(line=1))
        return cls(source, tuple(lines), tuple(line_numbers))

    def physical_line(self, index: int) -> int:
        return self.line_numbers[index] if index < len(self.line_numbers) else index + 1

    def fail(self, code: str, message: str, index: int = 0, category: Category = 'parse') -> NoReturn:
        raise InputError(category, code, message, self.source.ref(line=self.physical_line(index)))

    def location(self, index: int, token: int | None = None) -> FrozenMap:
        line = self.lines[index]
        return freeze_map({'path': self.source.uri, 'sha256': self.source.sha256,
                           'line_1based': self.physical_line(index), 'token_0based': token,
                           'lexeme': line if token is None else line.split()[token]})

    def require(self, index: int, expected: str, code: str) -> None:
        if index >= len(self.lines) or self.lines[index] != expected:
            self.fail(code, f'expected {expected!r}', min(index, len(self.lines) - 1))


def identifier(text: Text, token: str, index: int, dialect: QueryDialectSpec | None = None) -> str:
    pattern = LEGACY_IDENTIFIER_RE if dialect is None else dialect.identifier_re
    if not pattern.fullmatch(token):
        text.fail('InvalidIdentity', f'unsupported identifier {token!r}', index)
    return token


def unsigned(text: Text, token: str, index: int, code: str = 'InvalidCount') -> int:
    if not token.isascii() or not token.isdecimal() or (len(token) > 1 and token[0] == '0'):
        text.fail(code, f'expected unsigned integer, got {token!r}', index)
    try:
        return int(token)
    except ValueError as exc:
        raise InputError('parse', code, 'integer exceeds interpreter digit limit', text.source.ref(line=index + 1)) from exc


@dataclass(frozen=True)
class XrefRow:
    layout: str
    source: str
    swapped: bool
    line: int


@dataclass(frozen=True)
class Xref:
    text: Text
    layout_top: str
    source_top: str
    layout_pin_count: int
    source_pin_count: int
    rows: tuple[XrefRow, ...]


def parse_xref(text: Text, kind: str, max_records: int, dialect: QueryDialectSpec | None = None) -> Xref:
    title, abbreviation = ('Instance', 'ixf') if kind == 'instance' else ('Net', 'nxf')
    prefix = '# SVDB:' if dialect is None else dialect.xref_header_prefix
    fmt_ver = 1 if dialect is None else dialect.xref_format_version
    layout_sys = 'GDSII' if dialect is None else dialect.layout_system
    source_sys = 'SPICE' if dialect is None else dialect.source_system
    end_hdr = '# SVDB: End of header.' if dialect is None else dialect.end_of_header
    net_prefix = '%' if dialect is None else dialect.net_summary_prefix
    text.require(0, f'{prefix} {title} Cross Reference ({abbreviation}) (File format {fmt_ver})', 'XrefHeader')
    if len(text.lines) < 8:
        text.fail('XrefHeader', 'incomplete xref header')
    prefixes = (f'{prefix} Layout Primary ', f'{prefix} Source Primary ')
    tops: list[str] = []
    for index, pfx in enumerate(prefixes, 1):
        if not text.lines[index].startswith(pfx):
            text.fail('XrefHeader', f'missing {pfx}', index)
        tops.append(identifier(text, text.lines[index][len(pfx):], index, dialect))
    text.require(3, f'{prefix} Layout system: {layout_sys}', 'XrefHeader')
    text.require(4, f'{prefix} Source system: {source_sys}', 'XrefHeader')
    if dialect is None or dialect.generator_line_exact is not None:
        exact_gen = '# SVDB: Generated by Calibre LVS (synthetic fixture; not executed)' if dialect is None else dialect.generator_line_exact
        assert exact_gen is not None
        text.require(5, exact_gen, 'XrefHeader')
    else:
        if not text.lines[5].startswith(dialect.generator_line_prefix):
            text.fail('XrefHeader', f'expected generator line starting with {dialect.generator_line_prefix!r}', 5)
    text.require(6, end_hdr, 'XrefHeader')
    summary = text.lines[7].split()
    if kind == 'net':
        if not summary or summary.pop(0) != net_prefix:
            text.fail('XrefSummary', f'net xref requires {net_prefix} summary prefix', 7)
    if len(summary) != 4:
        text.fail('XrefSummary', 'expected two top/pin-count pairs', 7)
    if summary[0] != tops[0] or summary[2] != tops[1]:
        text.fail('TopBindingMismatch', 'xref summary disagrees with its header', 7, 'binding')
    counts = (unsigned(text, summary[1], 7), unsigned(text, summary[3], 7))
    if len(text.lines) - 8 > max_records:
        text.fail('RecordLimit', f'xref exceeds {max_records} rows', 8)
    rows: list[XrefRow] = []
    seen: set[str] = set()
    for index in range(8, len(text.lines)):
        tokens = text.lines[index].split()
        if len(tokens) not in ((4, 5) if kind == 'instance' else (4,)):
            text.fail('InvalidXrefRecord', 'invalid xref column count', index)
        if tokens[0] != '0' or tokens[2] != '0':
            text.fail('UnsupportedNamespace', 'only flat namespace index zero is supported', index, 'unsupported')
        layout = identifier(text, tokens[1], index, dialect)
        source_name = identifier(text, tokens[3], index, dialect)
        if layout in seen:
            text.fail('DuplicateQueryIdentity', f'duplicate layout identity {layout}', index)
        seen.add(layout)
        swapped = len(tokens) == 5
        if swapped and tokens[4] != 'X':
            text.fail('UnsupportedSwapToken', 'only optional X is supported', index, 'unsupported')
        rows.append(XrefRow(layout, source_name, swapped, index))
    return Xref(text, tops[0], tops[1], counts[0], counts[1], tuple(rows))


@dataclass(frozen=True)
class NetNames:
    text: Text
    names: tuple[str, ...]
    opener: str
    timestamp: str


def parse_net_names(text: Text, max_records: int, dialect: QueryDialectSpec | None = None) -> NetNames:
    terminator = 'END OF RESPONSE' if dialect is None else dialect.net_names_terminator
    opener_line = 'Net_Names 20000' if dialect is None else dialect.net_names_expected_opener
    section_hdr = 'Nets:' if dialect is None else dialect.net_names_section_header
    if text.lines[-1] != terminator:
        text.fail('MissingTerminator', f'NET NAMES must terminate at {terminator}', len(text.lines) - 1)
    text.require(0, opener_line, 'InvalidNetNamesHeader')
    text.require(1, section_hdr, 'InvalidNetNamesHeader')
    if len(text.lines) < 4:
        text.fail('InvalidNetNamesHeader', 'NET NAMES count header missing')
    fields = text.lines[2].split(maxsplit=3)
    if len(fields) != 4 or fields[:2] != ['0', '0']:
        text.fail('InvalidNetNamesHeader', 'expected 0 0 count timestamp', 2)
    count = unsigned(text, fields[2], 2)
    if count != len(text.lines) - 4:
        text.fail('CountMismatch', 'NET NAMES count disagrees with consumed name rows', 2)
    if count > max_records:
        text.fail('RecordLimit', f'NET NAMES exceeds {max_records} rows', 2)
    names = tuple(identifier(text, name, index, dialect) for index, name in enumerate(text.lines[3:-1], 3))
    if len(set(names)) != len(names):
        text.fail('DuplicateNetName', 'NET NAMES contains duplicate names', 3)
    return NetNames(text, names, text.lines[0].split()[1], fields[3])


@dataclass(frozen=True)
class Polygon:
    layer: str
    layer_line: int
    section_line: int
    vertex_line: int
    points: tuple[tuple[int, int], ...]
    vertices: tuple[tuple[Fraction, Fraction], ...]


@dataclass(frozen=True)
class Response:
    text: Text
    precision: int
    metadata_lines: tuple[int, ...]
    polygons: tuple[Polygon, ...]
    timestamp: str


def parse_response(text: Text, kind: str, precision: int, tick_nm: Fraction,
                   max_records: int, dialect: QueryDialectSpec | None = None) -> Response:
    terminator = 'END OF RESPONSE' if dialect is None else dialect.response_terminator
    expected = (('Device_Info' if dialect is None else dialect.device_command)
                if kind == 'device_regions'
                else ('Net_Shapes' if dialect is None else dialect.net_command))
    info_hdr = 'Info:' if dialect is None else dialect.info_header
    expected_meta = ((2 if dialect is None else dialect.device_metadata_lines)
                     if kind == 'device_regions'
                     else (1 if dialect is None else dialect.net_metadata_lines))
    sec_tuple = ['1', '1', '0'] if dialect is None else list(dialect.section_tuple)
    geom_tok = 'p' if dialect is None else dialect.geometry_token
    vertex_count = 4 if dialect is None else dialect.vertex_count
    axis_order = ('y', 'x') if dialect is None else dialect.raw_axis_order
    stride = 3 + vertex_count

    if text.lines[-1] != terminator:
        text.fail('MissingTerminator', f'query response must terminate at {terminator}', len(text.lines) - 1)
    opener = text.lines[0].split()
    if len(opener) != 2 or opener[0] != expected:
        text.fail('DialectDrift', f'expected {expected} precision')
    actual_precision = unsigned(text, opener[1], 0, 'UnitBindingMismatch')
    if actual_precision != precision or actual_precision <= 0:
        text.fail('UnitBindingMismatch', 'response precision disagrees with bound dialect', 0, 'binding')
    text.require(1, info_hdr, 'ResponseHeader')
    if len(text.lines) < 4:
        text.fail('ResponseHeader', 'response count header missing')
    fields = text.lines[2].split(maxsplit=3)
    if len(fields) != 4 or fields[:2] != ['0', '0']:
        text.fail('ResponseHeader', 'expected 0 0 metadata-count timestamp', 2)
    count = unsigned(text, fields[2], 2)
    if count != expected_meta:
        text.fail('MetadataCountMismatch', 'metadata count unsupported by declared response kind', 2)
    if len(text.lines) <= 3 + count:
        text.fail('MetadataCountMismatch', 'truncated metadata', 2)
    if kind == 'device_regions':
        unsigned(text, text.lines[3], 3, 'DeviceMetadataDrift')
    metadata_lines = tuple(range(3, 3 + count))
    index = 2 + count
    polygons: list[Polygon] = []
    while index < len(text.lines) - 1:
        if len(polygons) >= max_records:
            text.fail('RecordLimit', f'response exceeds {max_records} polygons', index)
        layer = identifier(text, text.lines[index], index, dialect)
        if index + stride > len(text.lines) - 1:
            text.fail('TruncatedPolygon', 'incomplete polygon section', index)
        section = text.lines[index + 1].split(maxsplit=3)
        if len(section) != 4 or section[:3] != sec_tuple:
            text.fail('OpaqueSectionHeaderDrift', 'unsupported opaque section tuple', index + 1)
        geometry = text.lines[index + 2].split()
        if not geometry or geometry[0] != geom_tok:
            text.fail('UnsupportedGeometryToken', f'only polygon geometry token {geom_tok} is supported', index + 2, 'unsupported')
        if geometry != [geom_tok, '1', str(vertex_count)]:
            text.fail('UnsupportedPolygon', 'only one four-vertex polygon is supported', index + 2, 'unsupported')
        points: list[tuple[int, int]] = []
        for line_index in range(index + 3, index + stride):
            tokens = text.lines[line_index].split()
            if len(tokens) != 2 or any(_INTEGER.fullmatch(token) is None for token in tokens):
                text.fail('InvalidCoordinate', 'expected exact integer coordinate pair', line_index)
            try:
                v0, v1 = int(tokens[0]), int(tokens[1])
            except ValueError as exc:
                raise InputError('parse', 'InvalidCoordinate', 'integer exceeds interpreter digit limit', text.source.ref(line=line_index + 1)) from exc
            x, y = (v0, v1) if axis_order == ('x', 'y') else (v1, v0)
            points.append((x, y))
        xs, ys = {x for x, _ in points}, {y for _, y in points}
        if len(set(points)) != 4 or len(xs) != 2 or len(ys) != 2 or any(
            (points[i][0] == points[(i + 1) % 4][0]) == (points[i][1] == points[(i + 1) % 4][1])
            for i in range(4)
        ):
            text.fail('UnsupportedNonrectangle', 'polygon is not a lossless axis-aligned rectangle', index + 3, 'unsupported')
        vertices = tuple((x * tick_nm, y * tick_nm) for x, y in points)
        polygons.append(Polygon(layer, index, index + 1, index + 3, tuple(points), vertices))
        index += stride
    if not polygons:
        text.fail('ResponseShapeCountMismatch', 'response requires geometry', index)
    return Response(text, actual_precision, metadata_lines, tuple(polygons), fields[3])
