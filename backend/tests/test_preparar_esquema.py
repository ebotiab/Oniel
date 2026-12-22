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
CONSULTAS = [
    "0026_paradas_por_bloques",
    "0027_indice_paradas",
    "0028_indice_fechas",
    "0029_indice_pasos",
]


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
            CREATE INDEX service_dates_date_idx ON service_dates (service_date, dataset_id);
            CREATE TEMP TABLE service_stops (stop_id text);
            INSERT INTO service_stops VALUES ('60911'), ('60911'), ('60913');
            CREATE INDEX service_stops_stop_idx ON service_stops (stop_id);
            CREATE TEMP TABLE service_segment_passes (segment_id text);
            CREATE INDEX service_segment_passes_segment_idx
                ON service_segment_passes (segment_id);
            INSERT INTO service_segment_passes VALUES ('acceso'), ('acceso'), ('otro');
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
        assert await migrate.prepare_for_import(conn) == [REGIONAL, NUMERO, *CONSULTAS]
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
async def test_desde_0024_solo_cambia_la_definicion_del_indice_de_numero() -> None:
    async with anterior() as conn:
        await migrate._apply(conn, migrate.MIGRATIONS_DIR / f"{REGIONAL}.sql")
        await conn.execute("""
            INSERT INTO services
                SELECT 'otra', n::text, lpad((n % 100)::text, 5, '0')
                FROM generate_series(1, 20000) n
        """)
        before = await conn.fetch("SELECT * FROM services ORDER BY dataset_id, id")
        assert await migrate.prepare_for_import(conn) == [NUMERO, *CONSULTAS]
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


@requires_db
async def test_si_no_caben_los_dos_indices_se_conservan_los_trenes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async with anterior() as conn:
        original = migrate._apply
        await original(conn, migrate.MIGRATIONS_DIR / f"{REGIONAL}.sql")
        estados = []

        async def espacio_limitado(db: asyncpg.Connection, path: Path) -> None:
            if path.stem == NUMERO:
                existe = await db.fetchval(
                    "SELECT to_regclass('services_train_number_idx') IS NOT NULL"
                )
                estados.append(existe)
                if existe:
                    raise asyncpg.DiskFullError("no caben los dos índices")
                assert (
                    await db.fetchval("SELECT count(*) FROM services WHERE train_number='04475'")
                    == 2
                )
            await original(db, path)

        monkeypatch.setattr(migrate, "_apply", espacio_limitado)
        assert await migrate.prepare_for_import(conn) == [NUMERO, *CONSULTAS]
        assert estados == [True, False]
        assert await conn.fetchval("SELECT to_regclass('services_train_number_brin') IS NOT NULL")
        assert await conn.fetchval("SELECT count(*) FROM services WHERE train_number='04475'") == 2
        assert await migrate.prepare_for_import(conn) == []


@requires_db
async def test_una_interrupcion_tras_liberar_espacio_se_puede_reanudar(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async with anterior() as conn:
        await migrate._apply(conn, migrate.MIGRATIONS_DIR / f"{REGIONAL}.sql")
        with monkeypatch.context() as m:
            m.setattr(migrate, "_apply", AsyncMock(side_effect=asyncpg.DiskFullError()))
            with pytest.raises(asyncpg.DiskFullError):
                await migrate.prepare_for_import(conn)
        assert NUMERO not in await migrate.applied_versions(conn)
        assert await conn.fetchval("SELECT to_regclass('services_train_number_idx') IS NULL")
        assert await conn.fetchval("SELECT count(*) FROM services WHERE train_number='04475'") == 2
        with pytest.raises(asyncpg.UniqueViolationError):
            await conn.execute("INSERT INTO services VALUES ('edición','a','99999')")
        assert await migrate.prepare_for_import(conn) == [NUMERO, *CONSULTAS]


@requires_db
async def test_no_se_libera_un_indice_de_otra_columna_ni_uno_unico(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async with anterior() as conn:
        await migrate._apply(conn, migrate.MIGRATIONS_DIR / f"{REGIONAL}.sql")
        monkeypatch.setattr(migrate, "_apply", AsyncMock(side_effect=asyncpg.DiskFullError()))
        for ddl in (
            "CREATE INDEX services_train_number_idx ON services (dataset_id)",
            "CREATE UNIQUE INDEX services_train_number_idx ON services (id)",
        ):
            await conn.execute("DROP INDEX pg_temp.services_train_number_idx")
            await conn.execute(ddl)
            with pytest.raises(asyncpg.DiskFullError):
                await migrate.prepare_for_import(conn)
            assert await conn.fetchval(
                "SELECT to_regclass('services_train_number_idx') IS NOT NULL"
            )
        assert NUMERO not in await migrate.applied_versions(conn)


@requires_db
async def test_el_fallo_antes_de_la_0024_conserva_los_dos_indices(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async with anterior() as conn:
        monkeypatch.setattr(migrate, "_apply", AsyncMock(side_effect=asyncpg.DiskFullError()))
        with pytest.raises(asyncpg.DiskFullError):
            await migrate.prepare_for_import(conn)
        for name in ("services_train_number_idx", "service_dates_regional_idx"):
            assert await conn.fetchval("SELECT to_regclass($1) IS NOT NULL", name)
        assert not {REGIONAL, NUMERO} & await migrate.applied_versions(conn)


@requires_db
@pytest.mark.parametrize("fallo", CONSULTAS)
async def test_cada_paso_recupera_el_espacio_sin_perder_las_consultas(
    fallo: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    async with anterior() as conn:
        original = migrate._apply

        async def indices() -> list[str]:
            return [
                r["def"]
                for r in await conn.fetch("""
                    SELECT pg_get_indexdef(indexrelid) AS def FROM pg_index
                    WHERE indrelid IN ('service_stops'::regclass, 'service_dates'::regclass,
                                       'service_segment_passes'::regclass)
                      AND NOT indisunique ORDER BY indexrelid::regclass::text
                    """)
            ]

        async def interrumpir(db: asyncpg.Connection, path: Path) -> None:
            await original(db, path)
            if path.stem == fallo:
                raise RuntimeError("interrupción de prueba")

        antes = await indices()
        assert len(antes) == 3
        with monkeypatch.context() as m:
            m.setattr(migrate, "_apply", interrumpir)
            with pytest.raises(RuntimeError, match="interrupción"):
                await migrate.prepare_for_import(conn)
        pendientes = CONSULTAS[CONSULTAS.index(fallo) :]
        assert not set(pendientes) & await migrate.applied_versions(conn)
        assert len(await indices()) == 3
        assert await conn.fetchval("SELECT count(*) FROM service_stops WHERE stop_id='60911'") == 2
        assert await conn.fetchval("SELECT count(*) FROM service_dates WHERE seat_order=1") == 1
        assert (
            await conn.fetchval(
                "SELECT count(*) FROM service_segment_passes WHERE segment_id='acceso'"
            )
            == 2
        )
        assert await migrate.prepare_for_import(conn) == pendientes
        assert await indices() == antes
        assert await migrate.prepare_for_import(conn) == []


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
