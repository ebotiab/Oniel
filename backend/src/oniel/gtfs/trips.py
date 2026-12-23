"""Qué viajes del GTFS recorren una línea y con qué paradas se resuelve cada uno.

Un viaje se resuelve línea a línea con la asignación de paradas de cada especificación. Las
reglas de recorrido (``route_overrides``) cubren los trenes que cambian de línea a mitad de
camino: dicen entre qué paradas el viaje va por esta línea y, si hace falta, por qué nodo sale
hacia las otras. Las demás líneas cargadas (``LoadedLine``) sirven para medir la distancia por
ellas, aunque el camino hasta la parada cruce más de una, y para explicar en el visor por dónde
sigue el tren.
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from itertools import pairwise

from oniel.geo import Coord, haversine_km
from oniel.gtfs.reader import GtfsFeed, GtfsTrip, select_corridor_trips
from oniel.network.spec import NetworkSpec, RouteOverride, SlowRun, StopMapping
from oniel.sim.passes import Bypass, BypassPiece, ExitDistance, LineNode, LineSegment, StopCall


@dataclass(frozen=True)
class LoadedLine:
    """Una línea cargada: su especificación, sus nodos con kilómetro y coordenadas y sus tramos."""

    spec: NetworkSpec
    nodes: Mapping[str, LineNode]
    segments: Sequence[LineSegment] = ()

    @property
    def line_id(self) -> str:
        return self.spec.line.id

    def node_of_stop(self, stop_id: str) -> LineNode | None:
        mapping = self.spec.stop_mappings.get(stop_id)
        if mapping is None or mapping.node is None:
            return None
        return self.nodes.get(mapping.node)


@dataclass(frozen=True)
class MatchedRoute:
    """Una regla de recorrido aplicada a un viaje concreto."""

    override: RouteOverride
    reversed: bool

    @property
    def first_stop_id(self) -> str | None:
        """Parada en la que el viaje empieza a ir por la línea, en el sentido del viaje."""
        return self.override.to_stop_id if self.reversed else self.override.from_stop_id

    @property
    def last_stop_id(self) -> str | None:
        return self.override.from_stop_id if self.reversed else self.override.to_stop_id

    def observed_sources(
        self, trip: GtfsTrip, dates: set[dt.date], operator_id: str | None = None
    ) -> dict[dt.date, str]:
        return {
            o.date: o.source_id
            for o in self.override.observations or ()
            if o.train_number == trip.train_number
            and o.from_stop_id == self.first_stop_id
            and o.date in dates
            and (operator_id is None or o.operator_id == operator_id)
        }


def match_run(pattern: Sequence[str], stop_ids: Sequence[str]) -> bool | None:
    """``None`` si el viaje no lleva esas paradas seguidas; si las lleva, si es en sentido inverso."""
    pattern = list(pattern)
    ids = list(stop_ids)
    n = len(pattern)
    for i in range(len(ids) - n + 1):
        window = ids[i : i + n]
        if window == pattern:
            return False
        if window == pattern[::-1]:
            return True
    return None


def match_override(override: RouteOverride, stop_ids: Sequence[str]) -> bool | None:
    """``None`` si el viaje no encaja; si encaja, si lo hace en sentido inverso al declarado."""
    return match_run(override.consecutive_stop_ids, stop_ids)


def route_for_trip(spec: NetworkSpec, trip: GtfsTrip) -> MatchedRoute | None:
    """La primera regla de recorrido de la línea que encaja con el viaje, si hay alguna."""
    stop_ids = [st.stop_id for st in trip.stop_times]
    for override in spec.route_overrides:
        if override.train_numbers is not None and trip.train_number not in override.train_numbers:
            continue
        if override.shared_ticket_only and not trip.shared_ticket:
            continue
        if override.trip_ids is not None and trip.trip_id not in override.trip_ids:
            continue
        reversed_ = match_override(override, stop_ids)
        if reversed_ and override.usual_source_id:
            continue  # la vía habitual vale en un solo sentido
        if reversed_ is not None:
            return MatchedRoute(override, reversed_)
    return None


def takes_parallel_track(runs: Sequence[SlowRun], trip: GtfsTrip) -> bool:
    """Si el viaje tarda entre dos paradas seguidas lo que se tarda por una vía paralela.

    Cuenta de la salida de una a la llegada a la otra, en cualquiera de los dos sentidos.
    """
    if not runs:
        return False
    limits = {frozenset(run.stop_ids): run.min_minutes * 60 for run in runs}
    for a, b in pairwise(trip.stop_times):
        limit = limits.get(frozenset((a.stop_id, b.stop_id)))
        if limit is not None and b.arrival_s - a.departure_s >= limit:
            return True
    return False


class TripsByStop:
    """Descarta viajes imposibles antes de aplicar el filtro completo de cada línea.

    El índice solo vive durante la importación de un fichero, tras resolver alias y cambios.
    Una regla de recorrido puede recoger un tren sin paradas en la propia línea.
    """

    def __init__(self, feed: GtfsFeed) -> None:
        self.feed = feed
        self.by_stop: dict[str, set[str]] = {}
        for key, trip in feed.trips.items():
            for stop in trip.stop_times:
                self.by_stop.setdefault(stop.stop_id, set()).add(key)

    def candidates(self, spec: NetworkSpec) -> GtfsFeed:
        f = spec.corridor_filter

        def fewest(stops: Sequence[str]) -> str:
            return min(stops, key=lambda s: len(self.by_stop.get(s, ())))

        if f.required_stop_ids:
            stops = {fewest(f.required_stop_ids)}
        elif f.any_of_stop_ids:
            stops = set(f.any_of_stop_ids)
        elif f.min_node_stops > 0:
            stops = set(spec.node_stop_ids)
        else:
            return self.feed  # Por ejemplo, un filtro que solo excluye paradas.

        # Cada vía de entrada adicional exige todas las paradas de su serie, en ambos
        # sentidos. Con una basta para incluir a todos sus candidatos, aunque haya bucles.
        stops.update(fewest(run) for run in f.consecutive_stop_ids)
        stops.update(fewest(run.stop_ids) for run in f.resumed_services)
        stops.update(fewest(rule.consecutive_stop_ids) for rule in spec.route_overrides)
        keys: set[str] = set()
        for stop_id in stops:
            keys.update(self.by_stop.get(stop_id, ()))
        return replace(self.feed, trips={k: self.feed.trips[k] for k in keys})


def select_trips_for_spec(
    feed: GtfsFeed, spec: NetworkSpec, *, include_unconfirmed: bool = False
) -> list[GtfsTrip]:
    """Viajes que recorren la línea: los del filtro de corredor, los que llevan seguidas las paradas
    que el filtro declara y los de las reglas de recorrido.

    Un baipás no elige viajes: los suyos salen al resolver la línea de la que es baipás
    (:func:`bypasses_of`).
    """
    if spec.line.bypass_of is not None:
        return []
    f = spec.corridor_filter
    selected = select_corridor_trips(
        feed,
        f.required_stop_ids,
        f.any_of_stop_ids,
        min_node_stops=f.min_node_stops,
        node_stop_ids=spec.node_stop_ids,
        exclude_stop_ids=f.exclude_stop_ids,
    )
    selected = [t for t in selected if not takes_parallel_track(f.slow_runs, t)]
    # Solo la edición que entra en uso tras la reapertura acredita el servicio.
    # read_feed ya ha aplicado active_from y las excepciones al calcular sus fechas.
    resumed = {
        (run.product, tuple(sequence))
        for run in f.resumed_services
        if feed.feed_start >= run.since
        for sequence in (run.stop_ids, run.stop_ids[::-1])
    }
    if spec.route_overrides or f.consecutive_stop_ids or resumed:
        chosen = {t.trip_id for t in selected}
        excluded = set(f.exclude_stop_ids)
        for trip in feed.trips.values():
            if trip.trip_id in chosen:
                continue
            stop_ids = [st.stop_id for st in trip.stop_times]
            in_a_row = (
                not excluded.intersection(stop_ids)
                and (
                    (trip.product, tuple(stop_ids)) in resumed
                    or any(match_run(run, stop_ids) is not None for run in f.consecutive_stop_ids)
                )
                and not takes_parallel_track(f.slow_runs, trip)
            )
            if in_a_row or route_for_trip(spec, trip) is not None:
                selected.append(trip)
        selected.sort(key=lambda t: (t.train_number, t.trip_id))
    if not include_unconfirmed and any(r.observations is not None for r in spec.route_overrides):
        selected = [
            t
            for t in selected
            if (r := route_for_trip(spec, t)) is None
            or r.override.observations is None
            or r.observed_sources(t, feed.service_dates.get(t.service_id, set()))
        ]
    return selected


def bypasses_of(line: LoadedLine, others: Sequence[LoadedLine]) -> list[Bypass]:
    """Los baipases de una línea entre las demás cargadas, medidos sobre el kilometraje de la línea.

    Un baipás es una línea que se declara ``bypass_of`` de esta y cuyos dos extremos son nodos de
    las dos. Si alguno no lo es, no se puede seguir y se deja fuera: `oniel-data validate` lo dice.
    """
    found = []
    for other in others:
        if other.spec.line.bypass_of != line.line_id or not other.segments:
            continue
        ends = sorted(other.nodes.values(), key=lambda n: n.km)
        first, last = ends[0], ends[-1]
        if first.id not in line.nodes or last.id not in line.nodes:
            continue
        same = line.nodes[first.id].km < line.nodes[last.id].km
        km_from, km_to = sorted((line.nodes[first.id].km, line.nodes[last.id].km))
        pieces = sorted(
            (
                BypassPiece(s.id, s.km_from - first.km, s.km_to - first.km, s.same_direction)
                if same
                else BypassPiece(s.id, last.km - s.km_to, last.km - s.km_from, not s.same_direction)
                for s in other.segments
            ),
            key=lambda p: p.km_from,
        )
        stations = [
            n.name
            for n in line.spec.nodes
            if n.kind == "estacion" and km_from < line.nodes[n.id].km < km_to
        ]
        avoided = (
            " ni en ".join(stations)
            if stations
            else f"entre {first.label} y {last.label}"
            if same
            else f"entre {last.label} y {first.label}"
        )
        note = f"No para {'en ' if stations else ''}{avoided}: por eso va por aquí."
        found.append(Bypass(km_from, km_to, tuple(pieces), note))
    return sorted(found, key=lambda b: b.km_from)


def link_far_node(line: LoadedLine, others: Sequence[LoadedLine]) -> str | None:
    """Si la línea es un enlace, el nodo por el que se une a la línea de la que no cuelga.

    Un enlace va de un nodo de la línea de la que cuelga (``link_of``) a un nodo que no es suyo.
    Si la línea no es un enlace, o no se puede saber cuál es ese nodo, ``None``.
    """
    parent_id = line.spec.line.link_of
    parent = next((o for o in others if o.line_id == parent_id), None)
    if parent is None or len(line.nodes) < 2:
        return None
    ends = sorted(line.nodes.values(), key=lambda n: n.km)
    far = [n.id for n in (ends[0], ends[-1]) if n.id not in parent.nodes]
    return far[0] if len(far) == 1 else None


# En estas parejas el segundo código identifica un registro «Turístico»
# sin movimiento de viajeros, tras la misma estación comercial de Renfe.
_REPEATED_STATIONS = {"99117": "22100", "99159": "31400", "99161": "23004", "99143": "31412"}


def calls_for_trip(
    trip: GtfsTrip,
    feed: GtfsFeed,
    spec: NetworkSpec,
    *,
    nodes: Mapping[str, LineNode] | None = None,
    others: Sequence[LoadedLine] = (),
    route: MatchedRoute | None = None,
) -> list[StopCall]:
    """Todas las paradas del viaje, con la asignación que les da esta línea.

    Si el viaje encaja con una regla de recorrido, sus asignaciones particulares mandan sobre las
    generales. Una parada que es salida hacia otra línea cargada (``via``) lleva una nota que lo
    explica y, si se conocen los nodos de las líneas del camino, la distancia por ellas.
    """
    general = spec.stop_mappings
    calls: list[StopCall] = []
    for st in trip.stop_times:
        stop = feed.stops.get(st.stop_id)
        mapping = (
            route.override.mapping_for(st.stop_id, general)
            if route is not None
            else general.get(st.stop_id)
        )
        distances: dict[str, ExitDistance] = {}
        note = None
        if mapping is not None and (mapping.via or mapping.via_by_exit):
            notes = set()
            for path in mapping.paths():
                values, info = _via_other_lines(
                    st.stop_id,
                    stop.name if stop else st.stop_id,
                    path,
                    nodes or {},
                    others,
                    (stop.lon, stop.lat)
                    if stop and stop.lon is not None and stop.lat is not None
                    else None,
                )
                distances.update(values)
                notes.add(info)
            if len(notes) == 1:
                note = notes.pop()
            elif notes:
                note = "queda fuera de esta línea"
        elif mapping is not None and mapping.track_km is not None:
            # distancia por vía que da una fuente, hasta una parada a la que no llega ninguna
            # línea cargada: vale para todas las salidas de la asignación
            name = stop.name if stop else st.stop_id
            how = f"{_km(mapping.track_km)} km de vía hasta {name}"
            distances = {e: ExitDistance(mapping.track_km, how) for e in mapping.exits}
        previous = calls[-1] if calls else None
        repeated = (
            previous is not None
            and _REPEATED_STATIONS.get(st.stop_id) == previous.stop_id
            and st.pickup_type == st.drop_off_type == 1
            and stop is not None
            and st.arrival_s == st.departure_s
            and st.arrival_s >= previous.departure_s
            and (
                (stop.lon, stop.lat) == (previous.lon, previous.lat)
                # En las seis ediciones contrastadas, el segundo código de
                # A Coruña figura con otra posición, un minuto tras la salida.
                or (
                    st.stop_id == "99143"
                    and len(calls) == 1
                    and st.arrival_s - previous.departure_s == 60
                )
            )
        )
        calls.append(
            StopCall(
                seq=st.seq,
                repeats_previous=repeated,
                stop_id=st.stop_id,
                stop_name=stop.name if stop else st.stop_id,
                arrival_s=st.arrival_s,
                departure_s=st.departure_s,
                lon=stop.lon if stop else None,
                lat=stop.lat if stop else None,
                node_id=mapping.node if mapping else None,
                exit_node_ids=tuple(mapping.exits) if mapping else (),
                aside=mapping.aside if mapping else False,
                exit_distances=distances,
                exit_note=note,
                unconfirmed_access=bool(mapping and mapping.unconfirmed_access),
            )
        )
    return calls


def _km(value: float) -> str:
    return f"{value:.0f}"


@dataclass(frozen=True)
class ViaLeg:
    """Un trecho del camino hasta una parada de otra línea: por qué línea y entre qué nodos."""

    line: LoadedLine
    #: Nodo por el que el tren entra en la línea.
    join: LineNode
    #: Nodo en el que la deja: el enlace con el trecho siguiente o, en el último, la parada.
    end: LineNode
    distance_only: bool

    @property
    def km(self) -> float:
        return abs(self.join.km - self.end.km)

    @property
    def line_with_article(self) -> str:
        """Nombre con su artículo para una explicación de paso («el enlace», «la línea»)."""
        name = self.line.spec.line.name
        article = (
            "el" if name.startswith(("Enlace", "Túnel", "Baipás", "Ramal", "Acceso")) else "la"
        )
        return f"{article} {name[0].lower()}{name[1:]}"


def via_legs(
    stop_id: str, mapping: StopMapping, others: Sequence[LoadedLine]
) -> list[ViaLeg] | str:
    """El camino ``via`` de una parada, trecho a trecho; si no se puede seguir, por qué no.

    Cada trecho entra en su línea por el nodo que declara y la deja en el nodo del trecho
    siguiente, común a las dos. El último llega a la parada o a la salida que la última
    línea declare para una parada exterior, como Perpiñán desde la frontera del Pertús.
    """
    legs: list[ViaLeg] = []
    for i, hop in enumerate(mapping.via):
        line = next((o for o in others if o.line_id == hop.line), None)
        if line is None:
            return f"la línea {hop.line} no está entre las líneas cargadas"
        join = line.nodes.get(hop.node)
        if join is None:
            return f"{hop.node} no es un nodo de la línea {hop.line}"
        if i + 1 < len(mapping.via):
            following = mapping.via[i + 1]
            next_node = following.node
            if hop.connection_after:
                # La ficha de la conexión identifica los extremos. El croquis no
                # acredita qué vía ni qué andén tomó el tren.
                other = next((o for o in others if o.line_id == following.line), None)
                if other is None:
                    return f"no se ha cargado la línea {following.line}"
                matches = [
                    c
                    for side in [line, other]
                    for c in side.spec.connections
                    if c.id == hop.connection_after
                    and c.status == "no_cargada"
                    and c.to_node_id
                    and next_node in (c.node_id, c.to_node_id)
                ]
                if len(matches) != 1:
                    return f"no se puede enlazar con {next_node} por {hop.connection_after}"
                connection = matches[0]
                exit_id = (
                    connection.to_node_id if connection.node_id == next_node else connection.node_id
                )
                if not exit_id or exit_id == hop.node:
                    return f"extremo no válido de {hop.connection_after}"
                next_node = exit_id
            end = line.nodes.get(next_node)
            if end is None:
                return f"{next_node} no es un nodo de la línea {hop.line}"
        elif hop.external_exit is not None:
            outside = line.spec.stop_mappings.get(stop_id)
            end = line.nodes.get(hop.external_exit)
            if (
                end is None
                or outside is None
                or outside.exits != [hop.external_exit]
                or outside.via
                or outside.via_by_exit
                or outside.track_km is not None
            ):
                return f"{hop.external_exit} no es la salida directa de {hop.line} hacia {stop_id}"
        else:
            end = line.node_of_stop(stop_id)
            if end is None:
                return f"la parada no es un nodo de la línea {hop.line}"
        legs.append(ViaLeg(line, join, end, hop.distance_only))
    return legs


def _via_other_lines(
    stop_id: str,
    stop_name: str,
    mapping: StopMapping,
    own: Mapping[str, LineNode],
    others: Sequence[LoadedLine],
    stop_coord: Coord | None,
) -> tuple[dict[str, ExitDistance], str | None]:
    """Nota que explica dónde está la parada y, por cada salida, la distancia hasta ella.

    La distancia suma el kilometraje de cada trecho por su línea; si la salida no es el propio
    nodo de enlace con la primera, se añade la línea recta entre los dos. Si el enlace es la
    propia parada no hay nada que medir por la otra línea y se deja la línea recta de siempre.
    """
    legs = via_legs(stop_id, mapping, others)
    if isinstance(legs, str) or not legs:
        return {}, None  # el camino no se puede seguir en esta ejecución: línea recta
    first, last = legs[0], legs[-1]
    # Una distancia de referencia permite repartir el tiempo entre paradas.
    # Por sí sola no identifica el acceso utilizado por el tren.
    note: str | None = (
        "queda fuera de esta línea" if last.distance_only else f"está en {last.line_with_article}"
    )
    # En las dos líneas se usa la misma referencia entre los extremos
    # de un enlace aún sin trazar. No se usa la longitud de su croquis.
    gaps = {
        i: haversine_km((a.end.lon, a.end.lat), (b.join.lon, b.join.lat))
        for i, (a, b) in enumerate(pairwise(legs))
        if a.end.id != b.join.id
    }
    by_lines = sum(leg.km for leg in legs) + sum(gaps.values())
    if by_lines == 0:
        return {}, note
    external = mapping.via[-1].external_exit is not None
    tail = 0.0
    if external:
        if stop_coord is None:
            return {}, None
        # La línea siguiente reparte el mismo intervalo horario con esta misma distancia exterior.
        tail = haversine_km((last.end.lon, last.end.lat), stop_coord)
        note = None
    exits = [own[e] for e in mapping.exits if e in own]
    if (
        note is not None
        and len(legs) == 1
        and not first.distance_only
        and not mapping.unconfirmed_access
        and any(e.id != first.join.id for e in exits)
    ):
        note += f", con la que este tren enlaza en {first.join.label}"
    distances = {}
    for exit_node in exits:
        parts = []
        link = 0.0
        if exit_node.id != first.join.id:
            link = haversine_km((exit_node.lon, exit_node.lat), (first.join.lon, first.join.lat))
            parts.append(f"{link:.0f} km en línea recta hasta {first.join.label}")
        if len(legs) == 1 and not external and not first.distance_only:
            parts.append(f"{first.km:.0f} km por esa línea hasta {stop_name}")
        else:
            for i, leg in enumerate(legs):
                parts.append(
                    f"{leg.km:.0f} km de referencia entre {leg.join.label} y {leg.end.label}"
                    if leg.distance_only
                    else f"{leg.km:.0f} km por {leg.line_with_article} hasta"
                    f" {stop_name if leg is last and not external else leg.end.label}"
                )
                if i in gaps:
                    parts.append(
                        f"{gaps[i]:.0f} km en línea recta hasta {legs[i + 1].join.label}"
                        " por la conexión sin trazar"
                    )
        if external:
            parts.append(f"{tail:.0f} km en línea recta hasta {stop_name}")
        how = ", ".join(parts[:-1]) + f" y {parts[-1]}" if len(parts) > 1 else parts[0]
        distances[exit_node.id] = ExitDistance(
            link + by_lines + tail, how, link + sum(gaps.values()) + tail
        )
    return distances, note


def calls_on_line(calls: Sequence[StopCall], route: MatchedRoute | None) -> list[StopCall]:
    """Las paradas con las que se resuelve esta línea: todas, o el tramo que marca la regla."""
    ordered = sorted(calls, key=lambda c: c.seq)
    if route is not None:
        ids = [c.stop_id for c in ordered]
        start = ids.index(route.first_stop_id) if route.first_stop_id is not None else 0
        end = ids.index(route.last_stop_id) if route.last_stop_id is not None else len(ids) - 1
        ordered = ordered[start : end + 1]
    # Si una regla recortó el viaje antes de la fila repetida, no perder
    # el extremo. La llamada anterior debe estar dentro del mismo intervalo.
    return [c for i, c in enumerate(ordered) if not i or not c.repeats_previous]
