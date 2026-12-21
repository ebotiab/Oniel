"""Importación idempotente de la red: fuentes, operadores, línea, nodos, tramos y conexiones."""

from __future__ import annotations

import datetime as dt
import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import asyncpg
import logfire

from oniel.network.build import BuiltNetwork, build_network, round_coords
from oniel.network.spec import (
    SourceSpec,
    StopMapping,
    ZoneSpec,
    load_network_spec,
    load_sources,
    load_zones,
)


def _sha256(path: Path) -> str | None:
    if not path.exists():
        return None
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


async def upsert_sources(
    conn: asyncpg.Connection, sources: list[SourceSpec], data_dir: Path
) -> int:
    await conn.executemany(
        """
        INSERT INTO sources (id, name, publisher, url, license, license_url, retrieved_on, coverage, notes, checksum_sha256)
        VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10)
        ON CONFLICT (id) DO UPDATE SET name=EXCLUDED.name, publisher=EXCLUDED.publisher, url=EXCLUDED.url,
          license=EXCLUDED.license, license_url=EXCLUDED.license_url, retrieved_on=EXCLUDED.retrieved_on,
          coverage=EXCLUDED.coverage, notes=EXCLUDED.notes, checksum_sha256=EXCLUDED.checksum_sha256, updated_at=now()
        WHERE (sources.name, sources.publisher, sources.url, sources.license, sources.license_url,
               sources.retrieved_on, sources.coverage, sources.notes, sources.checksum_sha256)
           IS DISTINCT FROM
              (EXCLUDED.name, EXCLUDED.publisher, EXCLUDED.url, EXCLUDED.license, EXCLUDED.license_url,
               EXCLUDED.retrieved_on, EXCLUDED.coverage, EXCLUDED.notes, EXCLUDED.checksum_sha256)
        """,
        [
            (
                s.id,
                s.name,
                s.publisher,
                s.url,
                s.license,
                s.license_url,
                dt.date.fromisoformat(s.retrieved_on) if s.retrieved_on else None,
                s.coverage,
                s.notes,
                _sha256(data_dir / s.file) if s.file else None,
            )
            for s in sources
        ],
    )
    return len(sources)


#: El registro de zonas, dentro del directorio de datos.
ZONES_FILE = Path("curated") / "zonas.json"


async def upsert_zones(conn: asyncpg.Connection, zones: list[ZoneSpec]) -> int:
    await conn.executemany(
        """
        INSERT INTO zones (id, name, sort_order, cities) VALUES ($1,$2,$3,$4)
        ON CONFLICT (id) DO UPDATE SET name=EXCLUDED.name, sort_order=EXCLUDED.sort_order,
          cities=EXCLUDED.cities
        WHERE (zones.name, zones.sort_order, zones.cities)
          IS DISTINCT FROM (EXCLUDED.name, EXCLUDED.sort_order, EXCLUDED.cities)
        """,
        [(z.id, z.name, z.sort_order, z.cities) for z in zones],
    )
    return len(zones)


@dataclass(frozen=True)
class ImportedCatalogs:
    """Referencias de las fuentes y zonas ya escritas en esta transacción."""

    source_urls: dict[str, str | None]
    zone_ids: frozenset[str]


async def import_catalogs(
    conn: asyncpg.Connection, sources_path: Path, data_dir: Path
) -> ImportedCatalogs:
    sources = load_sources(sources_path)
    zones = load_zones(data_dir / ZONES_FILE)
    await upsert_sources(conn, sources, data_dir)
    await upsert_zones(conn, zones)
    return ImportedCatalogs({s.id: s.url for s in sources}, frozenset(z.id for z in zones))


async def import_network(
    conn: asyncpg.Connection,
    spec_path: Path,
    sources_path: Path,
    data_dir: Path,
    *,
    catalogs: ImportedCatalogs | None = None,
    batch_stops: dict[str, StopMapping] | None = None,
    refresh_services: bool = False,
) -> dict[str, Any]:
    spec = load_network_spec(spec_path)
    with logfire.span("import network {line}", line=spec.line.id):
        async with conn.transaction():
            if catalogs is None:
                catalogs = await import_catalogs(conn, sources_path, data_dir)
            if spec.line.zone not in catalogs.zone_ids:
                raise ValueError(
                    f"{spec.line.id} declara la zona {spec.line.zone}, que no está en zonas.json"
                )
            net = build_network(spec, data_dir)
            await conn.executemany(
                """
                INSERT INTO operators (id, name, role, source_id, timetable) VALUES ($1,$2,$3,$4,$5)
                ON CONFLICT (id) DO UPDATE SET name=EXCLUDED.name, role=EXCLUDED.role,
                  source_id=EXCLUDED.source_id, timetable=EXCLUDED.timetable
                WHERE (operators.name, operators.role, operators.source_id, operators.timetable)
                  IS DISTINCT FROM (EXCLUDED.name, EXCLUDED.role, EXCLUDED.source_id, EXCLUDED.timetable)
                """,
                [
                    (
                        op.id,
                        op.name,
                        op.role,
                        op.source_id,
                        op.timetable if op.role == "operador" else None,
                    )
                    for op in spec.operators
                ],
            )
            await _upsert_line(conn, net)
            operadores = [op.id for op in spec.operators if op.role == "operador"]
            await conn.execute(
                "DELETE FROM line_operators WHERE line_id = $1 AND operator_id <> ALL($2::text[])",
                spec.line.id,
                operadores,
            )
            # EXCEPT ALL conserva las repeticiones de la ficha. La clave primaria
            # sigue rechazándolas aunque la relación ya existiera en la base.
            await conn.execute(
                """
                INSERT INTO line_operators (line_id, operator_id)
                SELECT $1::text, unnest($2::text[])
                EXCEPT ALL
                SELECT line_id, operator_id FROM line_operators WHERE line_id = $1
                """,
                spec.line.id,
                operadores,
            )
            await _replace_nodes_and_segments(conn, net, refresh_services=refresh_services)
            shared_ids = [s.id for s in net.segments if s.to_node.spec.segment_owner]
            if shared_ids:
                found = await conn.fetch(
                    "SELECT id FROM segments WHERE id = ANY($1::text[])", shared_ids
                )
                if {row["id"] for row in found} != set(shared_ids):
                    raise ValueError(f"{spec.line.id} refiere tramos compartidos sin importar")
            await conn.execute(
                "UPDATE lines SET shared_segment_ids = $2 WHERE id = $1 AND shared_segment_ids IS DISTINCT FROM $2",
                spec.line.id,
                shared_ids,
            )
            await _replace_connections(conn, net)
            if batch_stops is None:
                await write_stop_mappings(conn, spec.stop_mappings)
            else:
                # Un nodo de otra línea tiene prioridad sobre una salida en esta, en cualquier orden.
                for stop_id, mapping in spec.stop_mappings.items():
                    previous = batch_stops.get(stop_id)
                    if previous is None or previous.node is None or mapping.node is not None:
                        batch_stops[stop_id] = mapping
        stats: dict[str, Any] = {
            "line_id": spec.line.id,
            "length_km": round(net.length_km, 3),
            "reference_length_km": spec.line.reference_length_km,
            "nodes": len(net.nodes),
            "shared_nodes": sum(1 for n in net.nodes if n.spec.shared),
            "segments": len(net.segments),
            "single_track_segments": sum(1 for s in net.segments if s.tracks == 1),
            "connections": len(spec.connections),
            "gaps": len(net.line.gaps_km),
            "joins_m": [round(j * 1000) for j in net.line.joins_km],
            "max_snap_offset_m": round(max(n.offset_m for n in net.nodes), 1),
        }
        logfire.info("network imported", **stats)
        return stats


async def _upsert_line(conn: asyncpg.Connection, net: BuiltNetwork) -> None:
    line = net.spec.line
    geometry = {"type": "LineString", "coordinates": round_coords(net.line.polyline.coords)}
    await conn.execute(
        """
        INSERT INTO lines (id, name, short_name, sort_order, zone_id, mode, infrastructure_manager_id, gauge_mm, electrification,
                           max_speed_kmh, opened_on, length_km, reference_length_km, status, description, geometry, source_id,
                           bypass_of, link_of, link_towards, link_reversal_at)
        VALUES ($1,$2,$3,$4,$17,$5,$6,$7,$8,$9,$10,$11,$12,$13,$14,$15,$16,$18,$19,$20,$21)
        ON CONFLICT (id) DO UPDATE SET name=EXCLUDED.name, short_name=EXCLUDED.short_name, sort_order=EXCLUDED.sort_order,
          zone_id=EXCLUDED.zone_id, bypass_of=EXCLUDED.bypass_of, link_of=EXCLUDED.link_of, link_towards=EXCLUDED.link_towards,
          link_reversal_at=EXCLUDED.link_reversal_at,
          mode=EXCLUDED.mode, infrastructure_manager_id=EXCLUDED.infrastructure_manager_id, gauge_mm=EXCLUDED.gauge_mm,
          electrification=EXCLUDED.electrification, max_speed_kmh=EXCLUDED.max_speed_kmh, opened_on=EXCLUDED.opened_on,
          length_km=EXCLUDED.length_km, reference_length_km=EXCLUDED.reference_length_km, status=EXCLUDED.status,
          description=EXCLUDED.description, geometry=EXCLUDED.geometry, source_id=EXCLUDED.source_id, updated_at=now()
        WHERE (lines.name, lines.short_name, lines.sort_order, lines.zone_id, lines.bypass_of,
               lines.link_of, lines.link_towards, lines.link_reversal_at, lines.mode, lines.infrastructure_manager_id,
               lines.gauge_mm, lines.electrification, lines.max_speed_kmh, lines.opened_on, lines.length_km,
               lines.reference_length_km, lines.status, lines.description, lines.geometry, lines.source_id)
           IS DISTINCT FROM
              (EXCLUDED.name, EXCLUDED.short_name, EXCLUDED.sort_order, EXCLUDED.zone_id, EXCLUDED.bypass_of,
               EXCLUDED.link_of, EXCLUDED.link_towards, EXCLUDED.link_reversal_at, EXCLUDED.mode, EXCLUDED.infrastructure_manager_id,
               EXCLUDED.gauge_mm, EXCLUDED.electrification, EXCLUDED.max_speed_kmh, EXCLUDED.opened_on, EXCLUDED.length_km,
               EXCLUDED.reference_length_km, EXCLUDED.status, EXCLUDED.description, EXCLUDED.geometry, EXCLUDED.source_id)
        """,
        line.id,
        line.name,
        line.short_name,
        line.sort_order,
        line.mode,
        line.infrastructure_manager,
        line.gauge_mm,
        line.electrification,
        line.max_speed_kmh,
        dt.date.fromisoformat(line.opened_on) if line.opened_on else None,
        round(net.length_km, 3),
        line.reference_length_km,
        line.status,
        line.description,
        geometry,
        line.geometry_source.source_id,
        line.zone,
        line.bypass_of,
        line.link_of,
        line.link_towards,
        line.link_reversal_at,
    )


async def _replace_nodes_and_segments(
    conn: asyncpg.Connection, net: BuiltNetwork, *, refresh_services: bool
) -> None:
    line_id = net.spec.line.id
    source_id = net.spec.line.verification_source_id or net.spec.line.geometry_source.source_id
    # Borrar un tramo borra en cascada hasta los pasos que no han cambiado.
    # En la carga completa comparamos los horarios antes de confirmar la red.
    # Al importar una línea suelta sí hay que invalidar sus pasos anteriores.
    if refresh_services:
        owned = [s for s in net.segments if not s.to_node.spec.segment_owner]
        await conn.execute(
            """
            DELETE FROM segments s WHERE line_id = $1 AND NOT EXISTS (
                SELECT FROM unnest($2::text[], $3::integer[]) n(id, seq)
                WHERE s.id = n.id AND s.seq = n.seq
            )
            """,
            line_id,
            [s.id for s in owned],
            [s.seq for s in owned],
        )
        attributes = [(s.id, key) for s in owned for key in s.attributes]
        await conn.execute(
            """
            DELETE FROM segment_attributes a USING segments s
            WHERE s.id = a.segment_id AND s.line_id = $1 AND NOT EXISTS (
                SELECT FROM unnest($2::text[], $3::text[]) n(id, attribute)
                WHERE s.id = n.id AND a.attribute = n.attribute
            )
            """,
            line_id,
            [k for k, _ in attributes],
            [v for _, v in attributes],
        )
    else:
        await conn.execute("DELETE FROM segments WHERE line_id = $1", line_id)
    await conn.execute(
        "DELETE FROM line_nodes WHERE line_id = $1 AND node_id IS DISTINCT FROM ($2::text[])[seq]",
        line_id,
        [n.spec.id for n in net.nodes],
    )
    # Un nodo compartido lo define otra línea: si ya existe no se toca; si aún no, se crea
    # con lo que trae esta especificación y la línea propietaria lo completará al importarse.
    # Las filas van agrupadas, una ida y vuelta por sentencia y no una por nodo o por tramo.
    conflicts = {
        True: "DO NOTHING",
        False: """DO UPDATE SET name=EXCLUDED.name, kind=EXCLUDED.kind, rank=EXCLUDED.rank, lon=EXCLUDED.lon,
              lat=EXCLUDED.lat, adif_code=EXCLUDED.adif_code, description=EXCLUDED.description,
              details=EXCLUDED.details, source_id=EXCLUDED.source_id
              WHERE nodes.* IS DISTINCT FROM EXCLUDED.*""",
    }
    for shared, conflict in conflicts.items():
        await conn.executemany(
            f"""
            INSERT INTO nodes (id, name, kind, rank, lon, lat, adif_code, description, details, source_id)
            VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10)
            ON CONFLICT (id) {conflict}
            """,
            [
                (
                    n.spec.id,
                    n.spec.name,
                    n.spec.kind,
                    n.spec.rank,
                    round(n.lon, 6),
                    round(n.lat, 6),
                    n.spec.adif_code,
                    n.spec.description,
                    n.spec.details,
                    n.spec.source_id or source_id,
                )
                for n in net.nodes
                if bool(n.spec.shared) is shared
            ],
        )
    await conn.executemany(
        """
        INSERT INTO line_nodes (line_id, node_id, seq, km, reference_pk_km) VALUES ($1,$2,$3,$4,$5)
        ON CONFLICT (line_id, node_id) DO UPDATE SET
            km=EXCLUDED.km, reference_pk_km=EXCLUDED.reference_pk_km
        WHERE line_nodes.* IS DISTINCT FROM EXCLUDED.*
        """,
        [
            (line_id, n.spec.id, seq, round(n.km, 3), n.spec.reference_pk_km)
            for seq, n in enumerate(net.nodes, start=1)
        ],
    )
    await conn.executemany(
        """
        INSERT INTO segments (id, line_id, seq, from_node_id, to_node_id, km_from, km_to, length_km, max_speed_kmh,
                              typical_speed_kmh, tracks, status, geometry, source_id, other_geometry_source_ids)
        VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11,$12,$13,$14,$15)
        ON CONFLICT (line_id, seq) DO UPDATE SET
            from_node_id=EXCLUDED.from_node_id, to_node_id=EXCLUDED.to_node_id,
            km_from=EXCLUDED.km_from, km_to=EXCLUDED.km_to, length_km=EXCLUDED.length_km,
            max_speed_kmh=EXCLUDED.max_speed_kmh, typical_speed_kmh=EXCLUDED.typical_speed_kmh,
            tracks=EXCLUDED.tracks, status=EXCLUDED.status, geometry=EXCLUDED.geometry,
            source_id=EXCLUDED.source_id, other_geometry_source_ids=EXCLUDED.other_geometry_source_ids
        WHERE segments.* IS DISTINCT FROM EXCLUDED.*
        """,
        [
            (
                s.id,
                line_id,
                s.seq,
                s.from_node.spec.id,
                s.to_node.spec.id,
                round(s.km_from, 3),
                round(s.km_to, 3),
                round(s.length_km, 3),
                s.max_speed_kmh,
                s.typical_speed_kmh,
                s.tracks,
                net.spec.line.status,
                {"type": "LineString", "coordinates": round_coords(s.coords)},
                s.source_id,
                s.other_geometry_source_ids,
            )
            for s in net.segments
            if not s.to_node.spec.segment_owner
        ],
    )
    await conn.executemany(
        """
        INSERT INTO segment_attributes (segment_id, attribute, value, source_id, checked_on)
        VALUES ($1,$2,$3,$4,$5)
        ON CONFLICT (segment_id, attribute) DO UPDATE SET
          value=EXCLUDED.value, source_id=EXCLUDED.source_id, checked_on=EXCLUDED.checked_on
        WHERE segment_attributes.* IS DISTINCT FROM EXCLUDED.*
        """,
        [
            (s.id, attribute, a.value, a.source_id, a.checked_on)
            for s in net.segments
            if not s.to_node.spec.segment_owner
            for attribute, a in sorted(s.attributes.items())
        ],
    )


async def _replace_connections(conn: asyncpg.Connection, net: BuiltNetwork) -> None:
    line_id = net.spec.line.id
    node_ids = [n.spec.id for n in net.nodes]
    ids = [c.id for c in net.spec.connections]
    if len(set(ids)) != len(ids):
        raise ValueError(f"{line_id}: ids de conexión repetidos")
    # Solo se retiran las bajas. En un nodo compartido respetamos las de otra
    # línea, salvo que esta declare el mismo id y pase a ser su titular.
    await conn.execute(
        """
        DELETE FROM connections
        WHERE id <> ALL($3::text[])
          AND (declared_by = $1 OR (
            node_id = ANY($2::text[]) AND (
              declared_by IS NULL
              OR node_id NOT IN (SELECT node_id FROM line_nodes WHERE line_id <> $1)
            )
          ))
        """,
        line_id,
        node_ids,
        ids,
    )
    for c in net.spec.connections:
        node = net.node(c.node_id)
        coords = [(node.lon, node.lat), *[(x, y) for x, y in c.sketch]]
        # si el croquis empieza en el propio nodo, no lo repetimos
        if (
            len(coords) > 1
            and abs(coords[0][0] - coords[1][0]) < 1e-6
            and abs(coords[0][1] - coords[1][1]) < 1e-6
        ):
            coords = coords[1:]
        geometry = (
            {"type": "LineString", "coordinates": round_coords(coords)} if len(coords) > 1 else None
        )
        await conn.execute(
            """
            INSERT INTO connections
              (id, node_id, name, towards, status, line_id, geometry, declared_by,
               to_node_id, towards_back)
            VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10)
            ON CONFLICT (id) DO UPDATE SET
              node_id=EXCLUDED.node_id, name=EXCLUDED.name, towards=EXCLUDED.towards,
              status=EXCLUDED.status, line_id=EXCLUDED.line_id, geometry=EXCLUDED.geometry,
              declared_by=EXCLUDED.declared_by, to_node_id=EXCLUDED.to_node_id,
              towards_back=EXCLUDED.towards_back
            WHERE connections.* IS DISTINCT FROM EXCLUDED.*
            """,
            c.id,
            c.node_id,
            c.name,
            c.towards,
            c.status,
            None,
            geometry,
            line_id,
            c.to_node_id,
            c.towards_back,
        )


async def write_stop_mappings(
    conn: asyncpg.Connection,
    mappings: dict[str, StopMapping],
    *,
    line_ids: list[str] | None = None,
) -> None:
    """Solo quien ha cargado todas las líneas puede retirar una correspondencia."""
    complete = bool(line_ids) and not await conn.fetchval(
        "SELECT EXISTS (SELECT 1 FROM lines WHERE id <> ALL($1::text[]))", line_ids
    )
    if complete:
        # La tabla describe la red actual. El histórico conserva sus códigos en service_stops.
        await conn.execute(
            "DELETE FROM stop_mappings WHERE stop_id <> ALL($1::text[])", list(mappings)
        )
    await conn.executemany(
        """
        INSERT INTO stop_mappings (stop_id, node_id, exit_node_ids) VALUES ($1,$2,$3)
        ON CONFLICT (stop_id) DO UPDATE SET
          node_id = EXCLUDED.node_id, exit_node_ids = EXCLUDED.exit_node_ids
        WHERE ($4::boolean OR EXCLUDED.node_id IS NOT NULL OR stop_mappings.node_id IS NULL)
          AND (stop_mappings.node_id, stop_mappings.exit_node_ids)
              IS DISTINCT FROM (EXCLUDED.node_id, EXCLUDED.exit_node_ids)
        """,
        [(stop_id, m.node, m.exits, complete) for stop_id, m in mappings.items()],
    )


def network_as_json(net: BuiltNetwork) -> dict[str, Any]:
    """Resumen serializable del modelo construido (para validar sin base de datos)."""
    return {
        "line": net.spec.line.id,
        "length_km": round(net.length_km, 3),
        "nodes": [
            {
                "id": n.spec.id,
                "km": round(n.km, 3),
                "offset_m": round(n.offset_m),
                "reference_pk_km": n.spec.reference_pk_km,
            }
            for n in net.nodes
        ],
        "segments": [
            {
                "id": s.id,
                "km_from": round(s.km_from, 3),
                "km_to": round(s.km_to, 3),
                "length_km": round(s.length_km, 3),
                "max_speed_kmh": s.max_speed_kmh,
                "typical_speed_kmh": s.typical_speed_kmh,
                "tracks": s.tracks,
                "attributes": {k: a.value for k, a in sorted(s.attributes.items())},
            }
            for s in net.segments
        ],
    }


def dumps(obj: Any) -> str:
    return json.dumps(obj, ensure_ascii=False, indent=2)
