"""Historial de cargas y comprobaciones de horarios en cada ejecución."""

from __future__ import annotations

from dataclasses import dataclass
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


@dataclass(slots=True)
class PendingImport:
    """Materializa la cabecera antes del primer cambio, una sola vez por fichero."""

    source_id: str
    version: str
    stats: Stats
    run_id: int | None = None

    async def record(self, conn: asyncpg.Connection) -> int:
        if self.run_id is None:
            self.run_id = await record_import(conn, self.source_id, self.version, self.stats)
        return self.run_id

    async def finish(self, conn: asyncpg.Connection, checked: list[int] | None) -> None:
        """Solo se comparte la última importación si también coinciden sus estadísticas."""
        if self.run_id is not None:
            return
        if checked is not None and self.stats["dataset"]["reused"]:
            previous = await conn.fetchval(
                """
                SELECT id FROM import_runs
                WHERE command = 'import gtfs' AND status = 'ok'
                    AND source_id = $1 AND feed_version = $2
                ORDER BY id DESC LIMIT 1
                """,
                self.source_id,
                self.version,
            )
            if previous is not None and await read_stats(conn, previous) == self.stats:
                checked.append(previous)
                return
        await self.record(conn)


async def record_checks(conn: asyncpg.Connection, runs: list[int], fingerprint: str) -> None:
    """Cada referencia identifica una edición verificada en esta transacción."""
    if not runs:
        return
    if not conn.is_in_transaction():
        raise RuntimeError("Las comprobaciones de horarios requieren una transacción")
    if len(set(runs)) != len(runs):
        raise ValueError("Se ha comprobado dos veces la misma importación")
    await conn.execute(
        """
        INSERT INTO import_runs (command, status, finished_at, stats)
        VALUES ('check gtfs', 'ok', now(), $1)
        """,
        {"verified_runs": runs, "fingerprint": fingerprint},
    )
