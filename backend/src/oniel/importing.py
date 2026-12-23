"""Importación completa y repetible, con una huella para saltarla cuando nada ha cambiado.

En Render (plan gratuito) la API se suspende sin tráfico y cada despertar ejecuta `import all`,
que allí tarda minutos (docs/despliegue.md, «Cargar o refrescar los datos»). La huella identifica lo que esa importación cargaría: el
commit desplegado (``RENDER_GIT_COMMIT``) o, fuera de Render, un hash de ``data/`` y ``src/oniel/``.
Si coincide con la última importación registrada, ``--if-changed`` deja la base como está.
"""

from __future__ import annotations

import hashlib
import os
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import TYPE_CHECKING, Any

import asyncpg
import logfire

if TYPE_CHECKING:
    from oniel.network.spec import FeedSpec

#: Código cuya modificación obliga a reimportar (reglas de recorrido, migraciones, exportación…).
SRC_DIR = Path(__file__).resolve().parent
FINGERPRINT_KEY = "import all"
_IGNORED_DIRS = {"__pycache__"}
_IGNORED_SUFFIXES = {".pyc", ".pyo"}


def _files(root: Path) -> list[Path]:
    return sorted(
        path
        for path in root.rglob("*")
        if path.is_file()
        and path.suffix not in _IGNORED_SUFFIXES
        and not _IGNORED_DIRS.intersection(path.relative_to(root).parts)
    )


def import_fingerprint(
    data_dir: Path, src_dir: Path = SRC_DIR, *, env: Mapping[str, str] | None = None
) -> str:
    """Huella de lo que importaría `import all`: el commit desplegado o un hash de datos y código."""
    environ = os.environ if env is None else env
    commit = environ.get("RENDER_GIT_COMMIT")
    if commit:
        return f"git:{commit}"
    digest = hashlib.sha256()
    for root in (data_dir, src_dir):
        for path in _files(root):
            digest.update(f"{root.name}/{path.relative_to(root).as_posix()}\0".encode())
            digest.update(path.read_bytes())
            digest.update(b"\0")
    return f"files:{digest.hexdigest()}"


async def last_import_fingerprint(conn: asyncpg.Connection) -> str | None:
    value: str | None = await conn.fetchval(
        "SELECT value FROM import_state WHERE key = $1", FINGERPRINT_KEY
    )
    return value


async def record_import_fingerprint(conn: asyncpg.Connection, fingerprint: str) -> None:
    await conn.execute(
        """
        INSERT INTO import_state (key, value, updated_at) VALUES ($1, $2, now())
        ON CONFLICT (key) DO UPDATE SET value = EXCLUDED.value, updated_at = now()
        """,
        FINGERPRINT_KEY,
        fingerprint,
    )


async def run_import_all(
    conn: asyncpg.Connection,
    *,
    specs: list[Path],
    sources: Path,
    feeds: Sequence[FeedSpec],
    data_dir: Path,
    snapshot_dir: Path | None,
    annotations: Path | None = None,
    if_changed: bool = False,
    src_dir: Path = SRC_DIR,
) -> dict[str, Any]:
    """Migra, importa la red, las anotaciones y cada fichero de horarios, exporta la instantánea y registra la huella.

    Con ``if_changed`` devuelve ``{"skipped": True}`` sin tocar los datos cuando la huella coincide
    con la de la última importación. Las migraciones se aplican siempre: son baratas y la tabla de
    estado sale de ellas.

    Todo va dentro de un tramo «import all» que lleva el resultado en ``outcome`` (``skipped``,
    ``completed`` o ``failed``) y los recuentos: es lo que lee `oniel-data obs estado`.
    """
    from oniel.db.migrate import lock_import

    # El tramo solo se envía al terminar; este aviso deja ver una importación en curso.
    logfire.info("import all started", if_changed=if_changed)
    with logfire.span("import all", if_changed=if_changed) as span:
        try:
            async with conn.transaction():
                # Dos arranques pueden llegar a la vez, incluso a una base sin tablas.
                # El segundo comprueba la huella después de que termine el primero.
                await lock_import(conn)
                result = await _import_all(
                    conn,
                    specs=specs,
                    sources=sources,
                    feeds=feeds,
                    data_dir=data_dir,
                    snapshot_dir=snapshot_dir,
                    annotations=annotations,
                    if_changed=if_changed,
                    src_dir=src_dir,
                )
        except BaseException:
            span.set_attribute("outcome", "failed")
            raise
        span.set_attributes(import_summary(result))
        return result


def import_summary(result: Mapping[str, Any]) -> dict[str, Any]:
    """Lo que el tramo de la importación dice de su resultado: cómo acabó y cuánto cargó."""
    summary: dict[str, Any] = {
        "outcome": "skipped" if result["skipped"] else "completed",
        "fingerprint": result["fingerprint"],
        "migrations": len(result["migrations"]),
    }
    if not result["skipped"]:
        summary |= {
            "lines": len(result["network"]),
            "feeds": len(result["gtfs"]),
            "trips_imported": sum(int(g.get("trips_imported", 0)) for g in result["gtfs"]),
            "datasets_removed": len(result["datasets_removed"]),
            "snapshot_exported": result["snapshot"] is not None,
        }
    return summary


async def _import_all(
    conn: asyncpg.Connection,
    *,
    specs: list[Path],
    sources: Path,
    feeds: Sequence[FeedSpec],
    data_dir: Path,
    snapshot_dir: Path | None,
    annotations: Path | None,
    if_changed: bool,
    src_dir: Path,
) -> dict[str, Any]:
    # Importaciones perezosas, como en la CLI: la red y el GTFS cargan dependencias pesadas.
    from oniel.db.migrate import migrate
    from oniel.export.snapshot import export_snapshot
    from oniel.gtfs.history import record_checks
    from oniel.gtfs.importer import analyze_passes, import_gtfs, load_gtfs_network
    from oniel.network.adif import release_sections
    from oniel.network.annotations import import_annotations
    from oniel.network.importer import import_catalogs, import_network, write_stop_mappings
    from oniel.network.spec import StopMapping

    migrations = await migrate(conn)
    fingerprint = import_fingerprint(data_dir, src_dir)
    if if_changed and await last_import_fingerprint(conn) == fingerprint:
        return {"skipped": True, "fingerprint": fingerprint, "migrations": migrations}

    # Cada fuente se comprueba una vez, aunque la citen varias líneas y anotaciones.
    catalogs = await import_catalogs(conn, sources, data_dir) if specs else None
    stops: dict[str, StopMapping] = {}
    try:
        nets = [
            await import_network(
                conn,
                path,
                sources,
                data_dir,
                catalogs=catalogs,
                batch_stops=stops,
                refresh_services=True,
            )
            for path in specs
        ]
    finally:
        # La geometría ya queda en la transacción. Los horarios no necesitan
        # la copia de todos los tramos de Adif que han compartido las líneas.
        release_sections()
    if nets:
        await write_stop_mappings(conn, stops, line_ids=[net["line_id"] for net in nets])
    # Las anotaciones se refieren a nodos de las líneas: van después de la red.
    notes = (
        await import_annotations(conn, annotations, sources, data_dir, catalogs=catalogs)
        if annotations
        else None
    )
    # Un conjunto de datos por fichero declarado, del más antiguo al más reciente. La lista es la
    # referencia: reimportar la red borra los pasos por tramo de todos los conjuntos, así que uno
    # que ya no esté declarado se quedaría sin ellos y se retira.
    network = await load_gtfs_network(conn, specs if feeds else ())
    checked: list[int] | None = [] if if_changed and len(feeds) > 1 else None
    gtfs = [
        await import_gtfs(
            conn,
            data_dir / feed.file,
            network,
            source_id=feed.source_id,
            operator_id=feed.operator_id,
            retrieved_on=feed.retrieved_on,
            data_dir=data_dir,
            product=feed.product,
            stop_id_prefix=feed.stop_id_prefix,
            stop_id_aliases=feed.stop_id_aliases,
            names_stops=feed.names_stops,
            train_number_field=feed.train_number_field,
            trip_changes=feed.trip_changes,
            active_from=feed.active_from,
            defer_analyze=True,
            # Una edición posterior no desdobla el primer recorte del 19 de diciembre.
            # Su clave histórica debe ser idéntica en la carga inicial y en el refresco.
            sole_extract=sum(
                f.source_id == feed.source_id and f.retrieved_on <= feed.retrieved_on for f in feeds
            )
            == 1,
            checked=checked,
        )
        for feed in feeds
    ]
    if checked:
        await record_checks(conn, checked, fingerprint)
    removed = await conn.fetch(
        "DELETE FROM datasets WHERE NOT (id = ANY($1::text[])) RETURNING id",
        [g["dataset"]["id"] for g in gtfs],
    )
    # Los recuentos de la instantánea ya deben ver las estadísticas de la carga
    # completa. La actualización automática no ve todavía esta transacción.
    await analyze_passes(conn)
    snap = await export_snapshot(conn, snapshot_dir) if snapshot_dir else None
    await record_import_fingerprint(conn, fingerprint)
    return {
        "skipped": False,
        "fingerprint": fingerprint,
        "migrations": migrations,
        "network": nets,
        "annotations": notes,
        "gtfs": gtfs,
        "datasets_removed": sorted(r["id"] for r in removed),
        "snapshot": snap,
    }
