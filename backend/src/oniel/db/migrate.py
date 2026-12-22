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
    if not await conn.fetchval("SELECT to_regclass('schema_migrations') IS NOT NULL"):
        return []
    if await conn.fetchval(
        "SELECT EXISTS (SELECT FROM schema_migrations WHERE version='0029_indice_pasos')"
    ):
        return []
    try:
        prepared = await _prepare_tickets(conn)
    except asyncpg.DiskFullError:
        # Solo la 0025 admite un intervalo sin el índice secundario. Las consultas
        # por número siguen siendo válidas y las claves de cada tren se conservan.
        if not await _release_number_index(conn):
            raise
        prepared = await _prepare_tickets(conn)

    # La copia anterior de un índice solo libera espacio al confirmar. Cada
    # sustitución deja un índice utilizable, también si se interrumpe el arranque.
    for version in (
        "0026_paradas_por_bloques",
        "0027_indice_paradas",
        "0028_indice_fechas",
        "0029_indice_pasos",
    ):
        async with conn.transaction():
            if not await _ready(conn, version):
                continue
            await _apply(conn, MIGRATIONS_DIR / f"{version}.sql")
            prepared.append(version)
    return prepared


async def _ready(conn: asyncpg.Connection, version: str) -> bool:
    """Solo en el esquema precedente, con la carga serializada y bloqueos acotados."""
    previous = {p.stem for p in list_migrations() if p.stem < version}
    rows = await conn.fetch("SELECT version FROM schema_migrations")
    if {row["version"] for row in rows} != previous:
        return False
    await conn.execute("SET LOCAL lock_timeout = '1500ms'")
    await conn.execute("SET LOCAL statement_timeout = '10s'")
    await lock_import(conn)
    # Otro arranque puede haber terminado este paso mientras esperábamos.
    rows = await conn.fetch("SELECT version FROM schema_migrations")
    return {row["version"] for row in rows} == previous


async def _prepare_tickets(conn: asyncpg.Connection) -> list[str]:
    regional = "0024_billetes_consecutivos"
    number = "0025_indice_numero_tren"
    async with conn.transaction():
        if await _ready(conn, regional):
            pending = [regional, number]
        elif await _ready(conn, number):
            pending = [number]
        else:
            return []
        for target in pending:
            await _apply(conn, MIGRATIONS_DIR / f"{target}.sql")
        return pending


async def _release_number_index(conn: asyncpg.Connection) -> bool:
    """Último recurso si el índice nuevo no cabe junto al anterior en la 0024."""
    async with conn.transaction():
        if not await _ready(conn, "0025_indice_numero_tren"):
            return False
        if not await conn.fetchval("""
            SELECT EXISTS (
                SELECT FROM pg_index i
                JOIN pg_class c ON c.oid = i.indexrelid
                JOIN pg_am m ON m.oid = c.relam
                JOIN pg_attribute a ON a.attrelid = i.indrelid AND a.attnum = i.indkey[0]
                WHERE i.indexrelid = to_regclass('services_train_number_idx')
                  AND i.indrelid = to_regclass('services') AND m.amname = 'btree'
                  AND i.indnatts = 1 AND a.attname = 'train_number'
                  AND NOT i.indisunique AND NOT i.indisreplident AND NOT i.indisclustered
                  AND i.indpred IS NULL AND i.indexprs IS NULL
                  AND to_regclass('services_train_number_brin') IS NULL
            )
            """):
            return False
        await conn.execute("DROP INDEX services_train_number_idx")
        return True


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
