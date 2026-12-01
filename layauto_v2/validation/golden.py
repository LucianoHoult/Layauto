"""Independent regression comparisons for the W003 synthetic fixture."""
from __future__ import annotations

from collections.abc import Mapping

from layauto_v2.domain.codec import FrozenMap, freeze_map
from layauto_v2.domain.evidence import SourceFile
from layauto_v2.domain.geometry import mapping, text
from layauto_v2.domain.results import InputError

from .binding import ValidationInputs, read_published
from .cdl import fixture_cdl
from .fixture_layout import layout_witnesses, oracle_relations, read_named_shapes, read_sample
from .gds import fixture_geometry
from .layout import read_layout
from .result import CheckProblem, Coverage


def fixture_oracle(ctx: ValidationInputs, sources: Mapping[str, SourceFile]) -> dict[str, object]:
    results: dict[str, object] = {}
    problems: list[CheckProblem] = []
    evidence: list[str] = []
    coverage_rows: set[Coverage] = set()
    state: FrozenMap | None = None
    layout_sample: SourceFile | None = None
    for kind, path in (('gds', 'expected/output.gds'), ('cdl', 'expected/output.cdl'),
                       ('json', 'expected/layout.json'), ('json', 'oracle.json')):
        location = path
        try:
            golden = SourceFile(path, read_published(ctx.site_parent, path))
            evidence.append(f'{golden.uri}@sha256:{golden.sha256}')
            if path == 'expected/layout.json':
                layout_sample = golden
            actual = sources.get(kind)
            if actual is None:
                obj = next(obj for obj in ctx.manifest.objects if obj.type == kind)
                raise CheckProblem('error', obj.uri, f'{kind} bytes unavailable for fixture comparison', coverage='none')
            evidence.append(f'{actual.uri}@sha256:{actual.sha256}')
            location = actual.uri
            observed: dict[str, object]
            if kind == 'gds':
                observed = fixture_geometry(ctx, actual, golden)
            elif kind == 'cdl':
                observed = fixture_cdl(ctx, actual, golden)
            else:
                sample = read_sample(golden)
                location = actual.uri + '#/state'
                if state is None:
                    state = mapping(freeze_map(read_layout(actual))['state'])
                if path == 'expected/layout.json':
                    observed = layout_witnesses(state, sample, actual.uri)
                else:
                    # The hand oracle names all component members but only gives rectangles
                    # for split OD. The fixture recipe names the remaining drawn shapes.
                    location = 'spec.json'
                    try:
                        names = SourceFile(location, read_published(ctx.site_parent, location))
                    except FileNotFoundError:
                        if layout_sample is None:
                            raise
                        names = layout_sample
                    evidence.append(f'{names.uri}@sha256:{names.sha256}')
                    shapes = read_named_shapes(names, text(sample['cell']))
                    shape_source = names.uri + ('#/shapes' if names.uri == 'spec.json' else '#/geometry')
                    location = actual.uri + '#/state'
                    observed = oracle_relations(state, sample, actual.uri, shapes, shape_source)
            results[path] = {'status': 'pass', 'coverage': 'complete', 'observed': observed}
            coverage_rows.add('complete')
            continue
        except OSError as exc:
            problem = CheckProblem('error', location, str(exc), coverage='none')
        except CheckProblem as exc:
            problem = exc
        except InputError as exc:
            ref = exc.issue.source
            problem = CheckProblem('error', f'{ref.uri} at byte {ref.byte_offset}, line {ref.line}',
                                   exc.issue.code + ': ' + exc.issue.message, coverage='none')
        except (KeyError, TypeError, ValueError) as exc:
            problem = CheckProblem('fail', location, f'{path} comparison found a missing or invalid output field: {exc}')
        problems.append(problem)
        # An unreadable operand prevented the comparison; a mismatch can
        # retain complete coverage when the reader compared the whole set.
        part_coverage: Coverage = 'none' if problem.status == 'error' else problem.coverage
        coverage_rows.add(part_coverage)
        results[path] = {'status': problem.status, 'coverage': part_coverage,
                         'location': problem.location, 'reason': problem.reason,
                         'evidence_refs': problem.evidence_refs, 'details': problem.details}
    details: dict[str, object] = {'comparisons': results, 'source_refs': list(dict.fromkeys(evidence))}
    if problems:
        failure = next((p for p in problems if p.status == 'fail'), problems[0])
        coverage: Coverage = next(iter(coverage_rows)) if len(coverage_rows) == 1 else 'degraded'
        raise CheckProblem(failure.status, failure.location, failure.reason,
                           evidence_refs=tuple(dict.fromkeys(evidence)), details=details, coverage=coverage)
    return details
