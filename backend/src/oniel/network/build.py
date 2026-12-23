"""Construye el modelo lineal de una línea a partir de la geometría cruda y la especificación curada.

Pasos: obtener una sola polilínea de OSM, los tramos de Adif o un eje GeoJSON,
situar cada nodo sobre ella (por proyección o por kilómetro),
cortar la línea en tramos entre nodos consecutivos, resumir la velocidad máxima de cada tramo y
repartirle los atributos declarados por secciones (el número de vías entre ellos).
"""

from __future__ import annotations

import heapq
import json
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from oniel.domain.attributes import ATTRIBUTE_RULES, MAX_SPEED, TRACKS, AttributeValue
from oniel.geo import Coord, Polyline, haversine_km
from oniel.network.adif import trace_sections
from oniel.network.geojson import read_axis
from oniel.network.spec import NetworkSpec, NodeSpec

MAX_SNAP_OFFSET_M = 400.0
#: Hueco máximo admitido al empalmar dos partes de la geometría (las vías de dos relaciones
#: distintas no comparten nodo exactamente en la estación de empalme).
MAX_JOIN_M = 500.0
#: Cuántos nodos cercanos se prueban como arranque y final del trazado.
TRACE_CANDIDATES = 8
#: Al sumar kilómetros por partes y por vértices, un mismo límite puede diferir
#: unas milmillonésimas de km. El contacto en el extremo no aporta ni vía ni velocidad.
OVERLAP_TOLERANCE_KM = 1e-9


@dataclass(frozen=True)
class SpeedSpan:
    km_from: float
    km_to: float
    maxspeed_kmh: int | None


@dataclass(frozen=True)
class PartSpan:
    km_from: float
    km_to: float
    source_id: str


@dataclass
class ChainedLine:
    polyline: Polyline
    speed_spans: list[SpeedSpan]
    gaps_km: list[float] = field(default_factory=list)
    part_spans: list[PartSpan] = field(default_factory=list)
    #: Empalmes rectos añadidos entre partes, en kilómetros.
    joins_km: list[float] = field(default_factory=list)


@dataclass(frozen=True)
class BuiltNode:
    spec: NodeSpec
    lon: float
    lat: float
    km: float
    offset_m: float


@dataclass(frozen=True)
class BuiltSegment:
    id: str
    seq: int
    from_node: BuiltNode
    to_node: BuiltNode
    km_from: float
    km_to: float
    length_km: float
    max_speed_kmh: int | None
    typical_speed_kmh: int | None
    #: Atributos del tramo, repartidos desde las secciones de la especificación.
    attributes: dict[str, AttributeValue]
    source_id: str
    coords: list[Coord]
    other_geometry_source_ids: list[str] = field(default_factory=list)

    @property
    def tracks(self) -> int:
        """Número de vías: el atributo ``tracks``, que toda línea ha de cubrir entera."""
        value = self.attributes[TRACKS].value
        assert isinstance(value, int)
        return value


@dataclass
class BuiltNetwork:
    spec: NetworkSpec
    line: ChainedLine
    nodes: list[BuiltNode]
    segments: list[BuiltSegment]

    @property
    def length_km(self) -> float:
        """Recorrido cargado entre los nodos extremos, como el comparador."""
        return sum(s.length_km for s in self.segments)

    def node(self, node_id: str) -> BuiltNode:
        for n in self.nodes:
            if n.spec.id == node_id:
                return n
        raise KeyError(node_id)


def _ref_ways(raw: dict[str, Any], way_ref: str) -> tuple[list[dict[str, Any]], dict[int, Coord]]:
    """Las vías del fichero que llevan esa etiqueta ``ref``, para los que no traen relación."""
    elements = raw["elements"]
    members = [
        e for e in elements if e["type"] == "way" and e.get("tags", {}).get("ref") == way_ref
    ]
    if not members:
        raise ValueError(f"el fichero no tiene vías con ref={way_ref}")
    nodes: dict[int, Coord] = {
        e["id"]: (e["lon"], e["lat"]) for e in elements if e["type"] == "node"
    }
    return members, nodes


def _relation_ways(
    raw: dict[str, Any], relation_id: int
) -> tuple[list[dict[str, Any]], dict[int, Coord]]:
    elements = raw["elements"]
    relations = [e for e in elements if e["type"] == "relation" and e["id"] == relation_id]
    if not relations:
        raise ValueError(f"la relación {relation_id} no está en el fichero")
    ways = {e["id"]: e for e in elements if e["type"] == "way"}
    nodes: dict[int, Coord] = {
        e["id"]: (e["lon"], e["lat"]) for e in elements if e["type"] == "node"
    }
    members = [
        ways[m["ref"]] for m in relations[0]["members"] if m["type"] == "way" and m["ref"] in ways
    ]
    return members, nodes


def chain_osm_relation(raw: dict[str, Any], relation_id: int) -> ChainedLine:
    """Encadena las vías de una relación OSM (descarga Overpass con nodos) en una polilínea."""
    members, nodes = _relation_ways(raw, relation_id)

    coords: list[Coord] = []
    spans: list[tuple[int, int, int | None]] = []  # (índice inicial, índice final, maxspeed)
    gaps: list[float] = []
    for way in members:
        pts = [nodes[n] for n in way["nodes"] if n in nodes]
        if len(pts) < 2:
            continue
        if coords:
            last = coords[-1]
            if haversine_km(last, pts[-1]) < haversine_km(last, pts[0]):
                pts = pts[::-1]
            gap = haversine_km(last, pts[0])
            if gap > 0.001:
                gaps.append(gap)
            else:
                pts = pts[1:]
        start = max(0, len(coords) - 1)
        coords.extend(pts)
        spans.append((start, len(coords) - 1, _parse_maxspeed(way.get("tags", {}).get("maxspeed"))))

    polyline = Polyline(coords)
    speed_spans = [
        SpeedSpan(polyline.cum_km[a], polyline.cum_km[b], ms) for a, b, ms in spans if b > a
    ]
    return ChainedLine(polyline=polyline, speed_spans=speed_spans, gaps_km=gaps)


def trace_osm_relation(
    raw: dict[str, Any],
    relation_id: int | None,
    start: Coord,
    end: Coord,
    *,
    way_ref: str | None = None,
    way_id: int | None = None,
) -> ChainedLine:
    """Camino más corto por las vías de una relación OSM entre dos puntos.

    Sirve para relaciones que incluyen las dos vías de una línea doble, ramales o miembros sin
    orden: el grafo son los nodos de las vías ``railway=rail`` y las aristas sus tramos; se
    prueban los nodos más cercanos a cada extremo hasta encontrar un camino.
    Una vía elegida por identificador puede ser de ancho métrico. En una
    relación o referencia no se mezclan las de vía estrecha con las demás.
    """

    def admits(way: dict[str, Any]) -> bool:
        tags = way.get("tags", {})
        return bool(
            tags.get("railway") == "rail"
            or (
                way_id is not None
                and way["id"] == way_id
                and tags.get("railway") == "narrow_gauge"
                and tags.get("gauge") == "1000"
            )
        )

    if relation_id is not None:
        members, nodes = _relation_ways(raw, relation_id)
        what = f"la relación {relation_id}"
    elif way_id is not None:
        what = f"la vía {way_id}"
        members = [
            r for r in raw["elements"] if r["type"] == "way" and r["id"] == way_id and admits(r)
        ]
        if len(members) != 1:
            raise ValueError(f"No se identifica {what} de forma unívoca")
        nodes = {r["id"]: (r["lon"], r["lat"]) for r in raw["elements"] if r["type"] == "node"}
        if not set(members[0]["nodes"]) <= nodes.keys():
            raise ValueError(f"Faltan nodos de {what}")
    else:
        assert way_ref is not None
        members, nodes = _ref_ways(raw, way_ref)
        what = f"las vías con ref={way_ref}"
    adjacency: dict[int, list[tuple[int, float, int]]] = defaultdict(list)
    way_speed: dict[int, int | None] = {}
    for way in members:
        if not admits(way):
            continue
        way_speed[way["id"]] = _parse_maxspeed(way["tags"].get("maxspeed"))
        ids = [n for n in way["nodes"] if n in nodes]
        for a, b in zip(ids, ids[1:], strict=False):
            length = haversine_km(nodes[a], nodes[b])
            adjacency[a].append((b, length, way["id"]))
            adjacency[b].append((a, length, way["id"]))
    if not adjacency:
        raise ValueError(f"{what} no tiene vías ferroviarias")

    def nearest(p: Coord) -> list[int]:
        return sorted(adjacency, key=lambda n: haversine_km(nodes[n], p))[:TRACE_CANDIDATES]

    # Para cada extremo se toma el nodo más cercano que esté conectado con el otro: así, si las
    # dos vías de una línea doble solo se tocan en los extremos, el trazado no salta de una a otra.
    best: tuple[int, int, dict[int, tuple[int, int]]] | None = None
    for s in nearest(start):
        dist, prev = _dijkstra(adjacency, s)
        reachable = [e for e in nearest(end) if e in dist and e != s]
        if reachable:
            best = (s, reachable[0], prev)
            break
    if best is None:
        raise ValueError(
            f"no hay camino en {what} entre {start} y {end}; "
            "¿están los dos puntos sobre la misma vía?"
        )
    s, e, prev = best
    path = [e]
    ways_used: list[int] = []
    while path[-1] != s:
        u, w = prev[path[-1]]
        path.append(u)
        ways_used.append(w)
    path.reverse()
    ways_used.reverse()
    coords = [nodes[n] for n in path]
    polyline = Polyline(coords)
    speed_spans: list[SpeedSpan] = []
    for i, w in enumerate(ways_used):
        ms = way_speed.get(w)
        if speed_spans and speed_spans[-1].maxspeed_kmh == ms:
            prev_span = speed_spans[-1]
            speed_spans[-1] = SpeedSpan(prev_span.km_from, polyline.cum_km[i + 1], ms)
        else:
            speed_spans.append(SpeedSpan(polyline.cum_km[i], polyline.cum_km[i + 1], ms))
    return ChainedLine(polyline=polyline, speed_spans=speed_spans)


def _dijkstra(
    adjacency: dict[int, list[tuple[int, float, int]]], source: int
) -> tuple[dict[int, float], dict[int, tuple[int, int]]]:
    dist = {source: 0.0}
    prev: dict[int, tuple[int, int]] = {}
    queue = [(0.0, source)]
    while queue:
        d, u = heapq.heappop(queue)
        if d > dist.get(u, float("inf")):
            continue
        for v, length, way_id in adjacency[u]:
            nd = d + length
            if nd < dist.get(v, float("inf")):
                dist[v] = nd
                prev[v] = (u, way_id)
                heapq.heappush(queue, (nd, v))
    return dist, prev


def concat_parts(parts: list[tuple[ChainedLine, str]]) -> ChainedLine:
    """Une varias partes trazadas en una sola línea, empalmando con un tramo recto si hace falta."""
    coords: list[Coord] = []
    speed_spans: list[SpeedSpan] = []
    part_spans: list[PartSpan] = []
    joins: list[float] = []
    offset = 0.0
    for part, source_id in parts:
        pts = list(part.polyline.coords)
        if coords:
            join = haversine_km(coords[-1], pts[0])
            if join * 1000 > MAX_JOIN_M:
                raise ValueError(
                    f"las partes de la geometría quedan a {join * 1000:.0f} m en el empalme"
                    f" (máximo {MAX_JOIN_M:.0f} m)"
                )
            if join > 0.001:
                joins.append(join)
                offset += join
            else:
                pts = pts[1:]
        coords.extend(pts)
        speed_spans.extend(
            SpeedSpan(s.km_from + offset, s.km_to + offset, s.maxspeed_kmh)
            for s in part.speed_spans
        )
        part_spans.append(PartSpan(offset, offset + part.polyline.length_km, source_id))
        offset += part.polyline.length_km
    return ChainedLine(
        polyline=Polyline(coords), speed_spans=speed_spans, part_spans=part_spans, joins_km=joins
    )


def _parse_maxspeed(value: str | None) -> int | None:
    if not value:
        return None
    digits = "".join(ch for ch in value if ch.isdigit())
    return int(digits) if digits else None


def place_nodes(spec: NetworkSpec, line: ChainedLine) -> list[BuiltNode]:
    built: list[BuiltNode] = []
    for n in spec.nodes:
        if n.position.km is not None:
            lon, lat = line.polyline.point_at(n.position.km)
            built.append(BuiltNode(n, lon, lat, n.position.km, 0.0))
        else:
            assert n.position.lon is not None and n.position.lat is not None
            proj = line.polyline.project((n.position.lon, n.position.lat))
            if proj.offset_m > MAX_SNAP_OFFSET_M:
                raise ValueError(
                    f"el nodo {n.id} está a {proj.offset_m:.0f} m de la línea (máximo {MAX_SNAP_OFFSET_M:.0f} m)"
                )
            lon, lat = line.polyline.point_at(proj.km)
            built.append(BuiltNode(n, lon, lat, proj.km, proj.offset_m))
    built.sort(key=lambda b: b.km)
    return built


def speed_summary(line: ChainedLine, km_from: float, km_to: float) -> tuple[int | None, int | None]:
    """Velocidad máxima y velocidad predominante (por longitud) entre dos kilómetros."""
    weights: dict[int, float] = defaultdict(float)
    for span in line.speed_spans:
        lo, hi = max(km_from, span.km_from), min(km_to, span.km_to)
        if hi - lo > OVERLAP_TOLERANCE_KM and span.maxspeed_kmh is not None:
            weights[span.maxspeed_kmh] += hi - lo
    if not weights:
        return None, None
    return max(weights), max(weights, key=lambda k: weights[k])


def distribute_attributes(
    spec: NetworkSpec, nodes: list[BuiltNode]
) -> list[dict[str, AttributeValue]]:
    """Reparte las secciones de atributo a los tramos: un diccionario por tramo, en su orden.

    ``nodes`` son los nodos ya situados y ordenados por kilómetro; el tramo ``i`` va del nodo
    ``i`` al ``i + 1``. Cada sección da su valor a los tramos que quedan entre sus dos nodos. Donde
    ninguna sección declara un atributo vale el campo de la línea que diga su regla
    (``ATTRIBUTE_RULES``), sin fuente propia. Falla si dos secciones del mismo atributo se pisan o
    si un atributo obligatorio no llega a todos los tramos.
    """
    index = {n.spec.id: i for i, n in enumerate(nodes)}
    per_segment: list[dict[str, AttributeValue]] = [{} for _ in nodes[1:]]
    problems: list[str] = []
    for section in spec.attribute_sections:
        lo, hi = sorted((index[section.from_node], index[section.to_node]))
        value = AttributeValue(section.value, section.source_id, section.checked_on)
        for i in range(lo, hi):
            if section.attribute in per_segment[i]:
                problems.append(
                    f"dos secciones de «{section.attribute}» se pisan entre"
                    f" {nodes[i].spec.id} y {nodes[i + 1].spec.id}"
                )
            else:
                per_segment[i][section.attribute] = value
    for attribute, rule in ATTRIBUTE_RULES.items():
        default = getattr(spec.line, rule.line_field) if rule.line_field else None
        for i, attributes in enumerate(per_segment):
            if attribute in attributes:
                continue
            if default is not None:
                attributes[attribute] = AttributeValue(default)
            elif rule.required:
                problems.append(
                    f"el atributo obligatorio «{attribute}» no cubre el tramo"
                    f" {nodes[i].spec.id}–{nodes[i + 1].spec.id}"
                )
    if problems:
        raise ValueError(f"atributos de tramo de {spec.line.id}: " + "; ".join(problems))
    return per_segment


def source_at(line: ChainedLine, spec: NetworkSpec, km: float) -> str:
    for span in line.part_spans:
        if span.km_from <= km <= span.km_to:
            return span.source_id
    return spec.line.geometry_source.source_id


def other_geometry_sources(line: ChainedLine, start: float, end: float, primary: str) -> list[str]:
    """Fuentes que aportan trazado dentro del tramo, en orden y sin repetir la principal.

    Una parte que termina justo en la estación pertenece al tramo anterior.
    """
    return list(
        dict.fromkeys(
            span.source_id
            for span in line.part_spans
            if span.source_id != primary
            and min(end, span.km_to) - max(start, span.km_from) > OVERLAP_TOLERANCE_KM
        )
    )


def cut_segments(
    spec: NetworkSpec, line: ChainedLine, nodes: list[BuiltNode]
) -> list[BuiltSegment]:
    segments: list[BuiltSegment] = []
    attributes = distribute_attributes(spec, nodes)
    for seq, (a, b) in enumerate(zip(nodes, nodes[1:], strict=False), start=1):
        if b.km - a.km < 0.02:
            raise ValueError(f"los nodos {a.spec.id} y {b.spec.id} están en el mismo punto")
        max_speed, typical = speed_summary(line, a.km, b.km)
        declared = attributes[seq - 1].get(MAX_SPEED)
        if declared is not None:
            # Una velocidad declarada con su fuente manda sobre la de las vías de la geometría.
            max_speed = int(declared.value)
            # La máxima documentada no es la predominante de las vías ni la comercial de
            # un servicio. Conservamos la predominante de OSM, limitada por la corrección;
            # si falta, la máxima sigue siendo la aproximación que usa el comparador.
            typical = min(typical, max_speed) if typical is not None else max_speed
        coords = line.polyline.slice(a.km, b.km)
        # En estaciones con vías paralelas dibujamos el encuentro en el eje publicado.
        # La distancia sigue medida sobre el itinerario de la fuente.
        for index, node in ((0, a), (-1, b)):
            if node.spec.anchor_geometry:
                position = node.spec.position
                assert position.lon is not None and position.lat is not None
                coords[index] = (position.lon, position.lat)
        primary = source_at(line, spec, (a.km + b.km) / 2)
        # La identidad pertenece a la ficha titular. Las distancias de este
        # trazado siguen creciendo en el orden local, incluso al volver por él.
        first, last = (b, a) if b.spec.segment_reversed else (a, b)
        segments.append(
            BuiltSegment(
                id=f"{b.spec.segment_owner or spec.line.id}:{first.spec.id}:{last.spec.id}",
                seq=seq,
                from_node=a,
                to_node=b,
                km_from=a.km,
                km_to=b.km,
                length_km=b.km - a.km,
                max_speed_kmh=max_speed,
                typical_speed_kmh=typical,
                attributes=attributes[seq - 1],
                source_id=primary,
                other_geometry_source_ids=other_geometry_sources(line, a.km, b.km, primary),
                coords=coords,
            )
        )
    return segments


def _trimmed(line: ChainedLine, start: Coord, end: Coord) -> ChainedLine:
    """El trazado entre los puntos en los que se proyectan ``start`` y ``end``."""
    km_from, km_to = sorted((line.polyline.project(start).km, line.polyline.project(end).km))
    spans = [
        SpeedSpan(max(s.km_from, km_from) - km_from, min(s.km_to, km_to) - km_from, s.maxspeed_kmh)
        for s in line.speed_spans
        if s.km_to > km_from and s.km_from < km_to
    ]
    return ChainedLine(polyline=Polyline(line.polyline.slice(km_from, km_to)), speed_spans=spans)


def build_line_geometry(spec: NetworkSpec, data_dir: Path) -> ChainedLine:
    source = spec.line.geometry_source
    if source.parts:
        parts: list[tuple[ChainedLine, str]] = []
        for part in source.parts:
            if part.adif_sections is not None:
                lines = trace_sections(
                    data_dir / part.file,
                    part.adif_sections,
                    part.from_point,
                    part.to_point,
                    trim=part.trim,
                )
                parts.extend((ChainedLine(line, []), part.source_id) for line in lines)
                continue
            if part.geojson_id is not None:
                axis = read_axis(
                    data_dir / part.file, part.geojson_id, part.from_point, part.to_point
                )
                # Las velocidades se documentan aparte, por secciones.
                parts.append((ChainedLine(polyline=axis, speed_spans=[]), part.source_id))
                continue
            raw = json.loads((data_dir / part.file).read_text(encoding="utf-8"))
            traced = trace_osm_relation(
                raw,
                part.relation_id,
                part.from_point,
                part.to_point,
                way_ref=part.way_ref,
                way_id=part.way_id,
            )
            if part.trim:
                traced = _trimmed(traced, part.from_point, part.to_point)
            parts.append((traced, part.source_id))
        return concat_parts(parts)
    assert source.file is not None and source.relation_id is not None
    raw = json.loads((data_dir / source.file).read_text(encoding="utf-8"))
    line = chain_osm_relation(raw, source.relation_id)
    line.part_spans = [PartSpan(0.0, line.polyline.length_km, source.source_id)]
    return line


def build_network(spec: NetworkSpec, data_dir: Path) -> BuiltNetwork:
    line = build_line_geometry(spec, data_dir)
    nodes = place_nodes(spec, line)
    segments = cut_segments(spec, line, nodes)
    return BuiltNetwork(spec=spec, line=line, nodes=nodes, segments=segments)


def round_coords(coords: list[Coord], ndigits: int = 6) -> list[list[float]]:
    return [[round(x, ndigits), round(y, ndigits)] for x, y in coords]
