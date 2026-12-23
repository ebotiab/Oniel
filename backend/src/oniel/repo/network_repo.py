"""Lectura de la red desde PostgreSQL."""

from __future__ import annotations

import asyncio
import datetime as dt
import json
from collections.abc import Sequence
from typing import Any

import asyncpg

from oniel.analysis import criticality
from oniel.db.pool import fetch_int
from oniel.domain.annotations import (
    ANNOTATION_KINDS,
    INTERRUPTION,
    schedule_note,
    scheduled_cut_note,
)
from oniel.domain.availability import availability, missing_ids, unavailable
from oniel.domain.schemas import (
    AlternativesOut,
    AnnotationOut,
    ConnectionOut,
    CoverageOut,
    Feature,
    FeatureCollection,
    InterruptionOut,
    LineDetailOut,
    LineSummary,
    MilestoneOut,
    NetworkIndexOut,
    NetworkOut,
    NodeIndexOut,
    NodeOut,
    Operator,
    SegmentOut,
    Source,
    SourceRef,
    ZoneOut,
)
from oniel.domain.station_closures import STATION_CLOSURES
from oniel.geo import simplify
from oniel.repo import cache, datasets_repo, services_repo
from oniel.routing import Graph, build_graph
from oniel.routing.turns import Turns, turn_sides


def _listed(names: list[str]) -> str:
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + f" y {names[-1]}"


def coverage_notice(
    lines: list[LineSummary], operators: Sequence[Operator] = (), gaps: Sequence[str] = ()
) -> str:
    """Aviso de cobertura construido a partir de las líneas cargadas y de sus operadores."""
    loaded = [
        o.name for o in operators if o.timetable in ("cargado", "no_oficial") and o.id not in gaps
    ]
    if not operators:
        loaded = ["Renfe"]
    expired = [o.name for o in operators if o.id in gaps]
    missing = [o.name for o in operators if o.timetable == "no_publicado"]
    unofficial = [o.name for o in operators if o.timetable == "no_oficial" and o.id not in gaps]
    # Un baipás o un enlace es parte de la línea de la que cuelga: no se nombra aparte.
    names = [
        ("el " if line.name.startswith("Ramal ") else "la ") + line.name[0].lower() + line.name[1:]
        for line in lines
        if line.bypass_of is None and line.link_of is None
    ]
    if not names:
        listed = "ninguna línea todavía"
    elif len(names) == 1:
        listed = f"únicamente {names[0]}"
    else:
        listed = _listed(names)
    absent = (
        f" No están los trenes de {_listed(missing)}, que no publica"
        f"{'n' if len(missing) > 1 else ''} sus horarios en un formato abierto."
        if missing
        else ""
    )
    if not loaded:
        return f"Esta versión de Oniel carga {listed}. No hay horarios disponibles para esta fecha."
    if expired:
        absent += f" Horario no disponible para {_listed(expired)} en la fecha de referencia. Los recuentos son parciales."
    official = [name for name in loaded if name not in unofficial]
    published = official[0] if len(official) == 1 else "cada operador"
    if not unofficial:
        origin = f" Los horarios son los publicados por {published} y no reflejan interrupciones ni"
    elif len(unofficial) == 1 and official:
        origin = (
            f" Los horarios de {unofficial[0]} salen de una compilación no oficial, que no"
            f" publica el operador; los demás son los publicados por {published}."
            " No reflejan interrupciones ni"
        )
    else:
        # Cada compilación tiene un origen y una vigencia propios.
        origin = "".join(
            f" Los horarios de {name} salen de una compilación no oficial, que no publica el operador."
            for name in unofficial
        )
        if official:
            origin += f" Los demás son los publicados por {published}."
        origin += " No reflejan interrupciones ni"
    return (
        f"Esta versión de Oniel carga {listed}, con los servicios de {_listed(loaded)} que"
        f" circulan por esta red.{absent}{origin}"
        " alteraciones del servicio; las interrupciones que Oniel conoce se señalan aparte, con"
        " su fuente y la fecha en que se comprobaron."
    )


#: Tolerancia de la geometría del índice. A la escala a la que el visor la dibuja (hasta el zoom 8,
#: unos 230 m por píxel) 200 m quedan por debajo de un píxel; más cerca ya se ha pedido la línea.
INDEX_TOLERANCE_M = 200.0


def simplified_geometry(geometry: dict[str, Any], tolerance_m: float) -> dict[str, Any]:
    """La misma geometría con menos vértices; los extremos no se mueven."""
    if geometry.get("type") != "LineString":
        return geometry
    coords = simplify([(c[0], c[1]) for c in geometry["coordinates"]], tolerance_m)
    return {"type": "LineString", "coordinates": [[lon, lat] for lon, lat in coords]}


def _milestones(value: Any) -> list[dict[str, Any]]:
    loaded = json.loads(value) if isinstance(value, str) else value
    return list(loaded or [])


def _geom(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else json.loads(value)


async def fetch_sources(conn: asyncpg.Connection) -> list[Source]:
    async def load() -> list[Source]:
        rows = await conn.fetch("SELECT * FROM sources ORDER BY id")
        return [Source(**{k: r[k] for k in Source.model_fields}) for r in rows]

    return list(await cache.remember("sources", load))


async def fetch_operators(conn: asyncpg.Connection) -> list[Operator]:
    async def load() -> list[Operator]:
        rows = await conn.fetch(
            "SELECT id, name, role, source_id, timetable FROM operators ORDER BY id"
        )
        return [Operator(**dict(r)) for r in rows]

    return list(await cache.remember("operators", load))


async def fetch_lines(conn: asyncpg.Connection) -> list[LineSummary]:
    return list(await cache.remember("lines", lambda: _load_lines(conn)))


async def _load_lines(conn: asyncpg.Connection) -> list[LineSummary]:
    rows = await conn.fetch(
        """
        SELECT l.id, l.name, l.short_name, l.sort_order, l.zone_id, l.mode,
               l.gauge_mm, l.electrification, l.max_speed_kmh, l.opened_on,
               l.length_km, l.reference_length_km, l.status, l.description,
               l.source_id, l.bypass_of, l.link_of, l.link_towards, l.link_reversal_at,
               l.shared_segment_ids, o.id AS op_id, o.name AS op_name, o.role AS op_role,
               z.name AS zone_name, z.sort_order AS zone_order, z.cities AS zone_cities,
               (SELECT count(*) FROM line_nodes ln WHERE ln.line_id = l.id) AS node_count,
               l.id IN (SELECT d.itinerary_line_id FROM service_dates d
                        WHERE d.itinerary_line_id IS NOT NULL)
               AND NOT EXISTS (SELECT 1 FROM segments s
                               JOIN service_segment_passes p ON p.segment_id = s.id
                               JOIN service_dates d USING (dataset_id, service_id)
                               WHERE s.line_id = l.id AND d.itinerary_line_id IS NULL)
                 AS observed_passes_only,
               (SELECT count(*) FROM segments s WHERE s.line_id = l.id) + cardinality(l.shared_segment_ids) AS segment_count,
               ARRAY(SELECT lo.operator_id FROM line_operators lo
                     WHERE lo.line_id = l.id ORDER BY lo.operator_id) AS operator_ids
        FROM lines l LEFT JOIN operators o ON o.id = l.infrastructure_manager_id
             LEFT JOIN zones z ON z.id = l.zone_id
        ORDER BY l.sort_order, l.id
        """
    )
    out = []
    for r in rows:
        op = Operator(id=r["op_id"], name=r["op_name"], role=r["op_role"]) if r["op_id"] else None
        out.append(
            LineSummary(
                id=r["id"],
                name=r["name"],
                short_name=r["short_name"],
                sort_order=r["sort_order"],
                zone=ZoneOut(
                    id=r["zone_id"],
                    name=r["zone_name"],
                    sort_order=r["zone_order"],
                    cities=list(r["zone_cities"]),
                )
                if r["zone_id"]
                else None,
                mode=r["mode"],
                infrastructure_manager=op,
                operator_ids=list(r["operator_ids"]),
                gauge_mm=r["gauge_mm"],
                electrification=r["electrification"],
                max_speed_kmh=r["max_speed_kmh"],
                opened_on=r["opened_on"],
                length_km=float(r["length_km"]),
                reference_length_km=float(r["reference_length_km"])
                if r["reference_length_km"]
                else None,
                status=r["status"],
                description=r["description"],
                source_id=r["source_id"],
                bypass_of=r["bypass_of"],
                link_of=r["link_of"],
                link_towards=r["link_towards"],
                link_reversal_at=r["link_reversal_at"],
                observed_passes_only=r["observed_passes_only"],
                node_count=r["node_count"],
                segment_count=r["segment_count"],
                shared_segment_ids=list(r["shared_segment_ids"]),
            )
        )
    return out


async def fetch_nodes(conn: asyncpg.Connection, line_id: str | None = None) -> list[NodeOut]:
    """Los nodos de una línea o de todas, una vez por cada línea a la que pertenecen."""
    if line_id is not None and not cache.active():
        return await _load_nodes(conn, line_id)
    # Con lo leído guardado, los de una línea salen de los de toda la red, que van en el mismo orden.
    nodes = await cache.remember("nodes", lambda: _load_nodes(conn, None))
    return [n for n in nodes if line_id is None or n.line_id == line_id]


async def _load_nodes(conn: asyncpg.Connection, line_id: str | None) -> list[NodeOut]:
    rows = await conn.fetch(
        """
        SELECT n.*, ln.line_id, ln.km, ln.reference_pk_km, ln.seq
        FROM nodes n JOIN line_nodes ln ON ln.node_id = n.id JOIN lines l ON l.id = ln.line_id
        WHERE ($1::text IS NULL OR ln.line_id = $1)
        ORDER BY l.sort_order, ln.line_id, ln.seq
        """,
        line_id,
    )
    return [
        NodeOut(
            id=r["id"],
            name=r["name"],
            kind=r["kind"],
            rank=r["rank"],
            lon=r["lon"],
            lat=r["lat"],
            adif_code=r["adif_code"],
            description=r["description"],
            details=_geom(r["details"]) if r["details"] else {},
            line_id=r["line_id"],
            km=float(r["km"]),
            reference_pk_km=float(r["reference_pk_km"])
            if r["reference_pk_km"] is not None
            else None,
            seq=r["seq"],
        )
        for r in rows
    ]


def _segment(r: asyncpg.Record) -> SegmentOut:
    return SegmentOut(
        station_closure=STATION_CLOSURES.get(r["id"]),
        id=r["id"],
        line_id=r["line_id"],
        seq=r["seq"],
        from_node_id=r["from_node_id"],
        to_node_id=r["to_node_id"],
        from_name=r["from_name"],
        to_name=r["to_name"],
        km_from=float(r["km_from"]),
        km_to=float(r["km_to"]),
        length_km=float(r["length_km"]),
        max_speed_kmh=r["max_speed_kmh"],
        typical_speed_kmh=r["typical_speed_kmh"],
        tracks=r["tracks"],
        attributes=_geom(r["attributes"]),
        status=r["status"],
        source_id=r["source_id"],
        other_geometry_source_ids=r["other_geometry_source_ids"],
    )


SEGMENT_SQL = """
    SELECT s.*, a.name AS from_name, b.name AS to_name, l.sort_order,
           COALESCE((SELECT jsonb_object_agg(sa.attribute, jsonb_build_object(
                         'value', sa.value, 'source_id', sa.source_id, 'checked_on', sa.checked_on))
                     FROM segment_attributes sa WHERE sa.segment_id = s.id), '{}'::jsonb) AS attributes
    FROM segments s JOIN nodes a ON a.id = s.from_node_id JOIN nodes b ON b.id = s.to_node_id
    JOIN lines l ON l.id = s.line_id
"""


async def fetch_segments(
    conn: asyncpg.Connection, line_id: str | None = None
) -> list[tuple[SegmentOut, dict[str, Any]]]:
    """Los tramos de una línea o de todas, cada uno con su geometría."""
    if line_id is not None and not cache.active():
        return await _load_segments(conn, line_id)
    segments = await cache.remember("segments", lambda: _load_segments(conn, None))
    if line_id is None:
        return segments
    line = next((line for line in await fetch_lines(conn) if line.id == line_id), None)
    shared = set(line.shared_segment_ids) if line else set()
    return [(s, g) for s, g in segments if s.line_id == line_id or s.id in shared]


async def _load_segments(
    conn: asyncpg.Connection, line_id: str | None
) -> list[tuple[SegmentOut, dict[str, Any]]]:
    rows = await conn.fetch(
        SEGMENT_SQL
        + """ WHERE ($1::text IS NULL OR s.line_id = $1 OR s.id = ANY(
            COALESCE((SELECT shared_segment_ids FROM lines WHERE id = $1), '{}'::text[])))
            ORDER BY l.sort_order, s.line_id, s.seq""",
        line_id,
    )
    return [(_segment(r), _geom(r["geometry"])) for r in rows]


async def fetch_segment(conn: asyncpg.Connection, segment_id: str) -> SegmentOut | None:
    if cache.active():
        return next((s for s, _ in await fetch_segments(conn) if s.id == segment_id), None)
    r = await conn.fetchrow(SEGMENT_SQL + " WHERE s.id = $1", segment_id)
    return _segment(r) if r else None


async def fetch_node(conn: asyncpg.Connection, node_id: str) -> NodeOut | None:
    nodes = [n for n in await fetch_nodes(conn) if n.id == node_id]
    return nodes[0] if nodes else None


async def fetch_connections(
    conn: asyncpg.Connection,
) -> list[tuple[ConnectionOut, dict[str, Any] | None]]:
    return list(await cache.remember("connections", lambda: _load_connections(conn)))


async def _load_connections(
    conn: asyncpg.Connection,
) -> list[tuple[ConnectionOut, dict[str, Any] | None]]:
    rows = await conn.fetch("SELECT * FROM connections ORDER BY id")
    return [
        (
            ConnectionOut(
                id=r["id"],
                node_id=r["node_id"],
                name=r["name"],
                towards=r["towards"],
                to_node_id=r["to_node_id"],
                towards_back=r["towards_back"],
                status=r["status"],
                line_id=r["line_id"],
            ),
            _geom(r["geometry"]) if r["geometry"] else None,
        )
        for r in rows
    ]


async def fetch_annotations(
    conn: asyncpg.Connection,
    *,
    kind: str | None = None,
    day: dt.date | None = None,
    segment_id: str | None = None,
    line_id: str | None = None,
) -> list[AnnotationOut]:
    """Anotaciones registradas, con sus tramos y sus fuentes.

    ``kind`` deja solo las de ese tipo; ``day``, las vigentes ese día; ``segment_id``, las que
    afectan a ese tramo; ``line_id``, las de esa línea o de alguno de sus nodos. Los tramos
    afectados son los que quedan entre los dos nodos de la anotación según su orden en la línea.
    """
    if not cache.active():
        return await _load_annotations(
            conn, kind=kind, day=day, segment_id=segment_id, line_id=line_id
        )
    # Con lo leído guardado se filtran aquí todas las registradas, con las mismas condiciones que
    # la consulta y en su mismo orden (`tests/test_integration_db.py` compara los dos caminos).
    everything = await cache.remember("annotations", lambda: _load_annotations(conn))
    on_line = {n.id for n in await fetch_nodes(conn, line_id)} if line_id is not None else set()
    return [
        a
        for a in everything
        if (kind is None or a.kind == kind)
        and (day is None or (a.active_on(day)))
        and (line_id is None or a.line_id == line_id or a.node_id in on_line)
        and (segment_id is None or segment_id in a.segment_ids)
    ]


async def _load_annotations(
    conn: asyncpg.Connection,
    *,
    kind: str | None = None,
    day: dt.date | None = None,
    segment_id: str | None = None,
    line_id: str | None = None,
) -> list[AnnotationOut]:
    rows = await conn.fetch(
        """
        SELECT a.*, fa.name AS from_name, tb.name AS to_name, n.name AS node_name,
               lf.km AS km_from, lt.km AS km_to,
               ARRAY(SELECT s.id FROM segments s
                     WHERE s.line_id = a.line_id AND s.seq >= lf.seq AND s.seq < lt.seq
                     ORDER BY s.seq) AS segment_ids
        FROM annotations a
        LEFT JOIN lines l ON l.id = a.line_id
        LEFT JOIN line_nodes lf ON lf.line_id = a.line_id AND lf.node_id = a.from_node_id
        LEFT JOIN line_nodes lt ON lt.line_id = a.line_id AND lt.node_id = a.to_node_id
        LEFT JOIN nodes fa ON fa.id = a.from_node_id
        LEFT JOIN nodes tb ON tb.id = a.to_node_id
        LEFT JOIN nodes n ON n.id = a.node_id
        WHERE ($1::date IS NULL OR ((a.start_date IS NULL OR a.start_date <= $1)
                                    AND (a.ended_on IS NULL OR $1 < a.ended_on)
                                    AND (a.status <> 'programada' OR $1 < a.expected_end_date)))
          AND ($2::text IS NULL OR a.line_id = $2 OR EXISTS (
                SELECT 1 FROM line_nodes x WHERE x.line_id = $2 AND x.node_id = a.node_id))
          AND ($3::text IS NULL OR a.kind = $3)
        ORDER BY l.sort_order NULLS LAST, a.line_id NULLS LAST, lf.seq NULLS LAST,
                 a.start_date NULLS LAST, a.id
        """,
        day,
        line_id,
        kind,
    )
    source_rows = await conn.fetch("SELECT id, name, publisher, url FROM sources")
    sources = {r["id"]: SourceRef(**dict(r)) for r in source_rows}
    out: list[AnnotationOut] = []
    for r in rows:
        segment_ids = list(r["segment_ids"])
        if segment_id is not None and segment_id not in segment_ids:
            continue
        refs = [sources[s] for s in r["source_ids"] if s in sources]
        publisher = refs[0].publisher if refs else "fuente sin registrar"
        declared = ANNOTATION_KINDS.get(r["kind"])
        cuts = declared is not None and declared.cuts_service and r["start_date"] is not None
        out.append(
            AnnotationOut(
                id=r["id"],
                kind=r["kind"],
                status=r["status"],
                line_id=r["line_id"],
                from_node_id=r["from_node_id"],
                to_node_id=r["to_node_id"],
                from_name=r["from_name"],
                to_name=r["to_name"],
                km_from=float(r["km_from"]) if r["km_from"] is not None else None,
                km_to=float(r["km_to"]) if r["km_to"] is not None else None,
                segment_ids=segment_ids,
                node_id=r["node_id"],
                node_name=r["node_name"],
                geometry=_geom(r["geometry"]) if r["geometry"] else None,
                start_date=r["start_date"],
                expected_end_date=r["expected_end_date"],
                expected_end_text=r["expected_end_text"],
                ended_on=r["ended_on"],
                title=r["title"],
                reason=r["reason"],
                note=r["note"],
                milestones=[MilestoneOut(**m) for m in _milestones(r["milestones"])],
                sources=refs,
                checked_on=r["checked_on"],
                schedule_note=(
                    scheduled_cut_note(r["start_date"], r["expected_end_date"], publisher)
                    if cuts and r["status"] == "programada"
                    else schedule_note(r["start_date"], r["ended_on"], publisher)
                    if cuts
                    else None
                ),
            )
        )
    return out


async def fetch_interruptions(
    conn: asyncpg.Connection,
    *,
    day: dt.date | None = None,
    segment_id: str | None = None,
    line_id: str | None = None,
) -> list[InterruptionOut]:
    """Las anotaciones de tipo ``interrupcion``: lo que corta la circulación en sus tramos."""
    return await fetch_annotations(
        conn, kind=INTERRUPTION, day=day, segment_id=segment_id, line_id=line_id
    )


async def fetch_network(conn: asyncpg.Connection) -> NetworkOut:
    lines = await fetch_lines(conn)
    line_rows = await conn.fetch("SELECT id, name, geometry FROM lines ORDER BY sort_order, id")
    nodes = await fetch_nodes(conn)
    segments = await fetch_segments(conn)
    connections = await fetch_connections(conn)
    # Un nodo compartido por dos líneas aparece una vez por línea en `nodes` (con su km en cada
    # una) pero solo una vez en el mapa.
    node_features: list[Feature] = []
    seen: set[str] = set()
    for n in nodes:
        if n.id in seen:
            continue
        seen.add(n.id)
        node_features.append(
            Feature(
                id=n.id,
                geometry={"type": "Point", "coordinates": [n.lon, n.lat]},
                properties={
                    **n.model_dump(exclude={"id", "details", "description"}),
                    "line_ids": [m.line_id for m in nodes if m.id == n.id],
                },
            )
        )
    return NetworkOut(
        lines=lines,
        nodes=nodes,
        segments=[s for s, _ in segments],
        connections=[c for c, _ in connections],
        line_features=FeatureCollection(
            features=[
                Feature(id=r["id"], geometry=_geom(r["geometry"]), properties={"name": r["name"]})
                for r in line_rows
            ]
        ),
        segment_features=FeatureCollection(
            features=[
                Feature(id=s.id, geometry=g, properties=s.model_dump(exclude={"id"}))
                for s, g in segments
            ]
        ),
        node_features=FeatureCollection(features=node_features),
        connection_features=_connection_features(connections),
        annotations=await fetch_annotations(conn),
    )


def _connection_features(
    connections: list[tuple[ConnectionOut, dict[str, Any] | None]],
) -> FeatureCollection:
    return FeatureCollection(
        features=[
            Feature(id=c.id, geometry=g, properties=c.model_dump(exclude={"id"}))
            for c, g in connections
            if g is not None
        ]
    )


async def fetch_index(
    conn: asyncpg.Connection, tolerance_m: float = INDEX_TOLERANCE_M
) -> NetworkIndexOut:
    """Índice ligero de la red: todo salvo los textos de los nodos y la geometría completa."""
    # Entero, porque lo que cuesta es simplificar la geometría de cada tramo.
    return await cache.remember(("index", tolerance_m), lambda: _build_index(conn, tolerance_m))


async def _build_index(conn: asyncpg.Connection, tolerance_m: float) -> NetworkIndexOut:
    nodes = await fetch_nodes(conn)
    segments = await fetch_segments(conn)
    connections = await fetch_connections(conn)
    return NetworkIndexOut(
        lines=await fetch_lines(conn),
        nodes=[
            NodeIndexOut(
                **n.model_dump(exclude={"description", "details"}),
                track_groups=n.track_groups,
                reversal_pairs=n.reversal_pairs,
            )
            for n in nodes
        ],
        segment_features=FeatureCollection(
            features=[
                Feature(
                    id=s.id,
                    geometry=simplified_geometry(g, tolerance_m),
                    properties=s.model_dump(exclude={"id"}),
                )
                for s, g in segments
            ]
        ),
        connections=[c for c, _ in connections],
        connection_features=_connection_features(connections),
        annotations=await fetch_annotations(conn),
        simplify_tolerance_m=tolerance_m,
        turns=await fetch_turns(conn),
    )


async def fetch_line_detail(
    conn: asyncpg.Connection, line_id: str, day: dt.date | None = None
) -> LineDetailOut | None:
    """El detalle de una línea, con los pasos por tramo de ``day`` (por defecto, el de referencia)."""
    line = next((ln for ln in await fetch_lines(conn) if ln.id == line_id), None)
    if line is None:
        return None
    nodes = await fetch_nodes(conn, line_id)
    segments = await fetch_segments(conn, line_id)
    node_ids = {n.id for n in nodes}
    seq = {n.id: i for i, n in enumerate(nodes, 1)}
    km = {n.id: n.km for n in nodes}
    shared = set(line.shared_segment_ids)
    segments = sorted(
        (
            (
                s.model_copy(
                    update={
                        # La geometría y los extremos se publican siempre en
                        # el sentido del titular, con la posición de esta ficha.
                        "seq": min(seq[s.from_node_id], seq[s.to_node_id]),
                        "km_from": km[s.from_node_id],
                        "km_to": km[s.to_node_id],
                    }
                )
                if s.id in shared
                else s,
                g,
            )
            for s, g in segments
        ),
        key=lambda item: item[0].seq,
    )
    segment_ids = {s.id for s, _ in segments}
    if day is None:
        _, _, day = await feed_bounds(conn)
    counts = await services_repo.daily_counts(conn, day) if day else {}
    by_operator = await services_repo.daily_counts_by_operator(conn, day) if day else {}
    return LineDetailOut(
        line=line,
        nodes=nodes,
        segments=[s for s, _ in segments],
        segment_features=FeatureCollection(
            features=[
                Feature(id=s.id, geometry=g, properties=s.model_dump(exclude={"id"}))
                for s, g in segments
            ]
        ),
        connections=[
            c
            for c, _ in await fetch_connections(conn)
            if c.node_id in node_ids or c.to_node_id in node_ids
        ],
        annotations=await fetch_annotations(conn, line_id=line_id),
        date=day,
        **availability(await datasets_repo.fetch_datasets(conn), day, location=line.id).warnings(
            line.operator_ids
        ),
        # Todos los tramos de la línea, también el que no lleva ningún tren ese día: figura con 0.
        counts={s.id: counts.get(s.id, 0) for s, _ in segments} if day else {},
        counts_by_operator={k: v for k, v in by_operator.items() if k in segment_ids},
        network_max_count=max(counts.values(), default=0),
    )


async def fetch_turns(conn: asyncpg.Connection) -> Turns:
    """Los lados de cada nodo que no es estación, sacados de la geometría completa de los tramos."""

    async def load() -> Turns:
        nodes = await fetch_nodes(conn)
        stations = {n.id for n in nodes if n.kind == "estacion"}
        reach = {n.id: n.details["turn_reach_m"] for n in nodes if "turn_reach_m" in n.details}
        turns, _ = turn_sides(await fetch_segments(conn), stations, reach)
        return turns

    return await cache.remember("turns", load)


async def fetch_graph(conn: asyncpg.Connection) -> Graph:
    """Grafo de rutas de todas las líneas cargadas (``oniel.routing``)."""

    async def load() -> Graph:
        return build_graph(
            await fetch_lines(conn),
            await fetch_nodes(conn),
            [s for s, _ in await fetch_segments(conn)],
            await fetch_turns(conn),
        )

    return await cache.remember("graph", load)


async def fetch_segment_alternatives(
    conn: asyncpg.Connection, day: dt.date | None = None
) -> AlternativesOut:
    """Trenes por tramo de ``day`` (por defecto, el de referencia) y su alternativa en la red cargada."""
    if day is None:
        _, _, day = await feed_bounds(conn)
    # El cálculo tarda segundos (`docs/simulacion.md`, «Tramos sin alternativa»): el de cada día se
    # guarda mientras los datos no cambien. De uno en uno: si llegan dos peticiones del mismo día
    # antes de que esté guardado, la segunda espera y lo encuentra hecho.
    async with _alternatives_lock:
        return await cache.remember(("alternatives", day), lambda: _segment_alternatives(conn, day))


#: Solo un cálculo de los tramos sin otro camino a la vez (`fetch_segment_alternatives`).
_alternatives_lock = asyncio.Lock()


async def _segment_alternatives(conn: asyncpg.Connection, day: dt.date | None) -> AlternativesOut:
    lines = await fetch_lines(conn)
    running = {operator_id for line in lines for operator_id in line.operator_ids}
    graph = await fetch_graph(conn)
    paths = await services_repo.service_paths(conn, day) if day else []
    gaps = availability(await datasets_repo.fetch_datasets(conn), day).warnings(running)
    # Es cálculo puro y dura segundos: en otro hilo, para que la API siga contestando mientras
    # tanto. Dentro del bucle, `/healthz` no respondía y Render daba la instancia por caída (#262).
    segments = await asyncio.to_thread(criticality.segment_alternatives, graph, paths)
    return AlternativesOut(
        date=day,
        line_ids=[line.id for line in lines],
        partial_operator_ids=gaps["partial_operator_ids"],
        missing_operator_ids=[
            o.id
            for o in await fetch_operators(conn)
            if (o.timetable == "no_publicado" or o.id in gaps["missing_operator_ids"])
            and o.id in running
        ],
        scope_note=criticality.SCOPE_NOTE,
        method=criticality.METHOD,
        segments=segments,
    )


async def feed_bounds(
    conn: asyncpg.Connection,
) -> tuple[dt.date | None, dt.date | None, dt.date | None]:
    """Primer y último día con servicio y día de referencia de los conjuntos de datos vigentes."""
    return await datasets_repo.feed_bounds(conn)


async def fetch_coverage(conn: asyncpg.Connection) -> CoverageOut:
    return await cache.remember("coverage", lambda: _build_coverage(conn))


async def _build_coverage(conn: asyncpg.Connection) -> CoverageOut:
    lines = await fetch_lines(conn)
    # Tras una actualización pueden quedar nodos de versiones anteriores.
    # Una estación cuenta una vez si pertenece a alguna línea de la red actual.
    station_count = await fetch_int(
        conn,
        """SELECT count(*) FROM nodes n WHERE n.kind = 'estacion'
           AND EXISTS (SELECT 1 FROM line_nodes ln WHERE ln.node_id = n.id)""",
    )
    start, end, ref = await feed_bounds(conn)
    operators = await fetch_operators(conn)
    datasets = await datasets_repo.fetch_datasets(conn)
    active = await datasets_repo.fetch_active_datasets(conn, ref) if ref else []
    gaps = unavailable(datasets, ref) if ref else datasets
    service_count = await fetch_int(
        conn,
        "SELECT count(DISTINCT train_number) FROM services WHERE dataset_id = ANY($1::text[])",
        [d.id for d in active],
    )
    # La longitud de cada línea incluye los tramos que toma de otra. Descontamos
    # cada uso compartido sin traer a la API las coordenadas de toda la red.
    shared = await conn.fetch(
        """
        SELECT s.length_km
        FROM lines l JOIN segments s ON s.id = ANY(l.shared_segment_ids)
        JOIN lines owner ON owner.id = s.line_id
        ORDER BY owner.sort_order, s.line_id, s.seq
        """
    )
    return CoverageOut(
        lines=lines,
        total_length_km=round(
            sum(line.length_km for line in lines) - sum(float(r["length_km"]) for r in shared),
            1,
        ),
        station_count=station_count,
        service_count=service_count,
        operators=operators,
        feed_start=start,
        feed_end=end,
        reference_date=ref,
        datasets=active,
        unavailable_datasets=gaps,
        history_start=min((d.valid_from for d in datasets), default=None),
        history_end=max((d.valid_to for d in datasets), default=None),
        sources=await fetch_sources(conn),
        notice=coverage_notice(lines, operators, missing_ids(gaps, (o.id for o in operators))),
    )
