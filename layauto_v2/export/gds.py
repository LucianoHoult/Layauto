"""Serialize the published flat BOUNDARY records at the selected exact output tick."""
from __future__ import annotations

import struct
from fractions import Fraction

from layauto_v2.domain.artifacts import ExportError
from layauto_v2.domain.codec import FrozenMap, digest, rational
from layauto_v2.domain.geometry import Rect, StreamLayerKey, UnitBinding, integer, mapping, sequence, text
from layauto_v2.domain.publication import BaselineSnapshot
from layauto_v2.domain.source_location import ref_from_location
from .facts import at


def _record(kind: int, dtype: int = 0, data: bytes = b'') -> bytes:
    if len(data) % 2:
        data += b'\0'
    return struct.pack('>HBB', len(data) + 4, kind, dtype) + data


def _real8(value: Fraction) -> bytes:
    """Nearest-even 56-bit mantissa for a positive, normally representable scale."""
    if not Fraction(16) ** -65 <= value < 16**63:
        raise ValueError('nominal unit outside the normal GDS REAL8 range')
    exponent = 0
    while value >= 1:
        value /= 16
        exponent += 1
    while value < Fraction(1, 16):
        value *= 16
        exponent -= 1
    mantissa = round(value * (1 << 56))
    if mantissa == 1 << 56:
        # The selected equivalence contract requires the nominal normal exponent.
        raise ValueError('nearest REAL8 falls outside the nominal unit exponent')
    return bytes([exponent + 64]) + mantissa.to_bytes(7, 'big')


def _output_coordinate(coordinate: int, ratio: Fraction, location: str) -> int:
    ticks = coordinate * ratio
    if ticks.denominator != 1:
        raise ExportError('OutputCoordinateNotRepresentable', location, f'{ticks} is not an integer output tick')
    if not -(1 << 31) <= ticks.numerator < (1 << 31):
        raise ExportError('OutputCoordinateOverflow', location, f'{ticks} is outside signed 32-bit XY')
    return ticks.numerator


def _boundaries(snapshot: BaselineSnapshot, geometry: FrozenMap, top: str,
                units: UnitBinding, tick_nm: Fraction) -> list[bytes]:
    with at('/layers'):
        layers = mapping(snapshot.state['layers'])
    policies = {}
    for name, layer in layers.items():
        with at('/layers/' + name + '/policy'):
            policy = mapping(mapping(layer)['policy'])
            declaration = mapping(policy['declaration'])
            if declaration['lifecycle'] not in ('frame_static', 'preserve_drawn'):
                raise ValueError('unsupported drawn geometry lifecycle')
            if declaration['name'] != name:
                raise ValueError('mismatched canonical layer name')
            key = mapping(declaration['stream_key'])
            stream = StreamLayerKey(text(key['element']), integer(key['layer']), integer(key['datatype']))
            policies[name] = (stream, text(declaration['purpose']), digest(policy))

    with at('/geometry'):
        records = mapping(geometry['records'])
        if not records:
            raise ValueError('no published drawn records')
    ratio = units.canonical_tick_nm / tick_nm
    unit_ref = units.ref.to_value()
    boundaries = []
    for record_id, value in records.items():
        location = '/geometry/records/' + record_id
        with at(location):
            row = mapping(value)
            if row['top'] != top or row['id'] != record_id or row['unit_ref'] != unit_ref:
                raise ValueError('record identity, cell or unit differs from its owner')
            stream, purpose, policy_digest = policies[text(row['layer'])]
            if (row['stream_key'] != stream.to_value() or row['purpose'] != purpose
                    or mapping(row['policy_ref'])['sha256'] != policy_digest):
                raise ValueError('drawn record differs from its layer declaration')
            rect = Rect(*(integer(v) for v in sequence(row['rect'])))
            # Preserve the recorded starting vertex and winding. Each vertex must
            # still belong to this committed canonical rectangle at the source scale.
            points = []
            for pair in sequence(row['raw_xy']):
                x, y = sequence(pair)
                points.append((units.source_to_canonical(integer(x)), units.source_to_canonical(integer(y))))
            corners = {(x, y) for x in (rect.x0, rect.x1) for y in (rect.y0, rect.y1)}
            if (len(points) != 5 or points[0] != points[-1] or set(points[:4]) != corners
                    or any(a != c and b != d for (a, b), (c, d) in zip(points, points[1:]))):
                raise ValueError('preserved BOUNDARY XY disagrees with canonical rectangle')
            xy = [_output_coordinate(v, ratio, location + '/rect') for point in points for v in point]
            boundaries.append(_record(8) + _record(13, 2, struct.pack('>h', stream.layer))
                              + _record(14, 2, struct.pack('>h', stream.datatype))
                              + _record(16, 3, struct.pack('>10i', *xy)) + _record(17))
    return sorted(boundaries)


def encode_gds(snapshot: BaselineSnapshot, formats: FrozenMap, policy: FrozenMap) -> bytes:
    """Emit deterministic GDSII for the checked single-cell geometry capability."""
    from layauto_v2.domain.profile_dialects import SUPPORTED_UNIT_CONTRACTS, resolve_gds_capability
    with at('/tech/formats/geometry_capability'):
        capability = mapping(formats['geometry_capability'])
        if capability['stream'] != 'GDSII':
            raise ValueError('unsupported stream capability')
        cap_spec = resolve_gds_capability(formats)
        if cap_spec.is_legacy and (capability['version'] != 600 or capability['supported_elements'] != ('BOUNDARY',)):
            raise ValueError('unsupported stream capability')
    with at('/geometry'):
        geometry = mapping(snapshot.state['geometry'])
        top = text(geometry['top'])
        name = top.encode('ascii')
        if len(name) > 65530 or any(v < 33 or v > 126 for v in name):
            raise ValueError('top name outside the declared stream subset')
    with at('/geometry/units'):
        declared = mapping(geometry['units'])
        units = UnitBinding(mapping(declared['contract']), mapping(declared['encoded']),
                            ref_from_location(mapping(declared['source'])))
        if units.contract != formats['unit_scale_contract'] or units.contract['id'] not in SUPPORTED_UNIT_CONTRACTS:
            raise ValueError('snapshot and frozen tech unit contracts differ or are unsupported')
    with at('/policies/export_policy'):
        from layauto_v2.domain.tech_roles import exact_nm
        if policy['unit_equivalence_contract'] != units.contract['id'] or policy['rounding'] != 'forbidden':
            raise ValueError('export policy does not bind the exact unit contract')
        tick_nm = Fraction(exact_nm(policy['gds_tick_nm']))
        metres = tick_nm / 1_000_000_000
        scale = _real8(metres / rational(units.contract['nominal_user_unit_m'])) + _real8(metres)
    boundaries = _boundaries(snapshot, geometry, top, units, tick_nm)
    passthrough_chunks: list[bytes] = []
    if not cap_spec.is_legacy:
        header_version = (
            integer(geometry['stream_version'])
            if cap_spec.output_version == 'preserve_source'
            else cap_spec.output_version
        )
        if header_version not in cap_spec.allowed_versions:
            raise ValueError('output GDS version is outside allowed_versions')
        passthrough_seq = sequence(geometry.get('passthrough_records', ()))
        if passthrough_seq and tick_nm != units.nominal_tick_m * 1_000_000_000:
            raise ExportError(
                'OutputCoordinateNotRepresentable',
                '/policies/export_policy/gds_tick_nm',
                'passthrough records cannot be exported across differing GDS output tick',
            )
        for item in passthrough_seq:
            prow = mapping(item)
            raw_bytes = prow['raw_bytes']
            if type(raw_bytes) is not bytes:
                raise ValueError('passthrough record requires raw bytes')
            passthrough_chunks.append(raw_bytes)
        passthrough_chunks.sort()
    else:
        header_version = 600
    # Library label and creation/modification dates are serializer metadata.
    dates = struct.pack('>12h', *(2000, 1, 1, 0, 0, 0) * 2)
    return b''.join((_record(0, 2, struct.pack('>h', header_version)), _record(1, 2, dates),
                     _record(2, 6, b'LAYAUTO'), _record(3, 5, scale), _record(5, 2, dates),
                     _record(6, 6, name), *boundaries, *passthrough_chunks, _record(7), _record(4)))
