"""Lossless reader for the declared flat GDSII BOUNDARY rectangle subset.

The stream state machine and REAL8 decoder are new code. No third-party float
geometry reader or fixture helper participates in runtime interpretation.
"""
from __future__ import annotations

import struct
from dataclasses import dataclass
from fractions import Fraction

from layauto_v2.domain.codec import FrozenMap, freeze_map
from layauto_v2.domain.evidence import SourceFile
from layauto_v2.domain.profile_dialects import (
    GdsCapabilitySpec, SUPPORTED_UNIT_CONTRACTS, resolve_gds_capability,
)
from layauto_v2.domain.results import Category, InputError
from ._access import exact, integer, mapping, sequence, string


@dataclass(frozen=True)
class _Record:
    kind: int
    dtype: int
    payload: bytes
    offset: int
    index: int


_NAMES = {0: 'HEADER', 1: 'BGNLIB', 2: 'LIBNAME', 3: 'UNITS', 4: 'ENDLIB',
          5: 'BGNSTR', 6: 'STRNAME', 7: 'ENDSTR', 8: 'BOUNDARY', 9: 'PATH',
          10: 'SREF', 11: 'AREF', 12: 'TEXT', 13: 'LAYER', 14: 'DATATYPE',
          15: 'WIDTH', 16: 'XY', 17: 'ENDEL', 21: 'NODE', 22: 'TEXTTYPE',
          23: 'PRESENTATION', 25: 'STRING', 26: 'STRANS', 27: 'MAG',
          28: 'ANGLE', 33: 'PATHTYPE', 43: 'PROPATTR', 44: 'PROPVALUE', 45: 'BOX'}
_LEGACY_SUPPORTED = {0, 1, 2, 3, 4, 5, 6, 7, 8, 13, 14, 16, 17}
_TEXT_SUBRECORDS = {12, 15, 22, 23, 25, 26, 27, 28, 33, 43, 44}


def _error(source: SourceFile, record: _Record, code: str, message: str,
           category: Category = 'parse') -> InputError:
    return InputError(category, code, message, source.ref(byte_offset=record.offset,
                                                        record_index=record.index))


def _records(source: SourceFile, limit: int, spec: GdsCapabilitySpec) -> tuple[_Record, ...]:
    supported = set(_LEGACY_SUPPORTED)
    if spec.text_policy == 'passthrough_readonly':
        supported |= _TEXT_SUBRECORDS
    records: list[_Record] = []
    offset = 0
    while offset < len(source.data):
        ref = source.ref(byte_offset=offset, record_index=len(records))
        if len(records) >= limit:
            raise InputError('parse', 'RecordLimitExceeded', 'GDS stream record limit exceeded', ref)
        if len(source.data) - offset < 4:
            raise InputError('parse', 'TruncatedGdsRecord', 'incomplete record header', ref)
        size, kind, dtype = struct.unpack('>HBB', source.data[offset:offset + 4])
        if size < 4 or size % 2:
            raise InputError('parse', 'InvalidGdsRecordLength', 'record length must be even and at least four', ref)
        if offset + size > len(source.data):
            raise InputError('parse', 'TruncatedGdsRecord', 'record payload exceeds source bytes', ref)
        record = _Record(kind, dtype, source.data[offset + 4:offset + size], offset, len(records))
        if kind not in supported:
            name = _NAMES.get(kind, f'0x{kind:02x}')
            raise _error(source, record, f'UnsupportedGdsElement:{name}',
                         f'{name} is outside {spec.id}', 'unsupported')
        records.append(record)
        offset += size
    return tuple(records)


def decode_real8(raw: bytes) -> Fraction:
    """Decode GDSII REAL8 directly from sign/exponent/mantissa bits."""
    if len(raw) != 8:
        raise ValueError('REAL8 must contain eight bytes')
    mantissa = int.from_bytes(raw[1:], 'big')
    if mantissa == 0:
        if raw != bytes(8):
            raise ValueError('noncanonical REAL8 zero')
        return Fraction(0)
    if raw[1] >> 4 == 0:
        raise ValueError('unnormalized REAL8 mantissa')
    exponent = (raw[0] & 0x7f) - 64
    power = Fraction(16 ** exponent) if exponent >= 0 else Fraction(1, 16 ** -exponent)
    return (-1 if raw[0] & 0x80 else 1) * Fraction(mantissa, 1 << 56) * power


def _bind_real8(source: SourceFile, record: _Record, raw: bytes,
                nominal: Fraction, field: str) -> FrozenMap:
    try:
        decoded = decode_real8(raw)
    except ValueError as exc:
        raise _error(source, record, 'InvalidGdsReal8', str(exc)) from exc
    exponent = (raw[0] & 0x7f) - 64
    power = Fraction(16 ** exponent) if exponent >= 0 else Fraction(1, 16 ** -exponent)
    ulp = power / (1 << 56)
    scaled = nominal / ulp
    floor = scaled.numerator // scaled.denominator
    remainder = scaled - floor
    nearest = floor + int(remainder > Fraction(1, 2) or
                          (remainder == Fraction(1, 2) and floor % 2 == 1))
    mantissa = int.from_bytes(raw[1:], 'big')
    if (nominal <= 0 or decoded <= 0 or not Fraction(1, 16) <= nominal / power < 1
            or abs(decoded - nominal) > ulp / 2 or mantissa != nearest):
        raise _error(source, record, 'UnitScaleMismatch',
                     f'{field} does not bind to nominal scale under nearest56 contract', 'binding')
    return freeze_map({'raw': raw, 'exact': decoded, 'nominal': nominal,
                       'encoding_delta': decoded - nominal, 'ulp': ulp,
                       'byte_offset': record.offset + 4 + (8 if field == 'metres_per_tick' else 0),
                       'record_index': record.index})


def _ascii_name(source: SourceFile, record: _Record) -> str:
    raw = record.payload
    if raw.endswith(b'\x00'):
        raw = raw[:-1]
    if not raw or b'\x00' in raw or any(v < 33 or v > 126 for v in raw):
        raise _error(source, record, 'InvalidGdsName', 'name must be nonempty printable ASCII with only final NUL padding')
    return raw.decode('ascii')


def _try_rectangle(record: _Record) -> tuple[tuple[tuple[int, int], ...], tuple[int, int, int, int]] | None:
    if len(record.payload) != 40:
        return None
    coords = struct.unpack('>10i', record.payload)
    xy = tuple((coords[i], coords[i + 1]) for i in range(0, 10, 2))
    corners = xy[:-1]
    xs, ys = {x for x, _ in corners}, {y for _, y in corners}
    edges = tuple((xy[i + 1][0] - xy[i][0], xy[i + 1][1] - xy[i][1]) for i in range(4))
    if (xy[0] != xy[-1] or len(set(corners)) != 4 or len(xs) != 2 or len(ys) != 2
            or any((dx == 0) == (dy == 0) for dx, dy in edges)
            or any((edges[i][0] == 0) == (edges[(i + 1) % 4][0] == 0) for i in range(4))):
        return None
    return xy, (min(xs), min(ys), max(xs), max(ys))


def _rectangle(source: SourceFile, record: _Record) -> tuple[tuple[tuple[int, int], ...], tuple[int, int, int, int]]:
    if len(record.payload) != 40:
        raise _error(source, record, 'UnsupportedNonrectangle', 'BOUNDARY requires five XY pairs including closure', 'unsupported')
    result = _try_rectangle(record)
    if result is None:
        raise _error(source, record, 'UnsupportedNonrectangle', 'polygon is not a closed axis-aligned rectangle', 'unsupported')
    return result


def _validate_polygon_xy(source: SourceFile, record: _Record) -> None:
    """Validate that a passthrough BOUNDARY XY record is a closed, non-degenerate polygon."""
    if len(record.payload) < 32 or len(record.payload) % 8 != 0:
        raise _error(source, record, 'InvalidGdsPolygon', 'BOUNDARY polygon requires at least four XY pairs including closure')
    count = len(record.payload) // 4
    coords = struct.unpack(f'>{count}i', record.payload)
    pts = tuple((coords[i], coords[i + 1]) for i in range(0, count, 2))
    if pts[0] != pts[-1]:
        raise _error(source, record, 'InvalidGdsPolygon', 'BOUNDARY polygon XY is not closed')
    ring = pts[:-1]
    if len(set(ring)) < 3:
        raise _error(source, record, 'InvalidGdsPolygon', 'BOUNDARY polygon requires at least three distinct vertices')
    twice_area = sum(x0 * y1 - x1 * y0 for (x0, y0), (x1, y1) in zip(ring, pts[1:]))
    if twice_area == 0:
        raise _error(source, record, 'InvalidGdsPolygon', 'BOUNDARY polygon has zero area')


def parse_gds(source: SourceFile, tech: FrozenMap) -> FrozenMap:
    """Parse every record, retaining original ticks and exact unit binding."""
    formats = mapping(tech['formats'])
    unit_contract = mapping(formats['unit_scale_contract'])
    try:
        spec = resolve_gds_capability(formats)
    except ValueError as exc:
        raise InputError('unsupported', 'UnsupportedGdsProfile', 'unimplemented GDS/unit profile', source.ref()) from exc
    if unit_contract['id'] not in SUPPORTED_UNIT_CONTRACTS:
        raise InputError('unsupported', 'UnsupportedGdsProfile', 'unimplemented GDS/unit profile', source.ref())
    if spec.is_legacy and unit_contract['id'] != 'toy_gds_real8_nm/1':
        raise InputError('unsupported', 'UnsupportedGdsProfile', 'unimplemented GDS/unit profile', source.ref())
    records = _records(source, integer(mapping(formats['limits'])['max_records']), spec)
    layer_map: dict[tuple[int, int], tuple[str, str]] = {}
    for item in sequence(mapping(tech['drawn'])['layers']):
        layer = mapping(item)
        declared_key = mapping(layer['stream_key'])
        if declared_key['element'] == 'BOUNDARY':
            stream_key = (integer(declared_key['layer']), integer(declared_key['datatype']))
            if stream_key in layer_map:
                raise InputError('config', 'DuplicateStreamKey', 'duplicate BOUNDARY stream key', source.ref())
            layer_map[stream_key] = (string(layer['name']), string(layer['role']))
    cursor = 0

    def take(kind: int, dtype: int, size: int | None = None) -> _Record:
        nonlocal cursor
        if cursor >= len(records):
            raise InputError('parse', 'TruncatedGdsStructure', f'missing {_NAMES[kind]}',
                             source.ref(byte_offset=len(source.data), record_index=cursor))
        rec = records[cursor]
        if rec.kind != kind:
            raise _error(source, rec, 'InvalidGdsStructure', f'expected {_NAMES[kind]}, got {_NAMES[rec.kind]}')
        if rec.dtype != dtype or (size is not None and len(rec.payload) != size):
            raise _error(source, rec, 'InvalidGdsRecordType', f'invalid {_NAMES[kind]} data type or payload size')
        cursor += 1
        return rec

    version = take(0, 2, 2)
    stream_version = struct.unpack('>h', version.payload)[0]
    if stream_version not in spec.allowed_versions:
        raise _error(source, version, 'UnsupportedGdsVersion', 'stream version differs from profile', 'unsupported')
    lib_dates = take(1, 2, 24)
    library = _ascii_name(source, take(2, 6))
    units_record = take(3, 5, 16)
    first = exact(unit_contract['gds_units_first_nominal'])
    second = exact(unit_contract['nominal_tick_m'])
    if first <= 0 or second / first != exact(unit_contract['nominal_user_unit_m']):
        raise _error(source, units_record, 'UnitScaleMismatch', 'inconsistent nominal user/tick ratio', 'binding')
    units = {'contract': unit_contract['id'],
             'user_units_per_tick': _bind_real8(source, units_record, units_record.payload[:8], first, 'user_units_per_tick'),
             'metres_per_tick': _bind_real8(source, units_record, units_record.payload[8:], second, 'metres_per_tick')}
    cell_dates = take(5, 2, 24)
    top = _ascii_name(source, take(6, 6))
    elements: list[dict[str, object]] = []
    passthrough_records: list[dict[str, object]] = []
    while cursor < len(records) and records[cursor].kind in (8, 12):
        if records[cursor].kind == 8:
            boundary = take(8, 0, 0)
            layer_rec, datatype_rec = take(13, 2, 2), take(14, 2, 2)
            layer_num, datatype = struct.unpack('>h', layer_rec.payload)[0], struct.unpack('>h', datatype_rec.payload)[0]
            key = (layer_num, datatype)
            xy_rec = take(16, 3)
            if len(xy_rec.payload) < 8 or len(xy_rec.payload) % 8 != 0:
                raise _error(source, xy_rec, 'InvalidGdsRecordType', 'invalid BOUNDARY XY payload size')
            end = take(17, 0, 0)
            raw_length = end.offset + 4 - boundary.offset
            raw_slice = source.data[boundary.offset:boundary.offset + raw_length]
            if key not in layer_map:
                if (spec.unknown_stream_key_policy == 'passthrough_readonly'
                        and ('BOUNDARY', layer_num, datatype) in spec.passthrough_stream_keys):
                    _validate_polygon_xy(source, xy_rec)
                    passthrough_records.append({
                        'kind': 'UNKNOWN_STREAM_KEY', 'element': 'BOUNDARY',
                        'layer': layer_num, 'subtype': datatype,
                        'raw_bytes': raw_slice, 'byte_offset': boundary.offset,
                        'record_index': boundary.index, 'record_count': 5,
                        'byte_length': raw_length, 'text_string': None,
                    })
                    continue
                raise _error(source, layer_rec, 'UnknownStreamKey', f'undeclared BOUNDARY layer/datatype {key}', 'unsupported')
            canonical_layer, role = layer_map[key]
            rect_result = _try_rectangle(xy_rec)
            if rect_result is None:
                if spec.nonrectangle_policy == 'passthrough_readonly_nonconductor' and role == 'marker':
                    _validate_polygon_xy(source, xy_rec)
                    passthrough_records.append({
                        'kind': 'NONRECT_BOUNDARY', 'element': 'BOUNDARY',
                        'layer': layer_num, 'subtype': datatype,
                        'raw_bytes': raw_slice, 'byte_offset': boundary.offset,
                        'record_index': boundary.index, 'record_count': 5,
                        'byte_length': raw_length, 'text_string': None,
                    })
                    continue
                _rectangle(source, xy_rec)
                raise AssertionError('unreachable')
            xy, bbox = rect_result
            elements.append({'element': 'BOUNDARY', 'layer': layer_num, 'datatype': datatype,
                             'canonical_layer': canonical_layer, 'xy': xy, 'bbox': bbox,
                             'byte_offset': boundary.offset, 'record_index': boundary.index,
                             'xy_byte_offset': xy_rec.offset + 4, 'xy_record_index': xy_rec.index,
                             'byte_length': raw_length})
        else:
            # TEXT element (only reachable when spec.text_policy == 'passthrough_readonly')
            start_rec = take(12, 0, 0)
            layer_rec = take(13, 2, 2)
            texttype_rec = take(22, 2, 2)
            layer_num = struct.unpack('>h', layer_rec.payload)[0]
            texttype = struct.unpack('>h', texttype_rec.payload)[0]
            # Strict GDSII TEXT optional body sub-records in canonical order:
            # [PRESENTATION] [PATHTYPE] [WIDTH] [STRANS [MAG] [ANGLE]]
            if cursor < len(records) and records[cursor].kind == 23:
                take(23, 1, 2)  # PRESENTATION (BIT_ARRAY, 2 bytes)
            if cursor < len(records) and records[cursor].kind == 33:
                pt_rec = take(33, 2, 2)  # PATHTYPE (INT2, 2 bytes)
                if struct.unpack('>h', pt_rec.payload)[0] not in (0, 1, 2, 4):
                    raise _error(source, pt_rec, 'InvalidGdsRecordType', 'invalid TEXT PATHTYPE value')
            if cursor < len(records) and records[cursor].kind == 15:
                take(15, 3, 4)  # WIDTH (INT4, 4 bytes)
            if cursor < len(records) and records[cursor].kind == 26:
                take(26, 1, 2)  # STRANS (BIT_ARRAY, 2 bytes)
                if cursor < len(records) and records[cursor].kind == 27:
                    mag_rec = take(27, 5, 8)  # MAG (REAL8, 8 bytes, positive)
                    try:
                        mag_val = decode_real8(mag_rec.payload)
                    except ValueError as exc:
                        raise _error(source, mag_rec, 'InvalidGdsReal8', str(exc)) from exc
                    if mag_val <= 0:
                        raise _error(source, mag_rec, 'InvalidGdsRecordType', 'TEXT MAG must be positive')
                if cursor < len(records) and records[cursor].kind == 28:
                    ang_rec = take(28, 5, 8)  # ANGLE (REAL8, 8 bytes)
                    try:
                        decode_real8(ang_rec.payload)
                    except ValueError as exc:
                        raise _error(source, ang_rec, 'InvalidGdsReal8', str(exc)) from exc
            take(16, 3, 8)
            string_rec = take(25, 6)
            if len(string_rec.payload) > 512:
                raise _error(source, string_rec, 'InvalidGdsRecordType', 'TEXT STRING exceeds 512-byte GDSII limit')
            raw_text = string_rec.payload[:-1] if string_rec.payload.endswith(b'\x00') else string_rec.payload
            if b'\x00' in raw_text or any(v < 32 or v > 126 for v in raw_text):
                raise _error(source, string_rec, 'InvalidGdsName', 'TEXT STRING must be printable ASCII without embedded NUL')
            try:
                decoded_text = raw_text.decode('ascii')
            except UnicodeDecodeError as exc:
                raise _error(source, string_rec, 'InvalidGdsName', 'TEXT STRING must be ASCII') from exc
            while cursor < len(records) and records[cursor].kind == 43:
                take(43, 2, 2)  # PROPATTR (INT2, 2 bytes)
                pv_rec = take(44, 6)  # PROPVALUE (STRING, required pair)
                if len(pv_rec.payload) > 128:
                    raise _error(source, pv_rec, 'InvalidGdsRecordType', 'PROPVALUE exceeds 128-byte GDSII limit')
                pv_raw = pv_rec.payload[:-1] if pv_rec.payload.endswith(b'\x00') else pv_rec.payload
                if b'\x00' in pv_raw or any(v < 32 or v > 126 for v in pv_raw):
                    raise _error(source, pv_rec, 'InvalidGdsName', 'PROPVALUE must be printable ASCII without embedded NUL')
            end = take(17, 0, 0)
            raw_length = end.offset + 4 - start_rec.offset
            raw_slice = source.data[start_rec.offset:start_rec.offset + raw_length]
            passthrough_records.append({
                'kind': 'TEXT', 'element': 'TEXT',
                'layer': layer_num, 'subtype': texttype,
                'raw_bytes': raw_slice, 'byte_offset': start_rec.offset,
                'record_index': start_rec.index, 'record_count': end.index - start_rec.index + 1,
                'byte_length': raw_length, 'text_string': decoded_text,
            })
    take(7, 0, 0)
    if cursor < len(records) and records[cursor].kind == 5:
        raise _error(source, records[cursor], 'UnsupportedGdsHierarchy', 'additional cells are outside flat single-cell profile', 'unsupported')
    take(4, 0, 0)
    if cursor != len(records):
        raise _error(source, records[cursor], 'TrailingGdsRecords', 'records follow ENDLIB')
    payload: dict[str, object] = {
        'schema_version': 'layauto-gds-evidence/1', 'top': top,
        'library': library, 'library_timestamps': lib_dates.payload,
        'cell_timestamps': cell_dates.payload, 'elements': elements,
        'units': units, 'stream_record_count': len(records),
        'source': {'uri': source.uri, 'sha256': source.sha256},
        'raw_document': source.data,
    }
    if not spec.is_legacy:
        payload['stream_version'] = stream_version
        payload['passthrough_records'] = passthrough_records
    return freeze_map(payload)
