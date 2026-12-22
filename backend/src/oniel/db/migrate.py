"""Migraciones SQL sencillas: ficheros numerados aplicados una sola vez."""

from __future__ import annotations

from pathlib import Path

import asyncpg

MIGRATIONS_DIR = Path(__file__).parent / "migrations"


def list_migrations() -> list[Path]:
    return sorted(MIGRATIONS_DIR.glob("*.sql"))


async def applied_versions(conn: asyncpg.Connection) -> set[str]:
    await conn.execute(
        """
        CREATE TABLE IF NOT EXISTS schema_migrations (
            version TEXT PRIMARY KEY,
            applied_at TIMESTAMPTZ NOT NULL DEFAULT now()
        )
        """
    )
    rows = await conn.fetch("SELECT version FROM schema_migrations")
    return {r["version"] for r in rows}


async def lock_import(conn: asyncpg.Connection) -> None:
    """Serializa las cargas y la preparación del esquema en la misma base."""
    await conn.execute("SELECT pg_advisory_xact_lock(hashtextextended('oniel.import.all', 0))")


async def prepare_for_import(conn: asyncpg.Connection) -> list[str]:
    """Adelanta solo los índices compatibles con la API anterior y libera sus bloqueos."""
    if conn.is_in_transaction():
        raise RuntimeError("La preparación necesita una transacción independiente")
    regional = "0024_billetes_consecutivos"
    number = "0025_indice_numero_tren"
    previous = {p.stem for p in list_migrations() if p.stem < regional}
    async with conn.transaction():
        if not await conn.fetchval("SELECT to_regclass('schema_migrations') IS NOT NULL"):
            return []
        rows = await conn.fetch("SELECT version FROM schema_migrations")
        done = {row["version"] for row in rows}
        if done == previous:
            pending = [regional, number]
        elif done == previous | {regional}:
            pending = [number]
        else:
            return []
        await lock_import(conn)
        # Otro arranque puede haber terminado la migración mientras esperábamos.
        if await applied_versions(conn) != done:
            return []
        # El índice anterior solo libera espacio al confirmar. Evitar que su
        # sustitución bloquee las lecturas durante toda la carga de horarios.
        await conn.execute("SET LOCAL lock_timeout = '1500ms'")
        await conn.execute("SET LOCAL statement_timeout = '10s'")
        for target in pending:
            await _apply(conn, MIGRATIONS_DIR / f"{target}.sql")
        return pending


async def _apply(conn: asyncpg.Connection, path: Path) -> None:
    await conn.execute(path.read_text(encoding="utf-8"))
    await conn.execute("INSERT INTO schema_migrations (version) VALUES ($1)", path.stem)


async def migrate(conn: asyncpg.Connection) -> list[str]:
    """Aplica las migraciones pendientes y devuelve sus nombres."""
    done = await applied_versions(conn)
    applied: list[str] = []
    for path in list_migrations():
        version = path.stem
        if version in done:
            continue
        async with conn.transaction():
            await _apply(conn, path)
        applied.append(version)
    return applied


async def drop_everything(conn: asyncpg.Connection) -> None:
    """Borra el esquema de Oniel (solo para desarrollo y pruebas)."""
    await conn.execute("DROP SCHEMA public CASCADE; CREATE SCHEMA public;")
