"""Conjuntos de datos: cada fichero de horarios importado, con su fuente, su fecha y su validez.

Dos reglas deciden qué conjunto se usa:

- El **vigente** de una fuente es el descargado más recientemente. Con los vigentes se calculan el
  día de referencia y las cifras de la cobertura.
- El **activo** de una fuente en un día es el más reciente cuya validez incluye ese día. Las
  consultas con fecha (pasos por un tramo, paradas en una estación, recuentos) leen solo los
  conjuntos activos ese día, de modo que un fichero nuevo sustituye al anterior sin borrarlo.

Se decide por fuente y no por operador porque un operador puede publicar varios ficheros que no se
sustituyen entre sí (alta velocidad y cercanías, por ejemplo).
"""

from __future__ import annotations

import datetime as dt

import asyncpg

from oniel.domain.availability import Period, reference_day, reference_period
from oniel.domain.schemas import CalendarLimit, DatasetOut
from oniel.repo import cache

#: Ids de los conjuntos vigentes: el más reciente de cada fuente.
CURRENT_IDS_SQL = """
    (SELECT DISTINCT ON (source_id) id FROM datasets
     ORDER BY source_id, retrieved_on DESC, valid_to DESC, id DESC)
"""


def active_ids_sql(param: str) -> str:
    """Subconsulta con los ids de los conjuntos activos el día del parámetro (``$1``, ``$2``…)."""
    return f"""
        (SELECT DISTINCT ON (source_id) id FROM datasets
         WHERE {param}::date BETWEEN valid_from AND valid_to
         ORDER BY source_id, retrieved_on DESC, valid_to DESC, id DESC)
    """


def _dataset(r: asyncpg.Record) -> DatasetOut:
    return DatasetOut(
        id=r["id"],
        source_id=r["source_id"],
        operator_id=r["operator_id"],
        file=r["file"],
        sha256=r["sha256"],
        retrieved_on=r["retrieved_on"],
        valid_from=r["valid_from"],
        valid_to=r["valid_to"],
        calendar_limits=r["calendar_limits"],
    )


async def fetch_datasets(conn: asyncpg.Connection) -> list[DatasetOut]:
    """Todos los conjuntos guardados, del más antiguo al más reciente."""

    async def load() -> list[DatasetOut]:
        rows = await conn.fetch("SELECT * FROM datasets ORDER BY retrieved_on, id")
        return [_dataset(r) for r in rows]

    return list(await cache.remember("datasets", load))


async def fetch_active_datasets(conn: asyncpg.Connection, date: dt.date) -> list[DatasetOut]:
    rows = await conn.fetch(
        f"SELECT * FROM datasets WHERE id IN {active_ids_sql('$1')} ORDER BY source_id", date
    )
    return [_dataset(r) for r in rows]


async def feed_bounds(
    conn: asyncpg.Connection, dataset_id: str | None = None
) -> tuple[dt.date | None, dt.date | None, dt.date | None]:
    """Primer y último día con servicio y día de referencia, de un conjunto o de los vigentes.

    De cada fuente se toma el último fichero. Las que ya caducaron al descargar los demás
    se señalan por separado. Sin intersección entre las restantes, no hay referencia.
    En la vista conjunta se prefieren fechas sin lagunas regionales conocidas.
    Se toma el laborable con más servicios en los primeros treinta días,
    sin contar el primero si es anterior a la descarga más reciente:
    ese día ya había pasado al publicarse el fichero y puede venir a medias.
    """
    return await cache.remember(("feed_bounds", dataset_id), lambda: _feed_bounds(conn, dataset_id))


async def _feed_bounds(
    conn: asyncpg.Connection, dataset_id: str | None
) -> tuple[dt.date | None, dt.date | None, dt.date | None]:
    scope = "dataset_id = $1" if dataset_id else f"dataset_id IN {CURRENT_IDS_SQL}"
    args = [dataset_id] if dataset_id else []
    rows = await conn.fetch(
        f"""
        SELECT d.id, min(service_date) AS a, max(service_date) AS b, d.retrieved_on, d.calendar_limits
        FROM service_dates JOIN datasets d ON d.id = dataset_id
        WHERE {scope} GROUP BY dataset_id, d.id
        """,
        *args,
    )
    periods = [
        Period(
            r["a"],
            r["b"],
            r["retrieved_on"],
            tuple(CalendarLimit.model_validate(limit) for limit in r["calendar_limits"]),
        )
        for r in rows
    ]
    if not periods:
        return None, None, None
    # El histórico conserva la referencia individual incluso si se descargó ya caducado.
    # En el histórico se excluyen las mismas lagunas y fechas parciales que en
    # la vista actual. La edición del 16 de diciembre empieza con dos días de
    # un solo tren. El primero del intervalo continuo es el 15, no el 13.
    archived = dataset_id is not None and periods[0].end < periods[0].retrieved
    period = periods[0] if archived else reference_period(periods)
    if period is None:
        return None, None, None
    start, end, retrieved = period.start, period.end, period.retrieved
    # El primer día de vigencia, si ya había pasado cuando se descargó el fichero, no cuenta: Renfe
    # publica el suyo con un día de vigencia anterior que trae el servicio a medias (el del 17 de
    # noviembre de 2026 empieza el 16 casi sin Alvia ni Intercity, y con más servicios que ningún
    # otro laborable). Si el fichero empieza el día de la descarga o después, ese día sí cuenta.
    first = start + dt.timedelta(days=1) if start < retrieved < end else start
    n = len(args) + 1
    ranked = await conn.fetch(
        f"""
        SELECT service_date FROM service_dates
        WHERE {scope} AND service_date BETWEEN ${n} AND least(${n} + 30, ${n + 1})
          AND extract(isodow FROM service_date) <= 5
        GROUP BY service_date ORDER BY count(*) DESC, service_date
        """,
        *args,
        first,
        end,
    )
    if not ranked:
        return start, end, first
    # La ficha de un fichero mantiene su propia referencia histórica.
    editions = [(r["id"], r["retrieved_on"]) for r in rows] if dataset_id is None else []
    return start, end, reference_day([r["service_date"] for r in ranked], editions)


async def reference_dates(conn: asyncpg.Connection) -> dict[str, dt.date]:
    """Día de referencia propio de cada conjunto guardado; sin los que no tienen ningún servicio."""
    return dict(await cache.remember("reference_dates", lambda: _reference_dates(conn)))


async def _reference_dates(conn: asyncpg.Connection) -> dict[str, dt.date]:
    out: dict[str, dt.date] = {}
    for dataset in await fetch_datasets(conn):
        _, _, ref = await feed_bounds(conn, dataset.id)
        if ref is not None:
            out[dataset.id] = ref
    return out
