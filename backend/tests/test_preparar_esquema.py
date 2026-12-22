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
NUMERO = "0025_indice_numero_tren"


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
            CREATE TEMP TABLE services (
                dataset_id text, id text, train_number text NOT NULL, PRIMARY KEY (dataset_id, id)
            );
            CREATE INDEX services_train_number_idx ON services (train_number);
            INSERT INTO services VALUES ('edición','a','04475'),('edición','b','04475');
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
        assert await migrate.prepare_for_import(conn) == [REGIONAL, NUMERO]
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
async def test_no_prepara_esquemas_incompletos() -> None:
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


@requires_db
async def test_desde_0024_solo_cambia_el_indice_de_numero() -> None:
    async with anterior() as conn:
        await migrate._apply(conn, migrate.MIGRATIONS_DIR / f"{REGIONAL}.sql")
        await conn.execute("""
            INSERT INTO services
                SELECT 'otra', n::text, lpad((n % 100)::text, 5, '0')
                FROM generate_series(1, 20000) n
        """)
        before = await conn.fetch("SELECT * FROM services ORDER BY dataset_id, id")
        assert await migrate.prepare_for_import(conn) == [NUMERO]
        assert not conn.is_in_transaction()
        assert await conn.fetchval("SELECT to_regclass('services_train_number_idx') IS NULL")
        assert (
            await conn.fetchval("""
            SELECT am.amname FROM pg_class c JOIN pg_am am ON am.oid = c.relam
            WHERE c.oid = 'services_train_number_brin'::regclass
        """)
            == "brin"
        )
        assert await conn.fetch("SELECT * FROM services ORDER BY dataset_id, id") == before
        # Ejercitar la comprobación de igualdad, incluso con dos ofertas del
        # mismo número y con números posteriores a la construcción del índice.
        await conn.execute("INSERT INTO services VALUES ('tercera','c','04475')")
        async with conn.transaction():
            await conn.execute("SET LOCAL enable_seqscan = off")
            query = "SELECT id FROM services WHERE train_number=$1"
            plan = await conn.fetch("EXPLAIN " + query, "04475")
            assert any("services_train_number_brin" in r[0] for r in plan)
            assert sorted(r[0] for r in await conn.fetch(query, "04475")) == ["a", "b", "c"]
            assert not await conn.fetch(query, "99999")
            assert (
                await conn.fetchval("SELECT count(*) FROM services WHERE train_number='00003'")
                == 200
            )
        assert await migrate.prepare_for_import(conn) == []
        with pytest.raises(asyncpg.UniqueViolationError):
            await conn.execute("INSERT INTO services VALUES ('tercera','c','00001')")
        assert await conn.fetchval("SELECT seat_order FROM service_dates") == 1


@requires_db
async def test_un_fallo_en_el_segundo_indice_revierte_los_dos_cambios(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async with anterior() as conn:
        original = migrate._apply

        async def cortar(db: asyncpg.Connection, path: Path) -> None:
            await original(db, path)
            if path.stem == NUMERO:
                raise RuntimeError("interrupción de prueba")

        monkeypatch.setattr(migrate, "_apply", cortar)
        with pytest.raises(RuntimeError, match="interrupción"):
            await migrate.prepare_for_import(conn)
        assert not {REGIONAL, NUMERO} & await migrate.applied_versions(conn)
        for previous in ("service_dates_regional_idx", "services_train_number_idx"):
            assert await conn.fetchval("SELECT to_regclass($1) IS NOT NULL", previous)
        for new in ("service_dates_regional_order_idx", "services_train_number_brin"):
            assert await conn.fetchval("SELECT to_regclass($1) IS NULL", new)
        assert await conn.fetchval("SELECT count(*) FROM services WHERE train_number='04475'") == 2


@requires_db
async def test_una_version_fuera_de_secuencia_no_se_adelanta() -> None:
    async with anterior() as conn:
        await conn.execute("INSERT INTO schema_migrations VALUES ($1)", NUMERO)
        assert await migrate.prepare_for_import(conn) == []
        assert REGIONAL not in await migrate.applied_versions(conn)
        assert await conn.fetchval("SELECT to_regclass('services_train_number_idx') IS NOT NULL")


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
