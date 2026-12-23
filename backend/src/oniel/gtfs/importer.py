"""Importación idempotente de servicios GTFS que recorren las líneas cargadas.

Un mismo fichero GTFS alimenta todas las líneas: cada viaje se guarda una sola vez y su paso
por los tramos se calcula línea a línea con la asignación de paradas de cada especificación. Un
tren que cambia de línea a mitad de recorrido (``route_overrides``) produce pasos en cada una
solo entre las paradas que le corresponden.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import re
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from contextlib import nullcontext
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any, Literal

import asyncpg
import logfire

from oniel.domain.availability import E1_498, E1_506, calendar_limits
from oniel.domain.schemas import CalendarLimit
from oniel.gtfs.history import PendingImport
from oniel.gtfs.reader import GtfsFeed, GtfsTrip, read_feed, rename_stops
from oniel.gtfs.trips import (
    LoadedLine,
    TripsByStop,
    bypasses_of,
    calls_for_trip,
    calls_on_line,
    link_far_node,
    route_for_trip,
    select_trips_for_spec,
)
from oniel.network.spec import TripChange, load_network_spec
from oniel.sim.passes import LineNode, LineSegment, SegmentPass, StopCall, resolve_passes

__all__ = ["calls_for_trip", "import_gtfs", "load_line_model", "select_trips_for_spec"]


async def load_line_model(
    conn: asyncpg.Connection, line_id: str
) -> tuple[dict[str, LineNode], list[LineSegment]]:
    node_rows = await conn.fetch(
        "SELECT n.id, n.name, ln.km, n.lon, n.lat FROM nodes n JOIN line_nodes ln ON ln.node_id = n.id WHERE ln.line_id = $1",
        line_id,
    )
    seg_rows = await conn.fetch(
        """
        SELECT s.id, least(a.km, b.km) AS km_from, greatest(a.km, b.km) AS km_to,
               a.seq < b.seq AS same_direction
        FROM lines l JOIN segments s ON s.line_id = l.id OR s.id = ANY(l.shared_segment_ids)
        JOIN line_nodes a ON a.line_id = l.id AND a.node_id = s.from_node_id
        JOIN line_nodes b ON b.line_id = l.id AND b.node_id = s.to_node_id
        WHERE l.id = $1 ORDER BY least(a.seq, b.seq)
        """,
        line_id,
    )
    nodes = {
        r["id"]: LineNode(r["id"], float(r["km"]), r["lon"], r["lat"], r["name"]) for r in node_rows
    }
    segments = [
        LineSegment(r["id"], float(r["km_from"]), float(r["km_to"]), r["same_direction"])
        for r in seg_rows
    ]
    return nodes, segments


@dataclass
class _TripPlan:
    trip: GtfsTrip
    calls: list[StopCall]
    passes: list[SegmentPass] = field(default_factory=list)
    resolutions: list[Literal["completa", "parcial"]] = field(default_factory=list)
    lines: list[str] = field(default_factory=list)

    # La variante observada y el recorrido de referencia comparten calendario GTFS.
    active_dates: set[dt.date] | None = None
    itinerary_line_id: str | None = None
    itinerary_sources: dict[dt.date, str] = field(default_factory=dict)
    observed_passes: dict[str, str] = field(default_factory=dict)

    @property
    def resolution(self) -> Literal["completa", "parcial"]:
        return "completa" if all(r == "completa" for r in self.resolutions) else "parcial"


@dataclass(frozen=True)
class _ParallelPass:
    original: str
    replacement: str
    source: str


def _swap_parallel_pass(
    passes: list[SegmentPass], path: _ParallelPass, code: str, basis: str
) -> list[SegmentPass]:
    """Cambia el paso por una vía al de la otra, entre los mismos extremos y a la misma hora."""
    previous = [p for p in passes if p.segment_id == path.original]
    if (
        len(previous) != 1
        or previous[0].later_passes
        or any(p.segment_id == path.replacement for p in passes)
    ):
        raise ValueError(f"No hay un único paso por {path.original} en {code}")
    # El intervalo de paso se conserva entre los mismos extremos, sin parada comercial.
    alt = replace(previous[0], segment_id=path.replacement, basis=basis)
    return [alt if p is previous[0] else p for p in passes]


def _apply_usual_tracks(plans: dict[str, _TripPlan], usual: dict[str, list[_ParallelPass]]) -> None:
    """Lleva por su vía habitual los trenes que la tienen, todos los días de su calendario."""
    for code, paths in usual.items():
        plan = plans.get(code)
        if plan is None:
            raise ValueError(f"Falta el recorrido de referencia de {code}")
        for path in paths:
            plan.passes = _swap_parallel_pass(
                plan.passes,
                path,
                code,
                "Vía habitual de los trenes en este sentido según las posiciones publicadas por"
                " Renfe. Los tiempos entre paradas son estimados.",
            )
            plan.lines.append(path.replacement.split(":")[0])


def _separate_observed_days(
    plans: dict[str, _TripPlan],
    feed: GtfsFeed,
    changes: dict[str, dict[dt.date, list[_ParallelPass]]],
) -> GtfsFeed:
    """Separa las circulaciones y enlaza cada billete con el tren de ese día."""
    if not changes:
        return feed
    # Una plaza regional solo hereda la variante si atraviesa el tramo observado.
    changes = {code: dict(days) for code, days in changes.items()}
    for (seat, day), vehicle in feed.shared_runs.items():
        paths = changes.get(vehicle, {}).get(day)
        ticket = plans.get(seat)
        if not paths or ticket is None:
            continue
        segments = {p.segment_id for p in ticket.passes}
        shared = [path for path in paths if path.original in segments]
        if shared:
            days = changes.setdefault(seat, {})
            if days.setdefault(day, shared) != shared:
                raise ValueError(f"Itinerarios incompatibles de la plaza {seat} el {day}")
    aliases: dict[tuple[str, dt.date], str] = {}
    for code, by_day in changes.items():
        plan = plans.get(code)
        if plan is None:
            raise ValueError(f"Falta el recorrido de referencia de {code}")
        dates = feed.service_dates[plan.trip.service_id]
        if not by_day or not by_day.keys() <= dates or plan.itinerary_line_id:
            raise ValueError(f"Fecha ausente o ya acreditada en {code}")
        rest = dates.difference(by_day)
        for day, paths in by_day.items():
            if not paths or len({p.original for p in paths}) != len(paths):
                raise ValueError(f"Revisar las vías observadas de {code} el {day}")
            passes = list(plan.passes)
            sources: dict[str, str] = {}
            links = []
            for path in paths:
                if path.replacement in sources or path.original in sources:
                    raise ValueError(f"No hay un único paso por {path.original} en {code}")
                passes = _swap_parallel_pass(
                    passes,
                    path,
                    code,
                    "Itinerario por la variante según la posición publicada del tren ese día. Los tiempos entre paradas son estimados.",
                )
                sources[path.replacement] = path.source
                links.append(path.replacement.split(":")[0])
            key = code if len(dates) == 1 else f"{code}@{day}"
            aliases[code, day] = key
            if key != code and (key in feed.trips or key in plans):
                raise ValueError(f"Ya existe la variante {key}")
            # La ficha general retiene la primera referencia. Cada paso remite a su propia prueba.
            plans[key] = replace(
                plan,
                trip=replace(plan.trip, trip_id=key),
                active_dates={day},
                passes=passes,
                lines=[*plan.lines, *links],
                itinerary_line_id=links[0],
                itinerary_sources={day: paths[0].source},
                observed_passes=sources if len(paths) > 1 else {},
            )
        if rest:
            plan.active_dates = rest
        elif len(dates) > 1:
            del plans[code]

    # Los identificadores originales se conservan en el horario y en las fechas sin cambios.
    return replace(
        feed,
        shared_runs={
            (aliases.get((seat, day), seat), day): aliases.get((vehicle, day), vehicle)
            for (seat, day), vehicle in feed.shared_runs.items()
        },
        seat_order={
            (aliases.get((seat, day), seat), day): order
            for (seat, day), order in feed.seat_order.items()
        },
    )


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def retrieved_on_from_name(path: Path) -> dt.date | None:
    """Fecha de descarga escrita en el nombre del fichero (``…_2026-11-08.zip``), si la lleva."""
    found = re.search(r"\d{4}-\d{2}-\d{2}", path.name)
    return dt.date.fromisoformat(found.group()) if found else None


async def upsert_dataset(
    conn: asyncpg.Connection,
    *,
    source_id: str,
    operator_id: str,
    file: str,
    sha256: str,
    retrieved_on: dt.date,
    valid_from: dt.date,
    valid_to: dt.date,
    limits: tuple[CalendarLimit, ...],
    sole_extract: bool = False,
) -> tuple[str, bool]:
    """Crea el conjunto de datos de un fichero o reutiliza el que ya tiene su SHA-256.

    Devuelve su id y si se ha reutilizado. El id es legible y estable (fuente y fecha de descarga);
    si otro fichero distinto de la misma fuente y el mismo día ya lo ocupa, se le añade el
    principio del SHA-256. Dos recortes crecientes de la misma publicación de la E1
    conservan el identificador de la primera descarga en la carga completa.
    """
    observations = [item.model_dump(mode="json") for item in limits]
    existing: str | None = await conn.fetchval("SELECT id FROM datasets WHERE sha256 = $1", sha256)
    # Los dos recortes de la E1 pertenecen a la misma publicación. El segundo
    # añade ocho viajes. Solo al sustituir el único recorte de la edición inicial
    # se conserva su clave inicial, también si se parte de una base vacía.
    first_seen = retrieved_on
    if (
        sole_extract
        and source_id == "euskotren-e1-gtfs"
        and operator_id == "euskotren"
        and sha256 == E1_506
        and retrieved_on == dt.date(2026, 12, 21)
        and (valid_from, valid_to) == (dt.date(2026, 12, 19), dt.date(2027, 1, 24))
    ):
        first_seen = dt.date(2026, 12, 20)
        if existing is None:
            existing = await conn.fetchval(
                """SELECT id FROM datasets
                   WHERE id=$1 AND sha256=$2 AND source_id=$3 AND operator_id=$4
                     AND retrieved_on=$5 AND valid_from=$6 AND valid_to=$7
                   FOR UPDATE""",
                f"{source_id}-{first_seen.isoformat()}",
                E1_498,
                source_id,
                operator_id,
                first_seen,
                valid_from,
                valid_to,
            )
    if existing is not None:
        await conn.execute(
            """
            UPDATE datasets SET source_id=$2, operator_id=$3, file=$4, retrieved_on=$5, valid_from=$6,
                                valid_to=$7, calendar_limits=$8, sha256=$9, imported_at=now()
            WHERE id=$1
            """,
            existing,
            source_id,
            operator_id,
            file,
            retrieved_on,
            valid_from,
            valid_to,
            observations,
            sha256,
        )
        return existing, True
    dataset_id = f"{source_id}-{first_seen.isoformat()}"
    if await conn.fetchval("SELECT 1 FROM datasets WHERE id = $1", dataset_id):
        dataset_id = f"{dataset_id}-{sha256[:8]}"
    await conn.execute(
        """
        INSERT INTO datasets (id, source_id, operator_id, file, sha256, retrieved_on, valid_from, valid_to, calendar_limits)
        VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9)
        """,
        dataset_id,
        source_id,
        operator_id,
        file,
        sha256,
        retrieved_on,
        valid_from,
        valid_to,
        observations,
    )
    return dataset_id, False


async def analyze_passes(conn: asyncpg.Connection) -> None:
    """Actualiza las estimaciones de las uniones de días y pasos tras la carga."""
    # Con las estadísticas de ayer, PostgreSQL puede estimar un único paso
    # para la nueva edición y volver a recorrer sus días por cada tramo.
    await conn.execute(
        "ANALYZE service_dates (dataset_id, service_id, service_date), "
        "service_segment_passes (dataset_id, service_id, segment_id)"
    )


@dataclass(frozen=True)
class GtfsNetwork:
    """Geometría y reglas comunes a todos los horarios de una importación de red."""

    lines: tuple[LoadedLine, ...]


async def load_gtfs_network(conn: asyncpg.Connection, paths: Sequence[Path]) -> GtfsNetwork:
    lines = []
    for path in paths:
        spec = load_network_spec(path)
        lines.append(LoadedLine(spec, *await load_line_model(conn, spec.line.id)))
    return GtfsNetwork(tuple(lines))


async def import_gtfs(
    conn: asyncpg.Connection,
    feed_path: Path,
    spec_paths: Path | Sequence[Path] | GtfsNetwork,
    *,
    source_id: str,
    operator_id: str,
    retrieved_on: dt.date | None = None,
    data_dir: Path | None = None,
    product: str | None = None,
    stop_id_prefix: str | None = None,
    stop_id_aliases: Mapping[str, str] | None = None,
    train_number_field: str = "trip_short_name",
    trip_changes: Sequence[TripChange] = (),
    active_from: dt.date | None = None,
    names_stops: bool = True,
    defer_analyze: bool = False,
    sole_extract: bool = False,
    checked: list[int] | None = None,
) -> dict[str, Any]:
    """Importa un fichero GTFS como conjunto de datos, sin tocar los demás conjuntos.

    El conjunto se identifica por el SHA-256 del fichero: repetir la importación del mismo fichero
    sustituye sus servicios (las reglas de recorrido pueden haber cambiado) y no duplica nada.
    ``retrieved_on`` es el día de descarga; si no se da, se lee del nombre del fichero. Con
    ``product`` todos los trenes del fichero se rotulan con ese nombre en vez de con el suyo, y con
    ``stop_id_prefix`` se quita ese prefijo de sus códigos de parada (véase ``FeedSpec``) y con
    ``stop_id_aliases`` se cambian por el de Adif los códigos que trae distintos. Con
    ``names_stops`` a ``False`` el fichero no pone nombre ni coordenadas a las paradas asignadas.
    ``import all`` pasa ``defer_analyze=True`` para actualizar las estadísticas una vez por lote.
    """
    retrieved = retrieved_on or retrieved_on_from_name(feed_path)
    if retrieved is None:
        raise ValueError(
            f"{feed_path.name} no lleva la fecha de descarga en el nombre: hay que indicarla"
        )
    file = feed_path.name
    if data_dir is not None and feed_path.resolve().is_relative_to(data_dir.resolve()):
        file = feed_path.resolve().relative_to(data_dir.resolve()).as_posix()
    if isinstance(spec_paths, GtfsNetwork):
        network = spec_paths
    else:
        paths = [spec_paths] if isinstance(spec_paths, Path) else spec_paths
        network = await load_gtfs_network(conn, paths)
    specs = [line.spec for line in network.lines]
    with logfire.span("import gtfs {feed}", feed=feed_path.name):
        feed = read_feed(
            feed_path,
            stop_id_prefix=stop_id_prefix,
            stop_id_aliases=stop_id_aliases,
            train_number_field=train_number_field,
            trip_changes=trip_changes,
            active_from=active_from,
        )
        if product:
            for trip in feed.trips.values():
                trip.product = product
        # El nombre y la posición que el fichero da a cada parada, antes de cambiar ninguno: es lo
        # que se guarda con la asignación de la parada.
        own_stops = dict(feed.stops)
        if not names_stops:
            # Sus paradas llevan el código de Adif con otro nombre: se muestran con el que ya les
            # han puesto los ficheros oficiales.
            named = await conn.fetch(
                "SELECT stop_id, stop_name FROM stop_mappings WHERE stop_name IS NOT NULL"
            )
            rename_stops(feed, {r["stop_id"]: r["stop_name"] for r in named})
        # Una parada que es un nodo cargado se llama como el nodo, sea de quien sea el fichero: así
        # la cabecera, el destino y las paradas de un tren llevan el nombre que la estación tiene
        # en el mapa y en su ficha, y no «Vigo Urzaiz» en un renglón y «Vigo-Urzáiz» en otro.
        node_names = await conn.fetch(
            "SELECT m.stop_id, n.name FROM stop_mappings m JOIN nodes n ON n.id = m.node_id"
        )
        rename_stops(feed, {r["stop_id"]: r["name"] for r in node_names})
        plans: dict[str, _TripPlan] = {}
        variants: dict[str, dict[dt.date, list[_ParallelPass]]] = {}
        usual: dict[str, list[_ParallelPass]] = {}
        per_line: dict[str, dict[str, Any]] = {}
        unmapped: Counter[str] = Counter()
        index = TripsByStop(feed)
        for current in network.lines:
            spec, nodes, segments = current.spec, current.nodes, current.segments
            if not segments:
                raise RuntimeError(
                    f"primero hay que importar la red de {spec.line.id} (oniel-data import network)"
                )
            if spec.line.bypass_of is not None:
                continue  # sus pasos salen al resolver la línea de la que es baipás
            others = [line for line in network.lines if line.line_id != spec.line.id]
            bypasses = bypasses_of(current, others)
            far_node = link_far_node(current, others)
            kinds: Counter[str] = Counter()
            resolutions: Counter[str] = Counter()
            rules: Counter[str] = Counter()
            trips = select_trips_for_spec(index.candidates(spec), spec, include_unconfirmed=True)
            imported_numbers: set[str] = set()
            own_ids = {s.id for s in segments}
            for trip in trips:
                route = route_for_trip(spec, trip)
                if route is not None and (original := route.override.replaces_segment):
                    if len(segments) != 1:
                        raise ValueError(f"La variante {spec.line.id} necesita un único tramo")
                    new = segments[0].id
                    if original.split(":")[1:] != new.split(":")[1:] or not any(
                        section.id == original for other in others for section in other.segments
                    ):
                        raise ValueError(f"Falta el tramo {original} con los extremos de {new}")
                    if habitual := route.override.usual_source_id:
                        usual.setdefault(trip.trip_id, []).append(
                            _ParallelPass(original, new, habitual)
                        )
                        rules[route.override.id] += 1
                        continue
                    for day, source in route.observed_sources(
                        trip, feed.service_dates.get(trip.service_id, set()), operator_id
                    ).items():
                        changes = variants.setdefault(trip.trip_id, {})
                        changes.setdefault(day, []).append(_ParallelPass(original, new, source))
                        rules[route.override.id] += 1
                        imported_numbers.add(trip.train_number)
                    continue
                calls = calls_for_trip(trip, feed, spec, nodes=nodes, others=others, route=route)
                plan = plans.setdefault(trip.trip_id, _TripPlan(trip, calls))
                if route is not None and route.override.observations is not None:
                    plan.itinerary_line_id = spec.line.id
                    plan.itinerary_sources = route.observed_sources(
                        trip, feed.service_dates.get(trip.service_id, set()), operator_id
                    )
                    if not plan.itinerary_sources:
                        continue
                if route is not None:
                    rules[route.override.id] += 1
                imported_numbers.add(trip.train_number)
                line_calls = calls_on_line(calls, route)
                for c in line_calls:
                    if c.node_id is None and not c.exit_node_ids:
                        unmapped[f"{spec.line.id}: {c.stop_id} {c.stop_name}"] += 1
                # En un enlace observado, la evidencia es la posición publicada para ese día.
                reason_node = (
                    None if route and route.override.observations is not None else far_node
                )
                passes, resolution = resolve_passes(
                    line_calls,
                    nodes,
                    segments,
                    bypasses,
                    reason_node,
                    unresolved_between_nodes=route.override.unresolved_between_nodes
                    if route
                    else None,
                )
                resolutions[resolution] += 1
                kinds.update(p.kind for p in passes if p.segment_id in own_ids)
                _add_passes(plan.passes, passes, line_calls)
                plan.resolutions.append(resolution)
                plan.lines.append(spec.line.id)
            per_line[spec.line.id] = {
                "trips": sum(resolutions.values()),
                "train_numbers": len(imported_numbers),
                "passes": dict(kinds),
                "resolution": dict(resolutions),
                "route_overrides": dict(rules),
            }
        _apply_usual_tracks(plans, usual)
        feed = _separate_observed_days(plans, feed, variants)
        _check_shared_runs(plans, feed)
        # Un baipás lleva los trenes que la línea de la que sale ha mandado por él.
        for current in network.lines:
            spec = current.spec
            if spec.line.bypass_of is None and not any(
                r.replaces_segment for r in spec.route_overrides
            ):
                continue
            own_ids = {s.id for s in current.segments}
            through = [
                (plan, [p for p in plan.passes if p.segment_id in own_ids])
                for plan in plans.values()
            ]
            through = [(plan, passes) for plan, passes in through if passes]
            per_line[spec.line.id] = {
                "trips": len(through),
                "train_numbers": len({plan.trip.train_number for plan, _ in through}),
                "passes": dict(Counter(p.kind for _, passes in through for p in passes)),
                "resolution": dict(Counter(plan.resolution for plan, _ in through)),
                "route_overrides": per_line.get(spec.line.id, {}).get("route_overrides", {}),
            }
        feed_version = (
            f"{feed_path.name}:{feed.feed_start.isoformat()}..{feed.feed_end.isoformat()}"
        )
        # Si falla un fichero de la carga completa se revierte todo el lote.
        batch = defer_analyze and conn.is_in_transaction()
        async with nullcontext() if batch else conn.transaction():
            sha256 = file_sha256(feed_path)
            dataset_id, reused = await upsert_dataset(
                conn,
                source_id=source_id,
                operator_id=operator_id,
                file=file,
                sha256=sha256,
                retrieved_on=retrieved,
                valid_from=feed.feed_start,
                valid_to=feed.feed_end,
                sole_extract=batch and sole_extract,
                limits=calendar_limits(
                    source_id, feed.feed_start, feed.feed_end, feed.daily_numbers()
                ),
            )
            all_kinds: Counter[str] = Counter()
            for plan in plans.values():
                all_kinds.update(p.kind for p in plan.passes)
            stats: dict[str, Any] = {
                "dataset": {
                    "id": dataset_id,
                    "sha256": sha256,
                    "retrieved_on": retrieved.isoformat(),
                    "reused": reused,
                },
                "feed_version": feed_version,
                "trips_in_feed": feed.trips_in_file,
                "merged_train_numbers": feed.merged_train_numbers,
                "trips_imported": len(plans),
                "train_numbers": len({p.trip.train_number for p in plans.values()}),
                "passes": dict(all_kinds),
                "resolution": dict(Counter(p.resolution for p in plans.values())),
                "lines": per_line,
                "unmapped_stops": dict(unmapped),
                "feed_start": feed.feed_start.isoformat(),
                "feed_end": feed.feed_end.isoformat(),
            }
            history = PendingImport(source_id, feed_version, stats)
            if checked is None or not reused:
                await history.record(conn)
            await _insert_services(
                conn, plans.values(), feed, dataset_id, operator_id, history, reused=reused
            )
            await history.finish(conn, checked)
            if not defer_analyze:
                await analyze_passes(conn)
            # Nombre y coordenadas de las paradas asignadas: los pone un fichero con sus propios
            # códigos, no uno que toma prestados los de Adif quitando un prefijo ni una
            # compilación no oficial que los usa con otros nombres.
            await conn.executemany(
                "UPDATE stop_mappings SET stop_name=$2, lon=$3, lat=$4, source_id=$5 WHERE stop_id=$1 "
                "AND (stop_name, lon, lat, source_id) IS DISTINCT FROM ($2, $3, $4, $5)",
                [
                    (stop_id, stop.name, stop.lon, stop.lat, source_id)
                    for spec in ([] if stop_id_prefix or not names_stops else specs)
                    for stop_id in spec.stop_mappings
                    if (stop := own_stops.get(stop_id))
                ],
            )
        logfire.info("gtfs imported", **{k: v for k, v in stats.items() if k != "unmapped_stops"})
        return stats


def _add_passes(
    known: list[SegmentPass], incoming: Sequence[SegmentPass], calls: Sequence[StopCall]
) -> None:
    """Un paso por tren y tramo, con las dos visitas si invierte en la estación común.

    En Huesca las dos líneas ya resuelven la ida y la vuelta. En Miranda la 100
    y la 700 aportan una visita cada una. La que llega puede ser la segunda que
    se importa. La parada publicada tiene que separar ambos intervalos.
    """
    positions = {p.segment_id: i for i, p in enumerate(known)}
    for p in incoming:
        i = positions.get(p.segment_id)
        if i is None:
            known.append(p)
            continue
        owner = known[i]
        if (
            owner.later_passes
            or p.later_passes
            or owner.km_increasing is None
            or p.km_increasing is None
            or owner.km_increasing == p.km_increasing
            or owner.enter_s is None
            or p.enter_s is None
            or owner.exit_s is None
            or p.exit_s is None
        ):
            continue
        if owner.exit_s <= p.enter_s:
            arrival, departure = owner, p
        elif p.exit_s <= owner.enter_s:
            arrival, departure = p, owner
        else:
            continue
        _, start, end = p.segment_id.split(":")
        station = end if arrival.km_increasing else start
        if any(
            c.node_id == station
            and not c.repeats_previous
            and c.arrival_s == arrival.exit_s
            and c.departure_s == departure.enter_s
            for c in calls
        ):
            known[i] = replace(arrival, later_passes=(departure,))


def _check_shared_runs(plans: dict[str, _TripPlan], feed: GtfsFeed) -> None:
    """El billete no puede perder un tramo al contar solo el tren que lo admite."""
    occupied: dict[tuple[str, dt.date], set[str]] = {}
    for (code, day), vehicle in feed.shared_runs.items():
        ticket = plans.get(code)
        if ticket is None:
            continue
        train = plans.get(vehicle)
        if not train or (train.active_dates is not None and day not in train.active_dates):
            raise ValueError(f"Falta el tren de la oferta regional {code} el {day}")
        if ticket.active_dates is not None and day not in ticket.active_dates:
            raise ValueError(f"Comprobar el itinerario de la oferta regional {code} el {day}")
        route = {(p.segment_id, p.km_increasing) for p in train.passes}
        if any((p.segment_id, p.km_increasing) not in route for p in ticket.passes):
            raise ValueError(f"La oferta {code} recorre tramos distintos de su tren el {day}")
        # El intervalo de paradas ya se ha comprobado. Una inversión de
        # marcha puede hacer que dos intervalos recorran una misma sección.
        previous = occupied.setdefault((vehicle, day), set())
        segments = {p.segment_id for p in ticket.passes}
        if not previous.isdisjoint(segments):
            raise ValueError(f"Dos billetes del mismo tren coinciden en un tramo el {day}: {code}")
        previous.update(segments)


# Nombres internos. Ni el fichero ni los valores del GTFS forman parte del SQL.
_KEYS = {
    "services": ("id",),
    "service_dates": ("service_id", "service_date"),
    "service_stops": ("service_id", "seq"),
    "service_segment_passes": ("service_id", "segment_id"),
    "later_segment_passes": ("service_id", "segment_id", "ordinal"),
    "observed_segment_passes": ("service_id", "segment_id"),
}


_TYPES = {
    "valid_from": "date",
    "valid_to": "date",
    "service_date": "date",
    "import_run_id": "integer",
    "seq": "integer",
    "arrival_s": "integer",
    "departure_s": "integer",
    "pickup_type": "integer",
    "drop_off_type": "integer",
    "enter_s": "numeric",
    "exit_s": "numeric",
    "enter_margin_s": "numeric",
    "exit_margin_s": "numeric",
    "km_increasing": "boolean",
    "ordinal": "smallint",
    "seat_order": "smallint",
}


async def _write_rows(
    conn: asyncpg.Connection,
    table: str,
    *,
    records: Sequence[tuple[Any, ...]],
    columns: list[str],
    dataset_id: str,
    reused: bool,
    history: PendingImport | None = None,
) -> None:
    """Copia la primera edición. Al recalcularla solo sustituye las filas distintas.

    Compara en PostgreSQL, después de redondear a la precisión de cada columna.
    Cada fichero usa un parámetro por columna, sin crear relaciones
    auxiliares. Se procesan antes los padres que sus dependientes.
    """
    keys = _KEYS[table]
    if not reused:
        if records:
            await conn.copy_records_to_table(table, records=records, columns=columns)
        return
    if not records:
        status = await conn.execute(f"DELETE FROM {table} WHERE dataset_id = $1", dataset_id)
        if history is not None and status != "DELETE 0":
            await history.record(conn)
        return
    primary = ", ".join(("dataset_id", *keys))
    match = " AND ".join(f"t.{k} = n.{k}" for k in ("dataset_id", *keys))
    # La cabecera conserva la referencia a la carga que escribió su contenido.
    # Una comprobación sin cambios comparte cabecera con las otras del mismo lote.
    compare = [c for c in columns if c != "import_run_id"]
    old = ", ".join(f"t.{c}" for c in compare)
    # Enviamos columnas con tipos básicos. No guardamos en la conexión el
    # tipo compuesto de una tabla que una migración podría sustituir.
    names = ", ".join(columns)
    params = ", ".join(f"${i}::{_TYPES.get(c, 'text')}[]" for i, c in enumerate(columns, 2))
    new = ", ".join(
        f"n.{c}::numeric(9,1)" if _TYPES.get(c) == "numeric" else f"n.{c}" for c in compare
    )
    # Al dar de baja un tren deben desaparecer también sus fechas, paradas y pasos.
    # Al corregir su cabecera los hijos se cotejan por separado. Borrar la cabecera
    # los borraría todos en cascada, aunque siguieran siendo idénticos.
    only_missing = "AND d.position IS NULL" if table == "services" else ""
    # ctid solo identifica la versión leída y borrada dentro de esta sentencia.
    # Se copian también todas las claves repetidas para que falle la restricción
    # de la tabla real, aunque las filas ya estuvieran y fuesen idénticas.
    changed = await conn.fetchval(
        f"""
        WITH wanted AS (
            SELECT x.*, count(*) OVER (PARTITION BY {primary}) AS copies
            FROM unnest({params}) WITH ORDINALITY AS x ({names})
        ), delta AS (
            SELECT t.ctid AS obsolete, n.ordinality AS position
            FROM (SELECT ctid, * FROM {table} WHERE dataset_id = $1) AS t
            FULL JOIN wanted AS n ON {match}
            WHERE n.copies > 1 OR ({old}) IS DISTINCT FROM ({new})
        ), removed AS (
            DELETE FROM {table} t USING delta d WHERE t.ctid = d.obsolete {only_missing}
        )
        SELECT CASE WHEN count(*) > 0 THEN
            coalesce(array_agg(position) FILTER (WHERE position IS NOT NULL), ARRAY[]::bigint[])
        END FROM delta
        """,
        dataset_id,
        *zip(*records, strict=True),
    )
    # NULL indica igualdad. Una lista vacía indica que solo hubo bajas.
    if changed is None:
        return
    if history is not None:
        await history.record(conn)
    if changed:
        rows = (records[i - 1] for i in changed)
        if history is not None and table == "services":
            # La clave foránea ha de existir antes de copiar la primera cabecera.
            assert columns[-1] == "import_run_id" and history.run_id is not None
            rows = ((*row[:-1], history.run_id) for row in rows)
        if table == "services":
            headers = list(rows)
            fields = ", ".join(f"{c} = n.{c}" for c in columns if c not in ("dataset_id", "id"))
            updated = await conn.fetch(
                f"""
                UPDATE services t SET {fields}
                FROM unnest({params}) WITH ORDINALITY AS n ({names})
                WHERE t.dataset_id = $1 AND {match}
                RETURNING n.ordinality
                """,
                dataset_id,
                *zip(*headers, strict=True),
            )
            # Cada destino se actualiza una sola vez. Si una clave se repite,
            # la otra posición llega a COPY y falla la restricción de la tabla.
            done = {r["ordinality"] for r in updated}
            if len(done) == len(headers):
                return
            rows = (row for i, row in enumerate(headers, 1) if i not in done)
        await conn.copy_records_to_table(table, records=rows, columns=columns)


async def _insert_services(
    conn: asyncpg.Connection,
    plans: Iterable[_TripPlan],
    feed: GtfsFeed,
    dataset_id: str,
    operator_id: str,
    history: PendingImport,
    *,
    reused: bool,
) -> None:
    """Guarda los trenes de un fichero con una copia por tabla, no con varias sentencias por tren.

    Un fichero de Renfe trae unos 4.000 trenes: sentencia a sentencia eran unas 14.000 idas y
    vueltas a la base, que es lo que más tardaba de la importación en producción. Un tren sin
    ningún día de circulación no se guarda.
    """
    services: list[tuple[Any, ...]] = []
    service_dates: list[tuple[Any, ...]] = []
    stops: list[tuple[Any, ...]] = []
    passes: list[tuple[Any, ...]] = []
    later_passes: list[tuple[Any, ...]] = []
    observed: list[tuple[str, str, str, str]] = []
    for plan in plans:
        dates = sorted(
            feed.service_dates.get(plan.trip.service_id, set())
            if plan.active_dates is None
            else plan.active_dates
        )
        if not dates:
            continue
        trip, calls = plan.trip, plan.calls
        first, last = calls[0], calls[-1]
        services.append(
            (
                dataset_id,
                trip.trip_id,
                operator_id,
                trip.train_number,
                trip.product or "tren",
                first.stop_id,
                first.stop_name,
                last.stop_id,
                last.stop_name,
                dates[0],
                dates[-1],
                trip.route_id,
                trip.service_id,
                plan.resolution,
                history.run_id,
            )
        )
        service_dates.extend(
            (
                dataset_id,
                trip.trip_id,
                d,
                plan.itinerary_line_id,
                plan.itinerary_sources.get(d),
                feed.shared_runs.get((trip.trip_id, d)),
                feed.seat_order.get((trip.trip_id, d), 1),
            )
            for d in dates
        )
        stops.extend(
            (
                dataset_id,
                trip.trip_id,
                c.seq,
                c.stop_id,
                c.stop_name,
                c.arrival_s,
                c.departure_s,
                st.pickup_type,
                st.drop_off_type,
            )
            for c, st in zip(calls, trip.stop_times, strict=True)
        )
        if plan.observed_passes and len(dates) != 1:
            raise ValueError(f"Se necesita una fecha para cada paso de {trip.trip_id}")
        observed.extend(
            (dataset_id, trip.trip_id, segment_id, source_id)
            for segment_id, source_id in plan.observed_passes.items()
        )
        for first_pass in plan.passes:
            for ordinal, p in enumerate(first_pass.visits, 1):
                row = (
                    dataset_id,
                    trip.trip_id,
                    p.segment_id,
                    p.kind,
                    p.enter_s,
                    p.exit_s,
                    p.enter_margin_s,
                    p.exit_margin_s,
                    p.km_increasing,
                    p.basis,
                )
                if ordinal == 1:
                    passes.append(row)
                else:
                    later_passes.append((*row, ordinal))
    # Los servicios primero. El segundo paso depende del primero.
    await _write_rows(
        conn,
        dataset_id=dataset_id,
        reused=reused,
        history=history,
        table="services",
        records=services,
        columns=[
            "dataset_id",
            "id",
            "operator_id",
            "train_number",
            "product",
            "origin_stop_id",
            "origin_name",
            "destination_stop_id",
            "destination_name",
            "valid_from",
            "valid_to",
            "gtfs_route_id",
            "gtfs_service_id",
            "resolution",
            "import_run_id",
        ],
    )
    await _write_rows(
        conn,
        dataset_id=dataset_id,
        reused=reused,
        history=history,
        table="service_dates",
        records=service_dates,
        columns=[
            "dataset_id",
            "service_id",
            "service_date",
            "itinerary_line_id",
            "itinerary_source_id",
            "train_service_id",
            "seat_order",
        ],
    )
    await _write_rows(
        conn,
        dataset_id=dataset_id,
        reused=reused,
        history=history,
        table="service_stops",
        records=stops,
        columns=[
            "dataset_id",
            "service_id",
            "seq",
            "stop_id",
            "stop_name",
            "arrival_s",
            "departure_s",
            "pickup_type",
            "drop_off_type",
        ],
    )
    columns = [
        "dataset_id",
        "service_id",
        "segment_id",
        "kind",
        "enter_s",
        "exit_s",
        "enter_margin_s",
        "exit_margin_s",
        "km_increasing",
        "basis",
    ]
    await _write_rows(
        conn,
        dataset_id=dataset_id,
        reused=reused,
        history=history,
        table="service_segment_passes",
        records=passes,
        columns=columns,
    )
    await _write_rows(
        conn,
        dataset_id=dataset_id,
        reused=reused,
        history=history,
        table="later_segment_passes",
        records=later_passes,
        columns=[*columns, "ordinal"],
    )
    await _write_rows(
        conn,
        dataset_id=dataset_id,
        reused=reused,
        history=history,
        table="observed_segment_passes",
        records=observed,
        columns=["dataset_id", "service_id", "segment_id", "source_id"],
    )
