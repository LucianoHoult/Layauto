"""Locate malformed or missing operands at the frozen source being consumed."""
from collections.abc import Iterator
from contextlib import contextmanager

from layauto_v2.domain.artifacts import ExportError


@contextmanager
def at(location: str) -> Iterator[None]:
    try:
        yield
    except KeyError as exc:
        raise ExportError('InvalidExportFact', f'{location}/{exc.args[0]}', 'required field missing') from exc
    except (TypeError, ValueError) as exc:
        raise ExportError('InvalidExportFact', location, str(exc)) from exc
