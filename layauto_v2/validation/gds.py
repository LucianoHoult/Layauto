"""Compare independently decoded single-cell BOUNDARY records in physical units."""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from fractions import Fraction

from layauto_v2.domain.codec import FrozenMap, rational
from layauto_v2.domain.evidence import SourceFile
from layauto_v2.domain.geometry import integer, mapping, sequence, text
from layauto_v2.domain.results import InputError
from layauto_v2.importers.gds import parse_gds
from .binding import ValidationInputs
from .result import CheckProblem


@dataclass(frozen=True, order=True)
class _Boundary:
    layer: int
    datatype: int
    bbox_nm: tuple[Fraction, ...]
    xy_nm: tuple[tuple[Fraction, ...], ...]

    def describe(self) -> dict[str, object]:
        geometry: dict[str, object] = {
            'layer': self.layer, 'datatype': self.datatype, 'bbox_nm': [str(v) for v in self.bbox_nm],
        }
        if self.xy_nm:
            geometry['xy_nm'] = [[str(v) for v in point] for point in self.xy_nm]
        return geometry


def _scaled(coordinates: object, tick_nm: Fraction) -> tuple[Fraction, ...]:
    return tuple(integer(value) * tick_nm for value in sequence(coordinates))


def _points(xy: object, tick_nm: Fraction) -> tuple[tuple[Fraction, ...], ...]:
    return tuple(_scaled(pair, tick_nm) for pair in sequence(xy))


@dataclass
class _Observed:
    top: str
    records: dict[_Boundary, list[str]]
    facts: dict[str, object]


def _source_contract(ctx: ValidationInputs) -> FrozenMap:
    geometry = mapping(ctx.snapshot.state['geometry'])
    return mapping(mapping(geometry['units'])['contract'])


def _output_tick_nm(ctx: ValidationInputs) -> Fraction:
    policy = mapping(mapping(ctx.inputs['policies'])['export_policy'])
    return rational(policy['gds_tick_nm'])


def _read(ctx: ValidationInputs, source: SourceFile, tick_nm: Fraction, keep_xy: bool) -> _Observed:
    tech = mapping(ctx.inputs['tech'])
    formats = mapping(tech['formats'])
    contract = _source_contract(ctx)
    # The W005 reader binds each REAL8 to its nominal scale with nearest-even
    # mantissa/exponent checks. Only the two tick-dependent nominals change.
    tick_m = tick_nm / 1_000_000_000
    units = dict(contract, nominal_tick_m=tick_m,
                 gds_units_first_nominal=tick_m / rational(contract['nominal_user_unit_m']))
    read_profile = FrozenMap({'drawn': tech['drawn'], 'formats': dict(formats, unit_scale_contract=units)})
    try:
        parsed = parse_gds(source, read_profile)
    except InputError as exc:
        issue = exc.issue
        if issue.code not in ('UnitScaleMismatch', 'UnknownStreamKey'):
            raise
        offset = issue.source.byte_offset
        details: dict[str, object] = {'parser_code': issue.code, 'record_index': issue.source.record_index}
        if issue.code == 'UnitScaleMismatch' and offset is not None:
            # The reader locates the 16-byte UNITS payload at its record header.
            details.update(actual_units_hex=source.data[offset + 4:offset + 20].hex(),
                           expected_user_units_per_tick=str(units['gds_units_first_nominal']),
                           expected_metres_per_tick=str(tick_m))
        raise CheckProblem('fail', f'{source.uri}#byte={offset}', issue.message, details=details) from exc

    scales: dict[str, object] = {}
    for name in ('user_units_per_tick', 'metres_per_tick'):
        unit = mapping(mapping(parsed['units'])[name])
        raw = unit['raw']
        assert isinstance(raw, bytes)
        scales[name] = {'real8_hex': raw.hex(), 'exact': str(unit['exact']), 'nominal': str(unit['nominal']),
                        'byte_offset': unit['byte_offset']}
    records: dict[_Boundary, list[str]] = defaultdict(list)
    m1: list[dict[str, object]] = []
    elements = sequence(parsed['elements'])
    for element in elements:
        row = mapping(element)
        shape = _Boundary(integer(row['layer']), integer(row['datatype']), _scaled(row['bbox'], tick_nm),
                          _points(row['xy'], tick_nm) if keep_xy else ())
        location = f"{source.uri}#byte={integer(row['xy_byte_offset'])}"
        records[shape].append(location)
        if row['canonical_layer'] == 'M1':
            m1.append(dict(shape.describe(), location=location))
    top = text(parsed['top'])
    return _Observed(top, records, {
        'top': top, 'units': scales, 'tick_nm': str(tick_nm),
        'boundary_count': len(elements), 'm1': m1, 'source_uri': source.uri, 'source_sha256': source.sha256,
    })


def _compare(actual: _Observed, expected_top: str, expected: dict[_Boundary, list[str]],
             expected_source: str, actual_uri: str) -> None:
    if actual.top != expected_top:
        raise CheckProblem('fail', actual_uri + '#STRNAME', 'GDS top differs', details={
            'expected_source': expected_source, 'expected': expected_top, 'actual': actual.top,
        })
    differences: list[dict[str, object]] = []
    first_location = ''
    for shape in sorted(actual.records.keys() | expected.keys()):
        found, wanted = actual.records.get(shape, []), expected.get(shape, [])
        if len(found) != len(wanted):
            if not first_location:
                first_location = (found or wanted)[0]
            differences.append(dict(shape.describe(), expected_count=len(wanted), actual_count=len(found),
                                    expected_locations=wanted, actual_locations=found))
    if differences:
        raise CheckProblem('fail', first_location, 'GDS boundary multiset differs', details={
            'expected_source': expected_source, 'differences': differences, 'actual_source': actual_uri,
        }, coverage='complete')


def geometry_readback(ctx: ValidationInputs, source: SourceFile) -> dict[str, object]:
    actual = _read(ctx, source, _output_tick_nm(ctx), keep_xy=True)
    geometry = mapping(ctx.snapshot.state['geometry'])
    contract = _source_contract(ctx)
    source_tick = rational(contract['nominal_tick_m']) * 1_000_000_000
    canonical_tick = Fraction(integer(contract['canonical_tick_nm']))
    expected: dict[_Boundary, list[str]] = defaultdict(list)
    reference = ctx.record.final_snapshot_ref.id + '#/state/geometry'
    for record_id, value in mapping(geometry['records']).items():
        row = mapping(value)
        stream = mapping(row['stream_key'])
        shape = _Boundary(integer(stream['layer']), integer(stream['datatype']),
                          _scaled(row['rect'], canonical_tick), _points(row['raw_xy'], source_tick))
        expected[shape].append(f'{reference}/records/{record_id}')
    _compare(actual, text(geometry['top']), expected, reference, source.uri)
    return dict(actual.facts, expected_source=reference)


def fixture_geometry(ctx: ValidationInputs, actual: SourceFile, golden: SourceFile) -> dict[str, object]:
    """The KLayout golden may use a different start/winding for the same rectangle."""
    observed = _read(ctx, actual, _output_tick_nm(ctx), keep_xy=False)
    source_tick = rational(_source_contract(ctx)['nominal_tick_m']) * 1_000_000_000
    expected = _read(ctx, golden, source_tick, keep_xy=False)
    _compare(observed, expected.top, expected.records, golden.uri, actual.uri)
    return {'actual': observed.facts, 'expected': expected.facts}
