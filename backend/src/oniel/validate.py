"""Validaciones sin base de datos: red construida, PK de referencia, horarios y anotaciones."""

from __future__ import annotations

import datetime as dt
import re
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from functools import cached_property
from pathlib import Path
from typing import Any

from oniel.domain.availability import Period, calendar_limits, reference_period
from oniel.geo import haversine_km
from oniel.gtfs.reader import GtfsFeed, read_feed
from oniel.gtfs.regional import RegionalFiles
from oniel.gtfs.trips import (
    LoadedLine,
    TripsByStop,
    bypasses_of,
    calls_for_trip,
    calls_on_line,
    link_far_node,
    route_for_trip,
    select_trips_for_spec,
    via_legs,
)
from oniel.network.annotations import check_annotations
from oniel.network.build import BuiltNetwork, build_network
from oniel.network.spec import (
    ConnectionSpec,
    FeedSpec,
    NetworkSpec,
    OperatorSpec,
    TripChange,
    load_annotations,
    load_feeds,
    load_network_spec,
    load_sources,
)
from oniel.sim.passes import LineNode, LineSegment, resolve_passes

LENGTH_TOLERANCE_KM = 3.0


def loaded_line(net: BuiltNetwork) -> LoadedLine:
    nodes = {n.spec.id: LineNode(n.spec.id, n.km, n.lon, n.lat, n.spec.name) for n in net.nodes}
    segments = [
        LineSegment(s.id, s.km_from, s.km_to, not s.to_node.spec.segment_reversed)
        for s in net.segments
    ]
    return LoadedLine(net.spec, nodes, segments)


@dataclass(frozen=True)
class ValidationLine:
    """Una línea de esta validación; cada etapa prepara solo los datos que necesita."""

    path: Path
    data_dir: Path

    @cached_property
    def spec(self) -> NetworkSpec:
        return load_network_spec(self.path)

    @cached_property
    def network(self) -> BuiltNetwork:
        return build_network(self.spec, self.data_dir)

    @cached_property
    def loaded(self) -> LoadedLine:
        return loaded_line(self.network)


@dataclass(frozen=True)
class FeedSummary:
    """Lo que necesitan los informes globales después de liberar los viajes de un horario."""

    start: dt.date
    end: dt.date
    products: frozenset[str]
    daily: dict[dt.date, int] = field(default_factory=dict)

    @classmethod
    def from_feed(cls, feed: GtfsFeed) -> FeedSummary:
        return cls(feed.feed_start, feed.feed_end, feed.route_products, feed.daily_numbers())


def _lines(paths: Sequence[Path | ValidationLine], data_dir: Path) -> list[ValidationLine]:
    return [p if isinstance(p, ValidationLine) else ValidationLine(p, data_dir) for p in paths]


def expected_pk_km(net: BuiltNetwork, km: float) -> float:
    """PK que corresponde a un kilómetro medido de la línea, según su numeración.

    Lo normal es el kilómetro más el PK del origen. Si la línea declara nodos en los que la
    numeración vuelve a empezar (``pk_restarts``), pasado el último de ellos se cuenta desde ahí.
    """
    line = net.spec.line
    expected = line.pk_origin_km + (-km if line.pk_decreasing else km)
    restart_km = None
    for restart in line.pk_restarts:
        at = net.node(restart.node).km
        if at < km and (restart_km is None or at > restart_km):
            restart_km = at
            offset = km - at
            expected = restart.pk_km + (-offset if restart.pk_decreasing else offset)
    return expected


def validate_annotations(
    path: Path, sources_path: Path, spec_paths: Sequence[Path | ValidationLine], data_dir: Path
) -> dict[str, Any]:
    """Comprueba el fichero de anotaciones contra las líneas cargadas y el registro de fuentes.

    Un fichero que no cumple el esquema (tipo, estado, alcance, campos, orden de las fechas, ids
    repetidos) no llega a contrastarse con la red: el error del modelo es el único problema que se
    devuelve.
    """
    try:
        annotations = load_annotations(path)
    except (ValueError, OSError) as error:
        return {"annotations": path.name, "entries": [], "problems": [str(error)]}
    line_nodes: dict[str, list[str]] = {}
    for line in _lines(spec_paths, data_dir):
        net = line.network
        line_nodes[net.spec.line.id] = [n.spec.id for n in sorted(net.nodes, key=lambda n: n.km)]
    sources = {s.id: s.url for s in load_sources(sources_path)}
    return {
        "annotations": path.name,
        "entries": [
            {
                "id": a.id,
                "kind": a.kind,
                "status": a.status,
                "scope": a.scope,
                "line": a.line_id,
                "from": a.from_node,
                "to": a.to_node,
                "node": a.node_id,
                "start_date": a.start_date.isoformat() if a.start_date else None,
                "ended_on": a.ended_on.isoformat() if a.ended_on else None,
                "checked_on": a.checked_on.isoformat(),
                "sources": a.source_ids,
            }
            for a in annotations
        ],
        "problems": check_annotations(annotations, line_nodes, sources),
    }


def validate_zones(spec_paths: Sequence[Path | ValidationLine], data_dir: Path) -> dict[str, Any]:
    """Comprueba que cada línea declara una zona del registro (data/curated/zonas.json)."""
    from oniel.network.importer import ZONES_FILE
    from oniel.network.spec import load_zones

    zones = {z.id: z.name for z in load_zones(data_dir / ZONES_FILE)}
    lines = {line.spec.line.id: line.spec.line.zone for line in _lines(spec_paths, data_dir)}
    return {
        "zones": {line_id: zones.get(zone, zone) for line_id, zone in lines.items()},
        "problems": [
            f"{line_id} declara la zona {zone}, que no está en zonas.json"
            for line_id, zone in lines.items()
            if zone not in zones
        ],
    }


def cited_products(text: str, known: Sequence[str]) -> list[str]:
    """Los tipos de tren que nombra un texto, de entre los conocidos.

    Se busca primero el más largo, para que «Regional Exprés» no cuente además como «Regional», y
    con la mayúscula del rótulo: «trenes de media distancia» o «los regionales» son palabras
    corrientes, no el tipo de tren.
    """
    found: list[str] = []
    for label in sorted(known, key=len, reverse=True):
        pattern = re.compile(rf"(?<!\w){re.escape(label)}(?!\w)")
        if pattern.search(text):
            found.append(label)
            text = pattern.sub(" ", text)
    return sorted(found)


def validate_products(
    spec_paths: Sequence[Path | ValidationLine],
    feeds: Sequence[FeedSpec],
    data_dir: Path,
    *,
    summaries: Mapping[Path, FeedSummary] | None = None,
) -> dict[str, Any]:
    """Comprueba que las descripciones nombran los trenes como el fichero de horarios vigente.

    Renfe cambia los rótulos de un fichero a otro (el del 17 de noviembre de 2026 dejó de traer
    «Alvia» y «Media Distancia»). La descripción de una línea o de una estación, que es lo que lee
    el visitante junto a las listas de trenes, no puede nombrar un tipo que ya no rotula el fichero
    vigente de ningún operador. Vale citar la última palabra de un rótulo vigente («Euromed» por
    «AVE Euromed»).
    """
    from oniel.gtfs.reader import PRODUCT_NAMES, feed_products

    latest: dict[str, FeedSpec] = {}
    for feed in feeds:  # vienen del más antiguo al más reciente
        latest[feed.source_id] = feed
    current: set[str] = set()
    known: set[str] = set(PRODUCT_NAMES.values())
    for feed in feeds:
        path = (data_dir / feed.file).resolve()
        if feed.product:
            labels = {feed.product}
        elif summaries is not None and path in summaries:
            labels = set(summaries[path].products)
        else:
            labels = feed_products(path)
        known |= labels
        if latest[feed.source_id] is feed:
            current |= labels
    allowed = current | {label.split()[-1] for label in current}
    problems: list[str] = []
    for line in _lines(spec_paths, data_dir):
        spec = line.spec
        texts = [("la línea", spec.line.description)] + [
            (f"el nodo {n.id}", n.description) for n in spec.nodes
        ]
        for where, text in texts:
            stale = [c for c in cited_products(text or "", sorted(known)) if c not in allowed]
            if stale:
                problems.append(
                    f"{spec.line.id}: la descripción de {where} nombra {', '.join(stale)},"
                    " que no rotula ningún fichero de horarios vigente"
                )
    return {"products": sorted(current), "problems": problems}


def validate_operators(
    spec_paths: Sequence[Path | ValidationLine],
    sources_path: Path,
    data_dir: Path,
    *,
    summaries: Mapping[Path, FeedSummary] | None = None,
) -> dict[str, Any]:
    """Comprueba los operadores de trenes de las líneas contra los ficheros de horarios declarados.

    Cada operador con horarios cargados tiene al menos un fichero y cada fichero es de un operador
    declarado en alguna línea; un operador que no publica sus horarios no tiene ninguno. Los
    ficheros de cada fuente han de coincidir, salvo caducidades expresamente registradas
    que se comprueban contra el calendario y la fecha de descarga más reciente.
    """
    problems: list[str] = []
    operators: dict[str, OperatorSpec] = {}
    for line in _lines(spec_paths, data_dir):
        for op in line.spec.operators:
            if op.role != "operador":
                continue
            known = operators.setdefault(op.id, op)
            if known != op:
                problems.append(f"el operador {op.id} no se declara igual en todas las líneas")
    sources = {s.id: s.file for s in load_sources(sources_path)}
    for op in operators.values():
        if op.source_id not in sources:
            problems.append(f"el operador {op.id} no cita una fuente registrada")
    feeds = load_feeds(sources_path)
    for feed in feeds:
        for leg in feed.trip_changes:
            if leg.source_id not in sources:
                problems.append(
                    f"{feed.file}: fuente del cambio de servicio desconocida {leg.source_id}"
                )
            elif regional := leg.regional_offer or leg.regional_revision:
                if leg.regional_revision and leg.regional_revision.notice not in sources:
                    problems.append(
                        f"{feed.file}: aviso regional desconocido {leg.regional_revision.notice}"
                    )
                sibling = Path(feed.file).with_name(regional.file)
                if sources[leg.source_id] != sibling.as_posix():
                    problems.append(
                        f"{feed.file}: el fichero regional no coincide con {leg.source_id}"
                    )
        declared = operators.get(feed.operator_id)
        if declared is None:
            problems.append(
                f"{feed.file} es del operador {feed.operator_id}, que no está en ninguna línea"
            )
        elif not declared.has_timetable:
            problems.append(
                f"{feed.file} es de {feed.operator_id}, declarado sin horarios publicados"
            )
    with_feed = {f.operator_id for f in feeds}
    for op in operators.values():
        if op.has_timetable and op.id not in with_feed:
            problems.append(f"el operador {op.id} no tiene ningún fichero de horarios declarado")
    # el vigente de cada fuente es el último de la lista, que va del más antiguo al más reciente
    current = {f.source_id: f for f in feeds}
    windows = []
    for feed in current.values():
        path = (data_dir / feed.file).resolve()
        if summaries is not None and path in summaries:
            summary = summaries[path]
        else:
            read = read_feed(
                path,
                stop_id_prefix=feed.stop_id_prefix,
                stop_id_aliases=feed.stop_id_aliases,
                train_number_field=feed.train_number_field,
                trip_changes=feed.trip_changes,
                active_from=feed.active_from,
            )
            summary = FeedSummary.from_feed(read)
        limits = calendar_limits(feed.source_id, summary.start, summary.end, summary.daily)
        windows.append((feed, Period(summary.start, summary.end, feed.retrieved_on, limits)))
    period = reference_period([p for _, p in windows])
    cutoff = max((f.retrieved_on for f in current.values()), default=dt.date.min)
    expired = []
    for feed, p in windows:
        end = p.end
        if end < cutoff:
            expired.append(feed.source_id)
            if feed.confirmed_expiry != end:
                problems.append(
                    f"{feed.source_id} caducó el {end} sin relevo ni confirmación de esa fecha"
                )
        elif feed.confirmed_expiry is not None:
            problems.append(
                f"{feed.source_id} figura como caducada y cubre la última descarga o días posteriores"
            )
    if windows and not period:
        problems.append(
            "los ficheros de horarios vigentes no coinciden en ningún día de referencia"
        )
    reference = [period.start.isoformat(), period.end.isoformat()] if period else None
    return {
        "operators": [
            {"id": op.id, "timetable": op.timetable, "source_id": op.source_id}
            for op in operators.values()
        ],
        "feeds": [
            {
                "file": feed.file,
                "operator_id": feed.operator_id,
                "valid": [p.start.isoformat(), p.end.isoformat()],
                "calendar_limits": [limit.model_dump(mode="json") for limit in p.limits],
            }
            for feed, p in windows
        ],
        "common_validity": None if expired else reference,
        "reference_validity": reference,
        "expired_sources": sorted(expired),
        "problems": problems,
    }


def validate_attributes(
    spec_paths: Sequence[Path | ValidationLine], sources_path: Path, data_dir: Path
) -> dict[str, Any]:
    """Comprueba los atributos de tramo de las líneas: reparto, cobertura y fuentes.

    Construir la línea ya falla si dos secciones del mismo atributo se pisan o si uno obligatorio
    no cubre todos los tramos; aquí ese fallo se recoge como problema, y se comprueba además que
    cada sección cita una fuente registrada. El informe dice, por línea y atributo, cuántos
    tramos tienen valor.
    """
    problems: list[str] = []
    sources = {s.id for s in load_sources(sources_path)}
    lines: list[dict[str, Any]] = []
    for line in _lines(spec_paths, data_dir):
        try:
            spec = line.spec
        except (ValueError, OSError) as error:
            problems.append(f"{line.path.name}: {error}")
            continue
        for rule in spec.route_overrides:
            if rule.usual_source_id and rule.usual_source_id not in sources:
                problems.append(
                    f"{rule.id}: fuente de la vía habitual desconocida ({rule.usual_source_id})"
                )
            for observation in rule.observations or ():
                if observation.source_id not in sources:
                    problems.append(
                        f"{rule.id}: fuente de itinerario desconocida ({observation.source_id})"
                    )
        for node in spec.nodes:
            if node.source_id is not None and node.source_id not in sources:
                problems.append(
                    f"{spec.line.id}: {node.id} cita una fuente no registrada ({node.source_id})"
                )
        for section in spec.attribute_sections:
            if section.source_id is not None and section.source_id not in sources:
                problems.append(
                    f"{spec.line.id}: la sección de «{section.attribute}»"
                    f" {section.from_node}–{section.to_node} cita una fuente no registrada"
                    f" ({section.source_id})"
                )
        try:
            net = line.network
        except ValueError as error:
            problems.append(str(error))
            continue
        speeds = [s.max_speed_kmh for s in net.segments if s.max_speed_kmh is not None]
        maximum = max(speeds) if speeds else None
        if spec.line.max_speed_kmh != maximum:
            problems.append(
                f"{spec.line.id}: velocidad máxima de línea {spec.line.max_speed_kmh!r};"
                f" la máxima documentada de sus tramos es {maximum!r}"
            )
        for segment in net.segments:
            tracks = segment.attributes["tracks"]
            if tracks.source_id not in sources or tracks.checked_on is None:
                problems.append(f"{segment.id}: número de vías sin fuente registrada y fecha")
        covered: Counter[str] = Counter(k for s in net.segments for k in s.attributes)
        lines.append(
            {
                "line": spec.line.id,
                "segments": len(net.segments),
                "sections": len(spec.attribute_sections),
                "covered_segments": dict(sorted(covered.items())),
            }
        )
    return {"attributes": lines, "problems": problems}


def validate_turns(spec_paths: Sequence[Path | ValidationLine], data_dir: Path) -> dict[str, Any]:
    """Comprueba que en cada nodo que no es estación se sabe de qué lado sale cada tramo.

    De ahí sale la regla de giro del comparador y de los tramos sin otro camino
    (``oniel.routing.turns``). Un nodo de tres tramos o más en el que dos de ellos no salen ni
    juntos ni enfrentados no se puede clasificar: es un problema, porque allí los recorridos
    girarían sin regla. Las líneas que no se pueden construir ya las señala ``validate_attributes``.
    """
    from oniel.routing.turns import turn_sides

    @dataclass(frozen=True)
    class Leaving:
        id: str
        from_node_id: str
        to_node_id: str
        status: str

    segments: list[tuple[Leaving, dict[str, Any]]] = []
    stations: set[str] = set()
    reach: dict[str, float] = {}
    groups: dict[str, dict[str, str]] = {}
    reversals: dict[str, list[list[str]]] = {}
    serving: dict[str, set[str]] = {}
    group_errors: list[str] = []
    owners: dict[str, str] = {}
    for line in _lines(spec_paths, data_dir):
        spec = line.spec
        try:
            net = line.network
        except ValueError:
            continue
        for n in spec.nodes:
            serving.setdefault(n.id, set()).add(spec.line.id)
            if not n.shared:
                owner = owners.setdefault(n.id, spec.line.id)
                if owner != spec.line.id:
                    group_errors.append(
                        f"{n.id}: lo definen {owner} y {spec.line.id}. Separar sus identificadores o declarar un único propietario si es un nodo común."
                    )
            if "reversal_pairs" in n.details:
                pairs = n.details["reversal_pairs"]
                try:
                    dt.date.fromisoformat(str(n.details.get("reversal_pairs_checked_on")))
                except ValueError:
                    group_errors.append(f"{n.id}: fecha de la inversión de marcha inválida")
                if (
                    n.shared
                    or n.kind not in ("estacion", "bifurcacion")
                    or not isinstance(pairs, list)
                    or not pairs
                    or any(
                        not isinstance(pair, list)
                        or len(pair) != 2
                        or not all(isinstance(s, str) for s in pair)
                        or pair[0] == pair[1]
                        for pair in pairs
                    )
                    or len({frozenset(pair) for pair in pairs}) != len(pairs)
                    or n.details.get("reversal_pairs_source_id")
                    not in [source.id for source in load_sources(data_dir / "curated/sources.json")]
                ):
                    group_errors.append(f"{n.id}: revisar las inversiones de marcha y su fuente")
                else:
                    reversals[n.id] = pairs
            if "track_groups" not in n.details:
                continue
            declared = n.details["track_groups"]
            if (
                n.shared
                or n.kind not in ("estacion", "bifurcacion")
                or not isinstance(declared, dict)
                or any(
                    not isinstance(g, str)
                    or not g.strip()
                    or g != " ".join(dict.fromkeys(g.split()))
                    for g in declared.values()
                )
                or len(set(declared.values())) < 2
                or not n.details.get("track_groups_source_id")
                or not n.details.get("track_groups_checked_on")
            ):
                group_errors.append(f"{n.id}: revisar los grupos de vías y su fuente")
            else:
                groups[n.id] = declared
        reach.update(
            {n.id: n.details["turn_reach_m"] for n in spec.nodes if "turn_reach_m" in n.details}
        )
        stations.update(n.spec.id for n in net.nodes if n.spec.kind == "estacion")
        segments.extend(
            (
                Leaving(s.id, s.from_node.spec.id, s.to_node.spec.id, spec.line.status),
                {"type": "LineString", "coordinates": [list(c) for c in s.coords]},
            )
            for s in net.segments
            if not s.to_node.spec.segment_owner
        )
    for node_id, pairs in reversals.items():
        incident = {
            edge.id for edge, _ in segments if node_id in (edge.from_node_id, edge.to_node_id)
        }
        if any(s not in incident for pair in pairs for s in pair):
            group_errors.append(f"{node_id}: un tramo de la inversión no llega a la estación")
    for node_id, assignment in groups.items():
        # La excepción por tramo solo es válida si ese tramo llega al nodo.
        # Sigue haciendo falta la asignación general de cada una de las líneas.
        incident = {
            edge.id for edge, _ in segments if node_id in (edge.from_node_id, edge.to_node_id)
        }
        if set(assignment) - incident != serving[node_id]:
            group_errors.append(
                f"{node_id}: los grupos de vías no coinciden con las líneas del nodo"
            )
    turns, problems = turn_sides(segments, stations, reach)
    for node_id in reversals.keys() - stations:
        sides = turns.get(node_id, {})
        for left, right in reversals[node_id]:
            if left not in sides or sides[left] != sides.get(right) or len(set(sides.values())) < 2:
                group_errors.append(
                    f"{node_id}: la inversión requiere dos brazos del mismo lado y una salida de frente"
                )
    return {
        "turns": {
            "nodes": len(turns),
            "junctions": sum(1 for sides in turns.values() if len(sides) > 2),
        },
        "problems": group_errors
        + [f"{p.node_id}: no se sabe qué giros permite ({p.detail})" for p in problems],
    }


#: Distancia a la que el final del croquis de una conexión se da por llegado a un nodo cargado.
CONNECTION_END_M = 300.0

#: Con qué puede seguir «Línea» en el nombre de una conexión.
_LINE_KINDS = ("convencional ", "antigua ", "de alta velocidad ")

#: Lo que el texto de un nodo de varias líneas no puede decir: se lee igual desde todas.
_ONE_LINE_PHRASES = ("esta línea", "final de la línea", "cabecera de la línea")


def connection_name_problem(name: str) -> str | None:
    """Qué incumple el nombre de una conexión del criterio de «Añadir otra línea», si algo."""
    if re.search(r"\S–|–\S", name):
        return "lleva una raya sin espacios («A – B», no «A–B»)"
    if name.startswith("Línea ") and not name.removeprefix("Línea ").startswith(_LINE_KINDS):
        return "empieza por «Línea» sin decir si es convencional, antigua o de alta velocidad"
    return None


def validate_connections(
    spec_paths: Sequence[Path | ValidationLine], data_dir: Path
) -> dict[str, Any]:
    """Comprueba las costuras entre líneas: las conexiones a trazos y los nodos compartidos.

    Una conexión cuyo croquis acaba en un nodo cargado tiene que declararlo (``to_node_id``):
    si no, en ese nodo los trenes aparecen o desaparecen sin trazo que lo explique. La que lo
    declara tiene que acabar en él. Los nombres siguen un solo criterio, y la descripción de un
    nodo de varias líneas no habla de «esta línea». Las líneas que no se pueden construir ya las
    señala ``validate_attributes``.
    """
    nodes: dict[str, tuple[float, float]] = {}
    lines_of: dict[str, set[str]] = {}
    descriptions: dict[str, list[str]] = {}
    connections: list[tuple[str, ConnectionSpec]] = []
    for line in _lines(spec_paths, data_dir):
        spec = line.spec
        try:
            net = line.network
        except ValueError:
            continue
        for n in net.nodes:
            nodes.setdefault(n.spec.id, (n.lon, n.lat))
            lines_of.setdefault(n.spec.id, set()).add(spec.line.id)
            if n.spec.description:
                descriptions.setdefault(n.spec.id, []).append(n.spec.description)
        connections.extend((spec.line.id, c) for c in spec.connections)

    problems: list[str] = []
    both_ends = 0
    for line_id, c in connections:
        label = f"la conexión {c.id} de {line_id}"
        if problem := connection_name_problem(c.name):
            problems.append(f"{label}: el nombre «{c.name}» {problem}")
        if c.to_node_id is not None and c.to_node_id not in nodes:
            problems.append(f"{label} llega a un nodo que no está cargado, {c.to_node_id}")
            continue
        if not c.sketch:
            if c.to_node_id is not None:
                problems.append(f"{label} declara que llega a {c.to_node_id} y no lleva croquis")
            continue
        end = c.sketch[-1]
        if c.to_node_id is not None:
            both_ends += 1
            off_m = haversine_km(end, nodes[c.to_node_id]) * 1000
            if off_m > CONNECTION_END_M:
                problems.append(
                    f"{label}: el croquis acaba a {off_m:.0f} m de {c.to_node_id}, el nodo al que"
                    " dice llegar"
                )
            continue
        near = sorted(
            (haversine_km(end, at) * 1000, node_id)
            for node_id, at in nodes.items()
            if node_id != c.node_id
        )
        if near and near[0][0] <= CONNECTION_END_M:
            problems.append(
                f"{label} acaba en {near[0][1]}, que está cargado, y solo se declara en"
                f" {c.node_id}: falta to_node_id y towards_back"
            )
    for node_id, texts in sorted(descriptions.items()):
        if len(lines_of[node_id]) < 2:
            continue
        for text in texts:
            for phrase in _ONE_LINE_PHRASES:
                if phrase in text.lower():
                    problems.append(
                        f"el nodo {node_id} es de {len(lines_of[node_id])} líneas y su descripción"
                        f" dice «{phrase}»: se lee igual desde todas"
                    )
    return {
        "connections": {"total": len(connections), "both_ends": both_ends},
        "problems": problems,
    }


def unused_route_overrides(reports: Sequence[dict[str, Any]]) -> list[str]:
    """Reglas de recorrido que no encajan con ningún viaje de ninguno de los ficheros validados."""
    used: Counter[tuple[str, str]] = Counter()
    for report in reports:
        for rule_id, count in report.get("gtfs", {}).get("route_overrides", {}).items():
            used[(report["line"], rule_id)] += count
    return [
        f"la regla de recorrido {rule_id} de {line} no encaja con ningún viaje de ningún GTFS"
        for (line, rule_id), count in used.items()
        if count == 0
    ]


def validate_all(
    spec_path: Path,
    feed_path: Path,
    data_dir: Path,
    other_spec_paths: Sequence[Path] = (),
    *,
    stop_id_prefix: str | None = None,
    stop_id_aliases: Mapping[str, str] | None = None,
    train_number_field: str = "trip_short_name",
    trip_changes: Sequence[TripChange] = (),
    active_from: dt.date | None = None,
    require_rules: bool = True,
) -> dict[str, Any]:
    """Comprueba una línea; las demás (``other_spec_paths``) solo se usan para medir por ellas.

    Con ``require_rules`` cada regla de recorrido tiene que encajar con algún viaje del fichero.
    Cuando se validan varios ficheros se desactiva y se comprueba después, con todos a la vez
    (:func:`unused_route_overrides`): una regla escrita para los trenes de un operador no encaja
    con el fichero de otro.
    """
    reports, _ = validate_feed(
        [ValidationLine(spec_path, data_dir)],
        _lines(other_spec_paths, data_dir),
        feed_path,
        stop_id_prefix=stop_id_prefix,
        stop_id_aliases=stop_id_aliases,
        train_number_field=train_number_field,
        trip_changes=trip_changes,
        active_from=active_from,
        require_rules=require_rules,
    )
    return reports[0]


def validate_feed(
    selected: Sequence[ValidationLine],
    context: Sequence[ValidationLine],
    feed_path: Path,
    *,
    stop_id_prefix: str | None = None,
    stop_id_aliases: Mapping[str, str] | None = None,
    train_number_field: str = "trip_short_name",
    trip_changes: Sequence[TripChange] = (),
    active_from: dt.date | None = None,
    require_rules: bool = True,
    regional_files: RegionalFiles | None = None,
) -> tuple[list[dict[str, Any]], FeedSummary]:
    """Devuelve los informes y el resumen del horario sin retener sus viajes para el siguiente."""
    feed = read_feed(
        feed_path,
        stop_id_prefix=stop_id_prefix,
        stop_id_aliases=stop_id_aliases,
        train_number_field=train_number_field,
        trip_changes=trip_changes,
        regional_files=regional_files,
        active_from=active_from,
    )
    # El índice pertenece a esta edición. Para una sola línea basta un barrido.
    index = TripsByStop(feed) if len(selected) > 1 else None
    reports = [
        _validate_line(
            line,
            [other.loaded for other in context if other.path != line.path],
            feed_path,
            feed,
            index=index,
            require_rules=require_rules,
        )
        for line in selected
    ]
    return reports, FeedSummary.from_feed(feed)


def _validate_line(
    line: ValidationLine,
    others: Sequence[LoadedLine],
    feed_path: Path,
    feed: GtfsFeed,
    *,
    index: TripsByStop | None,
    require_rules: bool,
) -> dict[str, Any]:
    spec = line.spec
    net = line.network
    problems: list[str] = []
    length = net.line.polyline.length_km
    if (
        spec.line.reference_length_km
        and abs(length - spec.line.reference_length_km) > LENGTH_TOLERANCE_KM
    ):
        problems.append(
            f"longitud {length:.1f} km frente a {spec.line.reference_length_km} km de referencia"
        )
    if net.line.gaps_km:
        problems.append(f"{len(net.line.gaps_km)} huecos en la geometría")
    pk_checks = []
    for n in net.nodes:
        ref = n.spec.reference_pk_km
        # el PK de referencia se compara con el kilómetro medido más el PK del origen de la línea
        # o, pasado un nodo en el que la numeración vuelve a empezar, contado desde ese nodo
        expected_pk = expected_pk_km(net, n.km)
        delta = None if ref is None else round(expected_pk - ref, 2)
        pk_checks.append(
            {
                "node": n.spec.id,
                "km": round(n.km, 2),
                "reference_pk_km": ref,
                "delta_km": delta,
                "offset_m": round(n.offset_m),
            }
        )
        if (
            delta is not None
            and abs(delta) > spec.line.pk_tolerance_km
            and n.spec.position.km is None
        ):
            problems.append(
                f"el nodo {n.spec.id} queda en el km {expected_pk:.1f} y la referencia es {ref}"
            )

    own = line.loaded
    # Los trenes de un baipás salen al resolver la línea de la que es baipás: se resuelve aquella
    # y se cuentan los viajes que pasan por los tramos de esta.
    resolved = own
    if spec.line.bypass_of is not None:
        parent = next((o for o in others if o.line_id == spec.line.bypass_of), None)
        ends = [net.nodes[0].spec.id, net.nodes[-1].spec.id]
        if parent is None:
            problems.append(
                f"es un baipás de {spec.line.bypass_of}, que no está entre las líneas cargadas"
            )
        elif missing := [e for e in ends if e not in parent.nodes]:
            are_not = "no es un nodo suyo" if len(missing) == 1 else "no son nodos suyos"
            problems.append(
                f"es un baipás de {parent.line_id}, pero {' y '.join(missing)} {are_not}"
            )
        else:
            resolved = parent
    far_node = None
    if spec.line.link_of is not None:
        parent = next((o for o in others if o.line_id == spec.line.link_of), None)
        ends = [net.nodes[0].spec.id, net.nodes[-1].spec.id]
        if parent is None:
            problems.append(
                f"es un enlace de {spec.line.link_of}, que no está entre las líneas cargadas"
            )
        elif len([e for e in ends if e in parent.nodes]) != 1:
            problems.append(
                f"es un enlace de {parent.line_id}: uno de sus dos extremos, y solo uno, tiene que"
                f" ser un nodo suyo ({' y '.join(ends)})"
            )
        else:
            far_node = link_far_node(own, others)
            if station := spec.line.link_reversal_at:
                arms = [
                    o
                    for o in others
                    if o is not parent
                    and far_node in o.nodes
                    and not o.spec.line.link_of
                    and not o.spec.line.bypass_of
                ]
                common = [(o, n) for o in arms for n in o.spec.nodes if n.id in parent.nodes]
                if not arms:
                    # El de San Jerónimo sale de otro enlace. Su segundo brazo sigue por ese
                    # enlace y por la línea a la que lleva.
                    ends_beyond = {
                        n.id
                        for o in others
                        if o.spec.line.link_of and o is not parent and far_node in o.nodes
                        for n in (o.spec.nodes[0], o.spec.nodes[-1])
                    }
                    common = [
                        (o, n)
                        for o in others
                        if o is not parent
                        and not o.spec.line.link_of
                        and ends_beyond & set(o.nodes)
                        for n in o.spec.nodes
                        if n.id == station and n.id in parent.nodes
                    ][:1]
                if (
                    len(common) != 1
                    or common[0][1].id != station
                    or common[0][1].kind != "estacion"
                ):
                    problems.append(
                        f"{station} debe ser la estación común de los dos brazos del enlace"
                    )
            if towards := spec.line.link_towards:
                join = next(e for e in ends if e in parent.nodes)
                parent_order = [n.id for n in parent.spec.nodes]
                if (
                    towards not in parent_order
                    or abs(parent_order.index(join) - parent_order.index(towards)) != 1
                ):
                    problems.append(
                        f"{towards} no es un nodo contiguo a {join} en {parent.line_id}"
                    )
            # Príncipe Pío acaba en una estación propia. Un enlace dirigido como la 534
            # también puede tener su otro extremo en una segunda línea cargada.
            terminal = towards and any(
                n.id == far_node and n.kind == "estacion" and not n.shared for n in spec.nodes
            )
            if not terminal and not any(far_node in o.nodes for o in others if o is not parent):
                problems.append(
                    f"es un enlace de {parent.line_id}, pero {far_node} no es un nodo de ninguna"
                    " otra línea cargada"
                )
    beside = [o for o in (own, *others) if o is not resolved]
    bypasses = bypasses_of(resolved, beside)
    own_ids = {s.id for s in net.segments}
    trips = []
    kinds: Counter[str] = Counter()
    resolutions: Counter[str] = Counter()
    unmapped: Counter[str] = Counter()
    products: Counter[str] = Counter()
    rules: Counter[str] = Counter({r.id: 0 for r in spec.route_overrides})
    # El baipás se resuelve con los candidatos y las reglas de su línea principal.
    candidates = index.candidates(resolved.spec) if index is not None else feed
    for trip in select_trips_for_spec(candidates, resolved.spec):
        route = route_for_trip(resolved.spec, trip)
        calls = calls_for_trip(
            trip, feed, resolved.spec, nodes=resolved.nodes, others=beside, route=route
        )
        line_calls = calls_on_line(calls, route)
        passes, resolution = resolve_passes(
            line_calls,
            resolved.nodes,
            resolved.segments,
            bypasses,
            far_node,
            unresolved_between_nodes=route.override.unresolved_between_nodes if route else None,
        )
        passes = [p for p in passes if p.segment_id in own_ids]
        if resolved is not own and not passes:
            continue
        trips.append(trip)
        products[trip.product or "tren"] += 1
        if route is not None and resolved is own:
            rules[route.override.id] += 1
        for c in line_calls if resolved is own else ():
            if c.node_id is None and not c.exit_node_ids:
                unmapped[f"{c.stop_id} {c.stop_name}"] += 1
        resolutions[resolution] += 1
        kinds.update(p.kind for p in passes)
    if unmapped:
        problems.append(f"paradas sin asignar: {sorted(unmapped)}")
    for rule_id, count in rules.items():
        if count == 0 and require_rules:
            problems.append(f"la regla de recorrido {rule_id} no encaja con ningún viaje del GTFS")
    # Una parada que sale hacia otra línea cargada tiene que poder seguirse hasta ella; si no,
    # el reparto volvería a la línea recta sin avisar.
    for where, mappings in [
        ("stop_mappings", spec.stop_mappings),
        *[(f"la regla {r.id}", r.stop_mappings) for r in spec.route_overrides],
    ]:
        for stop_id, m in mappings.items():
            for path in m.paths():
                legs = via_legs(stop_id, path, others)
                if isinstance(legs, str):
                    problems.append(
                        f"{where}: el «via» de la parada {stop_id} no se sostiene: {legs}"
                    )
    return {
        "line": spec.line.id,
        "length_km": round(length, 3),
        "reference_length_km": spec.line.reference_length_km,
        "parts": [
            {"source_id": p.source_id, "km_from": round(p.km_from, 2), "km_to": round(p.km_to, 2)}
            for p in net.line.part_spans
        ],
        "joins_m": [round(j * 1000) for j in net.line.joins_km],
        "nodes": pk_checks,
        "segments": [
            {
                "id": s.id,
                "length_km": round(s.length_km, 2),
                "max_speed_kmh": s.max_speed_kmh,
                "typical_speed_kmh": s.typical_speed_kmh,
                "tracks": s.tracks,
                "source_id": s.source_id,
            }
            for s in net.segments
        ],
        "gtfs": {
            "trips": len(trips),
            "train_numbers": len({t.train_number for t in trips}),
            "products": dict(products),
            "passes": dict(kinds),
            "resolution": dict(resolutions),
            "route_overrides": dict(rules),
            "file": feed_path.name,
            "feed": [feed.feed_start.isoformat(), feed.feed_end.isoformat()],
        },
        "problems": problems,
    }
