"""Servicios y pasos por tramo."""

from __future__ import annotations

import datetime as dt
from collections import Counter
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field, replace
from typing import Any, Literal

import asyncpg

from oniel.analysis.criticality import ServicePath
from oniel.domain.schemas import (
    DatasetOut,
    DestinationOperatorOut,
    DestinationOut,
    HistoryChangeOut,
    HistoryPointOut,
    HistoryProductOut,
    ItineraryOut,
    ServiceOut,
    StopOut,
)
from oniel.repo import cache, datasets_repo
from oniel.repo.datasets_repo import active_ids_sql
from oniel.sim.passes import SegmentPass


@dataclass(frozen=True)
class DatedPass:
    service: ServiceOut
    segment_pass: SegmentPass
    dataset_id: str
    day_offset: Literal[-1, 0, 1] = 0

    @property
    def from_previous_day(self) -> bool:
        return self.day_offset == -1


def _itinerary(r: asyncpg.Record | Mapping[str, Any]) -> ItineraryOut | None:
    line = r.get("itinerary_line_id")
    return ItineraryOut(line_id=line, source_id=r["itinerary_source_id"]) if line else None


def _service(r: asyncpg.Record) -> ServiceOut:
    return ServiceOut(
        itinerary=_itinerary(r),
        regional_number=r.get("regional_number"),
        regional_product=r.get("regional_product"),
        train_service_id=r.get("train_service_id"),
        id=r["id"],
        operator_id=r["operator_id"],
        train_number=r["train_number"],
        product=r["product"],
        origin_name=r["origin_name"],
        destination_name=r["destination_name"],
        resolution=r["resolution"],
        valid_from=r["valid_from"],
        valid_to=r["valid_to"],
    )


def _pass(r: asyncpg.Record) -> SegmentPass:
    return SegmentPass(
        segment_id=r["segment_id"],
        kind=r["kind"],
        enter_s=float(r["enter_s"]) if r["enter_s"] is not None else None,
        exit_s=float(r["exit_s"]) if r["exit_s"] is not None else None,
        enter_margin_s=float(r["enter_margin_s"] or 0),
        exit_margin_s=float(r["exit_margin_s"] or 0),
        km_increasing=r["km_increasing"],
        basis=r["basis"],
        later_passes=tuple(_pass(later) for later in r.get("later_passes", ())),
    )


#: Pasos del día $2. Cada consulta concreta el tramo o los tramos del parámetro $1.
PASSES_SQL = f"""
    SELECT p.*, s.id, s.operator_id, s.train_number, s.product, s.origin_name, s.destination_name,
           s.resolution, s.valid_from, s.valid_to, regional.train_number AS regional_number, regional.product AS regional_product,
           ARRAY(SELECT l FROM later_segment_passes l
                 WHERE (l.dataset_id, l.service_id, l.segment_id) =
                       (p.dataset_id, p.service_id, p.segment_id)
                 ORDER BY l.ordinal) AS later_passes
    FROM dated_segment_passes p
    JOIN services s ON s.dataset_id = p.dataset_id AND s.id = p.service_id
    LEFT JOIN (
        service_dates rd
        JOIN service_segment_passes rp ON rp.dataset_id = rd.dataset_id AND rp.service_id = rd.service_id
        JOIN services regional ON regional.dataset_id = rp.dataset_id AND regional.id = rp.service_id
    ) ON rd.dataset_id = p.dataset_id AND rd.train_service_id = p.service_id
      AND rd.service_date = p.service_date AND rp.segment_id = p.segment_id
    WHERE p.service_date = $2 AND p.dataset_id IN {active_ids_sql("$2")}
"""
PASS_SQL = PASSES_SQL + " AND p.segment_id = $1"


# Las consultas de los días contiguos incluyen las filas cuyo primer
# intervalo cae fuera, pero que pueden tener otro dentro. El filtro
# posterior de cada visita aplica el límite y el margen a las dos.
HAS_LATER_PASS = """
    EXISTS (SELECT 1 FROM later_segment_passes l
            WHERE (l.dataset_id, l.service_id, l.segment_id) =
                  (p.dataset_id, p.service_id, p.segment_id))
"""


def _sort_passes(out: list[DatedPass]) -> None:
    out.sort(
        key=lambda d: (
            (d.segment_pass.enter_s if d.segment_pass.enter_s is not None else 1e9)
            + 86_400 * d.day_offset,
            d.service.train_number,
            d.service.id,
        )
    )


async def passes_on_segments(
    conn: asyncpg.Connection, segment_ids: list[str], date: dt.date
) -> dict[str, list[DatedPass]]:
    """Los pasos del día de salida, agrupados para exportar las fichas de varios tramos."""
    grouped: dict[str, list[DatedPass]] = {key: [] for key in segment_ids}
    if not segment_ids:
        return grouped
    rows = await conn.fetch(PASSES_SQL + " AND p.segment_id = ANY($1::text[])", segment_ids, date)
    for row in rows:
        grouped[row["segment_id"]].append(DatedPass(_service(row), _pass(row), row["dataset_id"]))
    for out in grouped.values():
        _sort_passes(out)
    return grouped


async def passes_on_segment(
    conn: asyncpg.Connection,
    segment_id: str,
    date: dt.date,
    *,
    with_previous_day: bool = False,
    next_day_until_s: int = 0,
) -> list[DatedPass]:
    """Pasos por un tramo de los trenes del día pedido, cada tren una sola vez.

    Un tren es del día en que sale: es la regla de la ficha del tramo, de los recuentos
    (:func:`daily_counts`), del histórico y de la instantánea. Con ``with_previous_day`` se añaden
    los del día anterior que siguen en el tramo pasada la medianoche, margen incluido; solo la
    simulación los pide. Si la franja continúa al día siguiente, se añaden los de ese día
    cuya entrada más temprana cae antes de ``next_day_until_s`` segundos desde la medianoche.
    """
    today = await conn.fetch(PASS_SQL, segment_id, date)
    out = [DatedPass(_service(r), _pass(r), r["dataset_id"]) for r in today]
    # Una segunda pasada puede ser la única que cruza la medianoche. En el
    # día contiguo solo interesan los intervalos que alcanzan el día consultado.
    if with_previous_day and date > dt.date.min:
        yesterday = await conn.fetch(
            PASS_SQL
            + f" AND (p.exit_s + COALESCE(p.exit_margin_s, 0) >= 86400 OR {HAS_LATER_PASS})",
            segment_id,
            date - dt.timedelta(days=1),
        )
        for r in yesterday:
            late = [p for p in _pass(r).visits if p.latest_s is not None and p.latest_s >= 86400]
            if late:
                first = replace(late[0], later_passes=tuple(late[1:]))
                out.append(DatedPass(_service(r), first, r["dataset_id"], -1))
    if next_day_until_s > 0 and date < dt.date.max:
        tomorrow = await conn.fetch(
            PASS_SQL + f" AND (p.enter_s - COALESCE(p.enter_margin_s, 0) < $3 OR {HAS_LATER_PASS})",
            segment_id,
            date + dt.timedelta(days=1),
            next_day_until_s,
        )
        for r in tomorrow:
            early = [
                p
                for p in _pass(r).visits
                if p.earliest_s is not None and p.earliest_s < next_day_until_s
            ]
            if early:
                first = replace(early[0], later_passes=tuple(early[1:]))
                out.append(DatedPass(_service(r), first, r["dataset_id"], 1))
    _sort_passes(out)
    return out


async def daily_counts(
    conn: asyncpg.Connection, date: dt.date, dataset_id: str | None = None
) -> dict[str, int]:
    """Pasos por tramo un día: de los conjuntos activos ese día o, si se da, de un conjunto concreto."""
    return dict(
        await cache.remember(
            ("daily_counts", date, dataset_id), lambda: _daily_counts(conn, date, dataset_id)
        )
    )


async def _daily_counts(
    conn: asyncpg.Connection, date: dt.date, dataset_id: str | None
) -> dict[str, int]:
    scope = "p.dataset_id = $2" if dataset_id else f"p.dataset_id IN {active_ids_sql('$1')}"
    rows = await conn.fetch(
        f"""
        SELECT p.segment_id, count(*) AS n
        FROM dated_segment_passes p
        WHERE p.service_date = $1 AND {scope} GROUP BY p.segment_id ORDER BY p.segment_id
        """,
        date,
        *([dataset_id] if dataset_id else []),
    )
    return {r["segment_id"]: r["n"] for r in rows}


async def daily_counts_by_operator(
    conn: asyncpg.Connection, date: dt.date
) -> dict[str, dict[str, int]]:
    """Pasos por tramo un día, separados por operador; solo de los conjuntos activos ese día.

    Por cada tramo, la suma de sus operadores es el recuento de :func:`daily_counts`.
    """
    return await cache.remember(
        ("daily_counts_by_operator", date), lambda: _daily_counts_by_operator(conn, date)
    )


async def _daily_counts_by_operator(
    conn: asyncpg.Connection, date: dt.date
) -> dict[str, dict[str, int]]:
    rows = await conn.fetch(
        f"""
        SELECT p.segment_id, s.operator_id, count(*) AS n
        FROM dated_segment_passes p
        JOIN services s ON s.dataset_id = p.dataset_id AND s.id = p.service_id
        WHERE p.service_date = $1 AND p.dataset_id IN {active_ids_sql("$1")}
        GROUP BY p.segment_id, s.operator_id ORDER BY p.segment_id, s.operator_id
        """,
        date,
    )
    out: dict[str, dict[str, int]] = {}
    for r in rows:
        out.setdefault(r["segment_id"], {})[r["operator_id"]] = r["n"]
    return out


async def service_paths(conn: asyncpg.Connection, date: dt.date) -> list[ServicePath]:
    """Los trenes de un día con los tramos que recorre cada uno; de los conjuntos activos ese día.

    Cuenta los mismos pasos que :func:`daily_counts`: un tren por cada tramo que recorre.
    Se conservan los regresos en sentido contrario. Se distingue el caso en que dos
    líneas comparten el acceso a una estación término.
    """
    rows = await conn.fetch(
        f"""
        SELECT p.service_id, s.operator_id, array_agg(p.segment_id ORDER BY p.segment_id) AS ids,
               array_agg(p.segment_id) FILTER (WHERE l.km_increasing <> p.km_increasing) AS returns,
               array_agg(p.segment_id) FILTER (WHERE l.km_increasing <> p.km_increasing
                   AND l.segment_id IN (SELECT unnest(shared_segment_ids) FROM lines)) AS shared
        FROM dated_segment_passes p
        JOIN services s ON s.dataset_id = p.dataset_id AND s.id = p.service_id
        LEFT JOIN later_segment_passes l ON l.dataset_id = p.dataset_id AND l.service_id = p.service_id
            AND l.segment_id = p.segment_id AND l.ordinal = 2
        WHERE p.service_date = $1 AND p.dataset_id IN {active_ids_sql("$1")}
        GROUP BY p.dataset_id, p.service_id, s.operator_id ORDER BY p.service_id
        """,
        date,
    )
    return [
        ServicePath(
            r["service_id"],
            r["operator_id"],
            frozenset(r["ids"]),
            frozenset(r["shared"] or ()),
            frozenset(r["returns"] or ()),
        )
        for r in rows
    ]


async def fetch_service(
    conn: asyncpg.Connection, service_id: str, date: dt.date | None = None
) -> tuple[ServiceOut, list[StopOut]] | None:
    return (await fetch_services(conn, [service_id], date)).get(service_id)


async def fetch_services(
    conn: asyncpg.Connection, service_ids: list[str], date: dt.date | None
) -> dict[str, tuple[ServiceOut, list[StopOut]]]:
    """Lee las fichas de un día y mantiene juntas las paradas de cada edición."""
    # Sin fecha se conserva el detalle más reciente, incluso de un servicio retirado.
    rows = await conn.fetch(
        f"""
        SELECT DISTINCT ON (s.id) s.id, s.dataset_id, s.operator_id, s.train_number,
               s.product, s.origin_name, s.destination_name, s.resolution, s.valid_from,
               s.valid_to, d.itinerary_line_id, d.itinerary_source_id, d.train_service_id
        FROM services s JOIN datasets ds ON ds.id = s.dataset_id
        LEFT JOIN service_dates d ON d.dataset_id = s.dataset_id AND d.service_id = s.id AND d.service_date = $2
        WHERE s.id = ANY($1::text[]) AND ($2::date IS NULL OR (
            s.dataset_id IN {active_ids_sql("$2")} AND d.service_date IS NOT NULL))
        ORDER BY s.id, ds.retrieved_on DESC, ds.valid_to DESC, ds.id DESC
        """,
        service_ids,
        date,
    )
    result: dict[str, tuple[ServiceOut, list[StopOut]]] = {
        row["id"]: (_service(row), []) for row in rows
    }
    if not rows:
        return result
    # La posición de cada pareja (edición, viaje) identifica todas sus paradas.
    # Así PostgreSQL no tiene que devolver los dos identificadores en cada fila.
    stops = await conn.fetch(
        """
        SELECT ids.pos, ss.seq, ss.stop_id, ss.stop_name, ss.arrival_s, ss.departure_s,
               ss.pickup_type, ss.drop_off_type, m.node_id
        FROM unnest($1::text[], $2::text[]) WITH ORDINALITY AS ids(dataset_id, service_id, pos)
        JOIN service_stops ss USING (dataset_id, service_id)
        LEFT JOIN stop_mappings m ON m.stop_id = ss.stop_id
        ORDER BY ids.pos, ss.seq
        """,
        [r["dataset_id"] for r in rows],
        [r["id"] for r in rows],
    )
    for s in stops:
        service_id = rows[s["pos"] - 1]["id"]
        result[service_id][1].append(
            StopOut(
                seq=s["seq"],
                stop_id=s["stop_id"],
                stop_name=s["stop_name"],
                arrival=fmt_time(s["arrival_s"]),
                departure=fmt_time(s["departure_s"]),
                node_id=s["node_id"],
                pickup_type=s["pickup_type"],
                drop_off_type=s["drop_off_type"],
            )
        )
    return result


async def calls_at_node(
    conn: asyncpg.Connection, node_id: str, date: dt.date
) -> list[dict[str, Any]]:
    return (await calls_at_nodes(conn, [node_id], date))[node_id]


async def calls_at_nodes(
    conn: asyncpg.Connection, node_ids: list[str], date: dt.date
) -> dict[str, list[dict[str, Any]]]:
    """Paradas por estación, en el mismo orden para la ficha y para la API."""
    rows = await conn.fetch(
        f"""
        SELECT m.node_id, s.id, s.operator_id, s.train_number, s.product,
               ss.arrival_s, ss.departure_s, ss.seq, ss.pickup_type, ss.drop_off_type,
               d.itinerary_line_id, d.itinerary_source_id, limits.*,
               d.train_service_id, vehicle.train_number AS physical_number
        FROM service_stops ss
        JOIN stop_mappings m ON m.stop_id = ss.stop_id AND m.node_id = ANY($1::text[])
        JOIN services s ON s.dataset_id = ss.dataset_id AND s.id = ss.service_id
        JOIN service_dates d
          ON d.dataset_id = s.dataset_id AND d.service_id = s.id AND d.service_date = $2
        LEFT JOIN services vehicle ON vehicle.dataset_id = d.dataset_id AND vehicle.id = d.train_service_id
        -- El movimiento puede empezar antes de que se pueda subir al tren o continuar
        -- después de la última bajada. Se conservan por separado sus horas y sus permisos.
        CROSS JOIN LATERAL (
            SELECT min(x.seq) AS first_seq, max(x.seq) AS last_seq,
                   min(x.seq) FILTER (WHERE x.pickup_type IS DISTINCT FROM 1) AS first_board,
                   max(x.seq) FILTER (WHERE x.drop_off_type IS DISTINCT FROM 1) AS last_alight,
                   (array_agg(x.stop_name ORDER BY x.seq)
                    FILTER (WHERE x.pickup_type IS DISTINCT FROM 1))[1] AS origin_name,
                   (array_agg(x.stop_name ORDER BY x.seq DESC)
                    FILTER (WHERE x.drop_off_type IS DISTINCT FROM 1))[1] AS destination_name
            FROM service_stops x WHERE x.dataset_id = s.dataset_id AND x.service_id = s.id
        ) limits
        WHERE ss.dataset_id IN {active_ids_sql("$2")}
        ORDER BY ss.departure_s, s.train_number, s.id
        """,
        node_ids,
        date,
    )
    result: dict[str, list[dict[str, Any]]] = {k: [] for k in node_ids}
    for r in rows:
        result[r["node_id"]].append(call_at_node(r))
    return result


def call_at_node(r: Mapping[str, Any]) -> dict[str, Any]:
    """La parada de un tren en una estación: a qué hora llega y sale, y si deja o recoge viajeros.

    La primera y la última parada del tren se reconocen por su número de orden dentro del viaje
    (``first_seq`` y ``last_seq``), no por un valor fijo: un fichero puede numerarlas desde 0 (el de
    Iryo) o desde 1 (los de Renfe y Ouigo).
    """
    first, last = r["seq"] == r["first_seq"], r["seq"] == r["last_seq"]
    start, end = r["first_board"], r["last_alight"]
    return {
        **({"itinerary": itinerary.model_dump()} if (itinerary := _itinerary(r)) else {}),
        **(
            {"train_service_id": r["train_service_id"], "physical_number": r["physical_number"]}
            if r.get("train_service_id")
            else {}
        ),
        "service_id": r["id"],
        "operator_id": r["operator_id"],
        "train_number": r["train_number"],
        "product": r["product"],
        "origin_name": r["origin_name"],
        "destination_name": r["destination_name"],
        "arrival": None if first else fmt_time(r["arrival_s"]),
        "departure": None if last else fmt_time(r["departure_s"]),
        # Para subir hace falta una bajada posterior. Para bajar, una subida anterior.
        "boards": r["pickup_type"] != 1 and end is not None and r["seq"] < end,
        "alights": r["drop_off_type"] != 1 and start is not None and start < r["seq"],
    }


@dataclass(frozen=True)
class DirectStop:
    """Una parada posterior de un tren que para en el nodo de salida."""

    service_id: str
    operator_id: str
    product: str
    #: Salida del tren del nodo de salida, en segundos desde la medianoche del día de servicio.
    departure_s: float
    #: Nodo de la red en el que está la parada, si está en ella.
    node_id: str | None
    stop_id: str
    name: str


@dataclass
class _Destination:
    node_id: str | None
    stop_id: str
    name: str
    departures: dict[str, float] = field(default_factory=dict)
    products: Counter[str] = field(default_factory=Counter)
    operators: Counter[str] = field(default_factory=Counter)


# El mismo destino fuera del mapa. La R11 y el TER de Portbou llegan a Cerbère
# por vías distintas. Sus códigos deben conservarse al decidir el itinerario.
_EXTERNAL_DESTINATIONS = {"87785006": "79316"}


def group_destinations(stops: Iterable[DirectStop]) -> list[DestinationOut]:
    """Agrupa las paradas posteriores de cada tren en destinos, del más frecuente al menos.

    Un destino es un nodo de la red o, fuera de ella, una parada del fichero de horarios. Cada tren
    cuenta una vez por destino aunque pare en dos paradas del mismo nodo.
    """
    found: dict[str, _Destination] = {}
    for stop in stops:
        key = stop.stop_id
        if stop.node_id is None:
            key = _EXTERNAL_DESTINATIONS.get(key, key)
        dest = found.setdefault(stop.node_id or key, _Destination(stop.node_id, key, stop.name))
        if stop.service_id in dest.departures:
            continue
        dest.departures[stop.service_id] = stop.departure_s
        dest.products[stop.product] += 1
        dest.operators[stop.operator_id] += 1
    out = [
        DestinationOut(
            node_id=d.node_id,
            stop_id=d.stop_id,
            name=d.name,
            trains=len(d.departures),
            products=[p for p, _ in sorted(d.products.items(), key=lambda kv: (-kv[1], kv[0]))],
            operators=[
                DestinationOperatorOut(operator_id=o, trains=n)
                for o, n in sorted(d.operators.items(), key=lambda kv: (-kv[1], kv[0]))
            ],
            first_departure=fmt_time(min(d.departures.values())),
            last_departure=fmt_time(max(d.departures.values())),
        )
        for d in found.values()
    ]
    return sorted(out, key=lambda d: (-d.trains, d.name))


async def destinations_from_node(
    conn: asyncpg.Connection, node_id: str, date: dt.date
) -> list[DestinationOut]:
    """Estaciones a las que se llega sin cambiar de tren desde un nodo, un día.

    De cada tren que para en el nodo ese día (conjuntos de datos activos) y admite viajeros allí,
    las paradas posteriores en las que se puede bajar: el fichero de horarios marca las paradas en
    las que un tren solo deja o solo recoge viajeros (``pickup_type`` y ``drop_off_type``). Las que
    están en la red llevan el nombre del nodo; las demás, el de la parada en el fichero. Es el
    mismo criterio con el que el comparador de recorridos cuenta los trenes directos.
    """
    return (await destinations_from_nodes(conn, [node_id], date))[node_id]


async def destinations_from_nodes(
    conn: asyncpg.Connection, node_ids: list[str], date: dt.date
) -> dict[str, list[DestinationOut]]:
    """Lee los destinos de un grupo de estaciones con una sola consulta."""
    rows = await conn.fetch(
        f"""
        WITH origin AS (
            SELECT m.node_id AS origin_id, ss.dataset_id, ss.service_id, ss.seq, ss.departure_s,
                   d.train_service_id
            FROM service_stops ss
            JOIN stop_mappings m ON m.stop_id = ss.stop_id AND m.node_id = ANY($1::text[])
            JOIN service_dates d ON d.dataset_id = ss.dataset_id
             AND d.service_id = ss.service_id AND d.service_date = $2
            WHERE ss.dataset_id IN {active_ids_sql("$2")} AND ss.pickup_type IS DISTINCT FROM 1
        )
        SELECT o.origin_id, coalesce(o.train_service_id, s.id) AS id, s.operator_id, s.product, o.departure_s, m.node_id, ss.stop_id,
               coalesce(n.name, ss.stop_name) AS name
        FROM origin o
        JOIN services s ON s.dataset_id = o.dataset_id AND s.id = o.service_id
        JOIN service_stops ss ON ss.dataset_id = o.dataset_id
         AND ss.service_id = o.service_id AND ss.seq > o.seq
        LEFT JOIN stop_mappings m ON m.stop_id = ss.stop_id
        LEFT JOIN (SELECT DISTINCT id, name FROM nodes) n ON n.id = m.node_id
        WHERE m.node_id IS DISTINCT FROM o.origin_id AND ss.drop_off_type IS DISTINCT FROM 1
        -- Para cada destino, la primera llegada posible y la última
        -- salida válida antes de ella. group_destinations toma la primera fila.
        -- La subida y la bajada se comprueban en el mismo billete.
        -- Si sirven los dos, se cuenta el tren una vez por destino.
        ORDER BY (o.train_service_id IS NOT NULL), s.id, ss.seq, o.seq DESC
        """,
        node_ids,
        date,
    )
    stops: dict[str, list[DirectStop]] = {k: [] for k in node_ids}
    for r in rows:
        stops[r["origin_id"]].append(
            DirectStop(
                service_id=r["id"],
                operator_id=r["operator_id"],
                product=r["product"],
                departure_s=r["departure_s"],
                node_id=r["node_id"],
                stop_id=r["stop_id"],
                name=r["name"],
            )
        )
    return {k: group_destinations(values) for k, values in stops.items()}


#: Conjuntos ($2) con el día de referencia de cada uno ($3), para contar cada uno en el suyo.
_REFS_SQL = "SELECT * FROM unnest($2::text[], $3::date[]) AS r(dataset_id, day)"

#: Trenes que paran en un nodo ($1), por conjunto y tipo de servicio. Un tren que para
#: dos veces cuenta una, aunque se muestren las dos horas en :func:`calls_at_node`, sin limitarse a los conjuntos activos.
NODE_HISTORY_SQL = f"""
    WITH refs AS ({_REFS_SQL})
    SELECT m.node_id AS entity_id, r.dataset_id, s.product, count(DISTINCT s.id) AS n
    FROM refs r
    JOIN service_stops ss ON ss.dataset_id = r.dataset_id
    JOIN stop_mappings m ON m.stop_id = ss.stop_id AND m.node_id = ANY($1::text[])
    JOIN services s ON s.dataset_id = ss.dataset_id AND s.id = ss.service_id
    JOIN service_dates d
      ON d.dataset_id = s.dataset_id AND d.service_id = s.id AND d.service_date = r.day
    WHERE d.train_service_id IS NULL
    GROUP BY m.node_id, r.dataset_id, s.product
"""

#: Trenes que recorren un tramo ($1), por conjunto y tipo de servicio: los del día, cada uno una
#: vez, como :func:`passes_on_segment` y :func:`daily_counts`.
SEGMENT_HISTORY_SQL = f"""
    WITH refs AS ({_REFS_SQL})
    SELECT p.segment_id AS entity_id, r.dataset_id, s.product, count(*) AS n
    FROM refs r
    JOIN dated_segment_passes p ON p.dataset_id = r.dataset_id AND p.segment_id = ANY($1::text[]) AND p.service_date = r.day
    JOIN services s ON s.dataset_id = p.dataset_id AND s.id = p.service_id
    GROUP BY p.segment_id, r.dataset_id, s.product
"""


#: Días que se comparan entre un conjunto y el anterior: las cuatro semanas con las que el refresco
#: de horarios decide si un fichero trae cambios (``oniel.gtfs.refresh``).
CHANGE_WINDOW_DAYS = 28

#: Ventanas ($2 conjunto, $3 primer día, $4 último día, $5 número de la ventana).
_WINDOWS_SQL = """
    SELECT * FROM unnest($2::text[], $3::date[], $4::date[], $5::int[])
        AS w(dataset_id, d_from, d_to, k)
"""

#: Trenes que paran en un nodo ($1) en cada ventana de días, uno por tren y día.
NODE_WINDOW_SQL = f"""
    WITH windows AS ({_WINDOWS_SQL})
    SELECT m.node_id AS entity_id, w.k, count(DISTINCT (coalesce(d.train_service_id, ss.service_id), d.service_date)) AS n
    FROM windows w
    JOIN service_stops ss ON ss.dataset_id = w.dataset_id
    JOIN stop_mappings m ON m.stop_id = ss.stop_id AND m.node_id = ANY($1::text[])
    JOIN service_dates d ON d.dataset_id = ss.dataset_id AND d.service_id = ss.service_id
     AND d.service_date BETWEEN w.d_from AND w.d_to
    GROUP BY m.node_id, w.k
"""

#: Trenes que recorren un tramo ($1) en cada ventana de días, por su día de servicio.
SEGMENT_WINDOW_SQL = f"""
    WITH windows AS ({_WINDOWS_SQL})
    SELECT p.segment_id AS entity_id, w.k, count(*) AS n
    FROM windows w
    JOIN dated_segment_passes p ON p.dataset_id = w.dataset_id AND p.segment_id = ANY($1::text[])
     AND p.service_date BETWEEN w.d_from AND w.d_to
    GROUP BY p.segment_id, w.k
"""


async def _changes(
    conn: asyncpg.Connection, sql: str, ids: list[str], datasets: list[DatasetOut]
) -> dict[tuple[str, str], HistoryChangeOut]:
    """Cada conjunto frente al anterior de su fuente, contados los dos en los mismos días.

    El día de referencia de dos ficheros seguidos suele ser el mismo o caer en semanas distintas,
    así que no dice qué cambió de uno a otro. Lo dice contar los dos en los mismos días: las
    primeras cuatro semanas del fichero nuevo, hasta donde lleguen los dos.
    """
    pairs: list[tuple[DatasetOut, DatasetOut, dt.date, dt.date]] = []
    last: dict[str, DatasetOut] = {}
    for d in datasets:
        previous = last.get(d.source_id)
        last[d.source_id] = d
        if previous is None:
            continue
        start = max(previous.valid_from, d.valid_from)
        end = min(start + dt.timedelta(days=CHANGE_WINDOW_DAYS - 1), previous.valid_to, d.valid_to)
        if start <= end:
            pairs.append((previous, d, start, end))
    if not pairs:
        return {}
    # dos ventanas por pareja: la del conjunto anterior (par) y la del nuevo (impar)
    rows = await conn.fetch(
        sql,
        ids,
        [d.id for previous, new, _, _ in pairs for d in (previous, new)],
        [start for _, _, start, _ in pairs for _ in range(2)],
        [end for _, _, _, end in pairs for _ in range(2)],
        list(range(2 * len(pairs))),
    )
    counts = {(r["entity_id"], r["k"]): r["n"] for r in rows}
    return {
        (key, new.id): HistoryChangeOut(
            previous_dataset_id=previous.id,
            previous_retrieved_on=previous.retrieved_on,
            date_from=start,
            date_to=end,
            trains_before=counts.get((key, 2 * i), 0),
            trains_after=counts.get((key, 2 * i + 1), 0),
        )
        for key in ids
        for i, (previous, new, start, end) in enumerate(pairs)
    }


async def _histories(
    conn: asyncpg.Connection,
    sql: str,
    window_sql: str,
    ids: list[str],
    refs: dict[str, dt.date] | None,
) -> dict[str, list[HistoryPointOut]]:
    """Un punto por conjunto de datos, del descargado antes al más reciente.

    Cada conjunto se cuenta en su propio día de referencia y sin mirar cuál está activo: es lo que
    decía ese fichero de horarios cuando se descargó. Un conjunto sin trenes aquí da un punto con
    cero, que también es un dato (el de otro operador, o una estación que se queda sin servicio).
    """
    if refs is None:
        refs = await datasets_repo.reference_dates(conn)
    datasets = [d for d in await datasets_repo.fetch_datasets(conn) if d.id in refs]
    rows = await conn.fetch(sql, ids, [d.id for d in datasets], [refs[d.id] for d in datasets])
    by_dataset: dict[tuple[str, str], Counter[str]] = {}
    for r in rows:
        by_dataset.setdefault((r["entity_id"], r["dataset_id"]), Counter())[r["product"]] = r["n"]
    changes = await _changes(conn, window_sql, ids, datasets)
    result = {}
    for key in ids:
        points = []
        for d in datasets:
            products = by_dataset.get((key, d.id), Counter())
            points.append(
                HistoryPointOut(
                    dataset_id=d.id,
                    source_id=d.source_id,
                    operator_id=d.operator_id,
                    retrieved_on=d.retrieved_on,
                    date=refs[d.id],
                    trains=sum(products.values()),
                    products=[
                        HistoryProductOut(product=p, trains=n)
                        for p, n in sorted(products.items(), key=lambda kv: (-kv[1], kv[0]))
                    ],
                    change=changes.get((key, d.id)),
                )
            )
        result[key] = points
    return result


async def node_histories(
    conn: asyncpg.Connection, ids: list[str], refs: dict[str, dt.date] | None = None
) -> dict[str, list[HistoryPointOut]]:
    """Cuenta en las mismas fechas todas las estaciones solicitadas, incluso las que dan cero."""
    return await _histories(conn, NODE_HISTORY_SQL, NODE_WINDOW_SQL, ids, refs)


async def segment_histories(
    conn: asyncpg.Connection, ids: list[str], refs: dict[str, dt.date] | None = None
) -> dict[str, list[HistoryPointOut]]:
    """Consulta conjunta para la exportación o un único tramo para la API."""
    return await _histories(conn, SEGMENT_HISTORY_SQL, SEGMENT_WINDOW_SQL, ids, refs)


async def node_history(
    conn: asyncpg.Connection, node_id: str, refs: dict[str, dt.date] | None = None
) -> list[HistoryPointOut]:
    """Trenes que paran en un nodo según cada conjunto de datos, en el día de referencia de cada uno.

    ``refs`` son los días de referencia ya calculados (:func:`datasets_repo.reference_dates`), para
    no repetirlos al exportar todos los nodos.
    """
    return (await node_histories(conn, [node_id], refs))[node_id]


async def segment_history(
    conn: asyncpg.Connection, segment_id: str, refs: dict[str, dt.date] | None = None
) -> list[HistoryPointOut]:
    """Trenes que recorren un tramo según cada conjunto de datos, en su día de referencia."""
    return (await segment_histories(conn, [segment_id], refs))[segment_id]


def fmt_time(seconds: float) -> str:
    """Segundos desde la medianoche del día de servicio → ``HH:MM``, con ``(+1)`` pasada la medianoche."""
    s = round(seconds)
    h, rem = divmod(s, 3600)
    suffix = " (+1)" if h >= 24 else ""
    return f"{h % 24:02d}:{rem // 60:02d}{suffix}"
