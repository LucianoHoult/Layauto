"""Independent regression comparisons for the W003 synthetic fixture."""
from __future__ import annotations

from collections.abc import Mapping

from layauto_v2.domain.codec import FrozenMap, freeze_map
from layauto_v2.domain.evidence import SourceFile
from layauto_v2.domain.geometry import mapping
from layauto_v2.domain.results import InputError

from .binding import ValidationInputs, read_published
from .cdl import fixture_cdl
from .fixture_layout import layout_witnesses, oracle_relations, read_sample
from .gds import fixture_geometry
from .layout import read_layout
from .result import CheckProblem, Coverage


def fixture_oracle(ctx: ValidationInputs, sources: Mapping[str, SourceFile]) -> dict[str, object]:
    results: dict[str, object] = {}
    problems: list[CheckProblem] = []
    evidence: list[str] = []
    state: FrozenMap | None = None
    for kind, path in (('gds', 'expected/output.gds'), ('cdl', 'expected/output.cdl'),
                       ('json', 'expected/layout.json'), ('json', 'oracle.json')):
        location = path
        try:
            golden = SourceFile(path, read_published(ctx.site_parent, path))
            evidence.append(f'{golden.uri}@sha256:{golden.sha256}')
            actual = sources.get(kind)
            if actual is None:
                obj = next(obj for obj in ctx.manifest.objects if obj.type == kind)
                raise CheckProblem('error', obj.uri, f'{kind} bytes unavailable for fixture comparison')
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
                observed = (layout_witnesses(state, sample, actual.uri) if path == 'expected/layout.json'
                            else oracle_relations(state, sample, actual.uri))
            results[path] = {'status': 'pass', 'observed': observed}
            continue
        except OSError as exc:
            problem = CheckProblem('error', path, str(exc))
        except CheckProblem as exc:
            problem = exc
        except InputError as exc:
            ref = exc.issue.source
            problem = CheckProblem('error', f'{ref.uri} at byte {ref.byte_offset}, line {ref.line}',
                                   exc.issue.code + ': ' + exc.issue.message)
        except (KeyError, TypeError, ValueError) as exc:
            problem = CheckProblem('fail', location, f'{path} comparison found a missing or invalid output field: {exc}')
        problems.append(problem)
        results[path] = {'status': problem.status, 'location': problem.location, 'reason': problem.reason,
                         'evidence_refs': problem.evidence_refs, 'details': problem.details}
    details: dict[str, object] = {'comparisons': results, 'source_refs': list(dict.fromkeys(evidence))}
    if problems:
        failure = next((p for p in problems if p.status == 'fail'), problems[0])
        coverage: Coverage = 'complete'
        if any(p.status == 'error' or p.coverage != 'complete' for p in problems):
            coverage = 'none' if all(p.status == 'error' for p in problems) and len(problems) == len(results) else 'degraded'
        raise CheckProblem(failure.status, failure.location, failure.reason,
                           evidence_refs=tuple(dict.fromkeys(evidence)), details=details, coverage=coverage)
    return details
