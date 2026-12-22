"""Preparación del índice regional con la versión anterior de la API aún en servicio."""

from __future__ import annotations

from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from pathlib import Path
from unittest.mock import AsyncMock

import asyncpg
import pytest
from conftest import DATA_DIR, database_url_for_tests, requires_db
from typer.testing import CliRunner

from oniel.db import migrate
from oniel.db.pool import connect

REGIONAL = "0024_billetes_consecutivos"


@asynccontextmanager
async def anterior() -> AsyncGenerator[asyncpg.Connection]:
    dsn = database_url_for_tests()
    assert dsn is not None
    async with connect(dsn) as conn:
        # Acotar el ensayo a tablas de esta conexión, incluso si hay otra
        # versión del esquema en la base de pruebas.
        await conn.execute("""
            SET search_path TO pg_temp;
            CREATE TEMP TABLE schema_migrations (version text PRIMARY KEY);
            CREATE TEMP TABLE service_dates (
                dataset_id text, train_service_id text, service_date date
            );
            CREATE UNIQUE INDEX service_dates_regional_idx
                ON service_dates (dataset_id, train_service_id, service_date)
                WHERE train_service_id IS NOT NULL;
            INSERT INTO service_dates VALUES ('edición', '00631', '2026-12-21');
            """)
        await conn.execute(
            "INSERT INTO schema_migrations SELECT unnest($1::text[])",
            [p.stem for p in migrate.list_migrations() if p.stem < REGIONAL],
        )
        yield conn


@requires_db
async def test_preparar_libera_el_bloqueo_y_conserva_los_billetes() -> None:
    async with anterior() as conn:
        limit = await conn.fetchval("SHOW lock_timeout")
        assert await migrate.prepare_for_import(conn) == [REGIONAL]
        assert not conn.is_in_transaction()
        assert await conn.fetchval("SHOW lock_timeout") == limit
        assert await conn.fetchval("SELECT seat_order FROM service_dates") == 1
        async with conn.transaction():
            assert not await conn.fetchval("""
                SELECT EXISTS (SELECT FROM pg_locks
                WHERE pid=pg_backend_pid() AND relation='service_dates'::regclass
                AND mode='AccessExclusiveLock')
                """)
            await conn.execute(
                "INSERT INTO service_dates VALUES ('edición','00631','2026-12-21',2)"
            )
            with pytest.raises(asyncpg.UniqueViolationError):
                async with conn.transaction():
                    await conn.execute(
                        "INSERT INTO service_dates VALUES ('edición','00631','2026-12-21',2)"
                    )
        assert await migrate.prepare_for_import(conn) == []
        assert await conn.fetchval("SELECT count(*) FROM service_dates") == 2


@requires_db
async def test_un_fallo_no_deja_media_migracion(monkeypatch: pytest.MonkeyPatch) -> None:
    async with anterior() as conn:
        original = migrate._apply

        async def cut(db: asyncpg.Connection, path: Path) -> None:
            await original(db, path)
            raise RuntimeError("interrupción de prueba")

        monkeypatch.setattr(migrate, "_apply", cut)
        with pytest.raises(RuntimeError, match="interrupción"):
            await migrate.prepare_for_import(conn)
        assert REGIONAL not in await migrate.applied_versions(conn)
        assert await conn.fetchval("SELECT to_regclass('service_dates_regional_idx') IS NOT NULL")
        assert not await conn.fetchval(
            "SELECT to_regclass('service_dates_regional_order_idx') IS NOT NULL"
        )
        assert not await conn.fetchval("""
            SELECT EXISTS (SELECT FROM pg_attribute WHERE attrelid='service_dates'::regclass
                AND attname='seat_order')
            """)
        assert await conn.fetchval("SELECT count(*) FROM service_dates") == 1


@requires_db
async def test_solo_prepara_la_transicion_de_0023_a_0024() -> None:
    async with anterior() as conn:
        async with conn.transaction():
            with pytest.raises(RuntimeError, match="independiente"):
                await migrate.prepare_for_import(conn)
        await conn.execute(
            "DELETE FROM schema_migrations WHERE version='0023_posiciones_por_tramo'"
        )
        assert await migrate.prepare_for_import(conn) == []
        assert REGIONAL not in await migrate.applied_versions(conn)
        await conn.execute("DROP TABLE pg_temp.schema_migrations")
        assert await migrate.prepare_for_import(conn) == []
        assert await conn.fetchval("SELECT to_regclass('schema_migrations') IS NULL")


def test_solo_el_arranque_prepara_el_indice(monkeypatch: pytest.MonkeyPatch) -> None:
    from oniel.cli import main as cli

    @asynccontextmanager
    async def simulated(dsn: str) -> AsyncGenerator[None]:
        yield None

    normal = AsyncMock(return_value=[])
    early = AsyncMock(return_value=[REGIONAL])
    monkeypatch.setattr(cli, "connect", simulated)
    monkeypatch.setattr(migrate, "migrate", normal)
    monkeypatch.setattr(migrate, "prepare_for_import", early)
    runner = CliRunner()
    result = runner.invoke(cli.app, ["db", "migrate", "--before-import"])
    assert result.exit_code == 0 and REGIONAL in result.output
    early.assert_awaited_once()
    normal.assert_not_awaited()
    assert runner.invoke(cli.app, ["db", "migrate"]).exit_code == 0
    normal.assert_awaited_once()
    early.assert_awaited_once()
    script = (DATA_DIR.parent / "docker-entrypoint.sh").read_text()
    assert script.index("oniel-data db migrate --before-import") < script.index(
        "oniel-data import all --if-changed --no-snapshot"
    )
