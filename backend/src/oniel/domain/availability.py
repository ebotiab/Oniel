"""Vigencia de los horarios. Las fechas proceden de cada calendario, nunca del reloj local."""

from __future__ import annotations

import datetime as dt
from collections.abc import Iterable, Sequence
from dataclasses import dataclass

from oniel.domain.schemas import DatasetOut, LineSummary


@dataclass(frozen=True)
class Period:
    start: dt.date
    end: dt.date
    retrieved: dt.date


def reference_period(periods: Sequence[Period]) -> Period | None:
    """Intersección de las fuentes no caducadas cuando se obtuvo la última descarga.

    No se selecciona una unión ni se descarta un horario que empieza más tarde. Una
    incompatibilidad entre calendarios aún vigentes requiere revisar las fuentes.
    """
    if not periods:
        return None
    cutoff = max(p.retrieved for p in periods)
    current = [p for p in periods if p.end >= cutoff]
    if not current:
        return None
    start = max(p.start for p in current)
    end = min(p.end for p in current)
    if len(current) < len(periods):
        start = max(start, cutoff)
    return Period(start, end, cutoff) if start <= end else None


def unavailable(datasets: Sequence[DatasetOut], day: dt.date) -> list[DatasetOut]:
    """Último fichero de cada fuente sin cobertura ese día, consultando también el histórico."""
    active = {d.source_id for d in datasets if d.valid_from <= day <= d.valid_to}
    latest: dict[str, DatasetOut] = {}
    for d in sorted(datasets, key=lambda x: (x.retrieved_on, x.valid_to, x.id)):
        if d.source_id not in active:
            latest[d.source_id] = d
    return [latest[key] for key in sorted(latest)]


def missing_ids(gaps: Iterable[DatasetOut], operators: Iterable[str]) -> list[str]:
    """Operadores del ámbito consultado con algún horario sin cobertura."""
    return sorted(set(operators).intersection(d.operator_id for d in gaps if d.operator_id))


def segment_operators(lines: Sequence[LineSummary], line_id: str, segment_id: str) -> set[str]:
    """Incluye las líneas que comparten el tramo con su propietaria."""
    return {
        op
        for line in lines
        if line.id == line_id or segment_id in line.shared_segment_ids
        for op in line.operator_ids
    }


def node_operators(lines: Sequence[LineSummary], memberships: Iterable[str]) -> set[str]:
    """En una estación de enlace cuentan todas sus líneas."""
    ids = set(memberships)
    return {op for line in lines if line.id in ids for op in line.operator_ids}
