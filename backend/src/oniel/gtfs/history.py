"""Una fila por ejecución y una sola copia de las estadísticas que coinciden."""

from __future__ import annotations

from typing import Any

import asyncpg

from oniel.db.pool import fetch_int

Stats = dict[str, Any]


def encode_stats(stats: Stats, base_id: int, base: Stats) -> Stats:
    """Solo se comparte un documento completo de la misma edición."""
    if "base_run" in base or "base_run" in stats:
        raise ValueError("No se pueden encadenar referencias de importación")
    # Si hay bajas o cambia el formato, guardar otro documento completo.
    if stats.keys() != base.keys() or not base["lines"].keys() <= stats["lines"].keys():
        return stats
    changes = {k: v for k, v in stats.items() if k != "lines" and v != base[k]}
    lines = {
        k: v for k, v in stats["lines"].items() if k not in base["lines"] or v != base["lines"][k]
    }
    if lines:
        changes["lines"] = lines
    return {"base_run": base_id, **changes}


def restore_stats(record: Stats, base: Stats | None) -> Stats:
    """Devuelve también las estadísticas antiguas tal como se escribieron."""
    if "base_run" not in record:
        return record
    if base is None or "base_run" in base:
        raise ValueError("Falta la importación original o no es un documento completo")
    changes = {k: v for k, v in record.items() if k != "base_run"}
    return {**base, **changes, "lines": {**base["lines"], **changes.get("lines", {})}}


async def read_stats(conn: asyncpg.Connection, run_id: int) -> Stats:
    row = await conn.fetchrow(
        """
        SELECT r.stats, b.stats AS original
        FROM import_runs r
        LEFT JOIN import_runs b ON b.id = (r.stats->>'base_run')::int AND b.id < r.id
            AND b.command = r.command AND b.status = 'ok'
            AND b.source_id = r.source_id AND b.feed_version = r.feed_version
        WHERE r.id = $1 AND r.command = 'import gtfs' AND r.status = 'ok'
        """,
        run_id,
    )
    if row is None:
        raise ValueError(f"No hay una importación correcta con id {run_id}")
    return restore_stats(row["stats"], row["original"])


async def record_import(
    conn: asyncpg.Connection, source_id: str, feed_version: str, stats: Stats
) -> int:
    """La fila y sus servicios se hacen visibles juntos al confirmar la transacción."""
    if not conn.is_in_transaction():
        raise RuntimeError("La carga de servicios requiere una transacción")
    record = stats
    if stats["dataset"]["reused"]:
        base = await conn.fetchrow(
            """
            SELECT id, stats FROM import_runs
            WHERE command = 'import gtfs' AND status = 'ok'
                AND source_id = $1 AND feed_version = $2 AND NOT (stats ? 'base_run')
                AND stats->'dataset'->>'sha256' = $3 AND stats->'dataset'->>'id' = $4
            ORDER BY id DESC LIMIT 1
            """,
            source_id,
            feed_version,
            stats["dataset"]["sha256"],
            stats["dataset"]["id"],
        )
        if base is not None:
            record = encode_stats(stats, base["id"], base["stats"])
            if restore_stats(record, base["stats"]) != stats:
                raise ValueError("La reconstrucción del historial no coincide con la importación")
    return await fetch_int(
        conn,
        """
        INSERT INTO import_runs (command, source_id, status, feed_version, finished_at, stats)
        VALUES ('import gtfs', $1, 'ok', $2, now(), $3)
        RETURNING id
        """,
        source_id,
        feed_version,
        record,
    )
