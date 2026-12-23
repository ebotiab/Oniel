"""Huella de la importación: `import all --if-changed` se salta el trabajo si ni los datos ni el código cambiaron.

Y lo que tarda: escribe en la base por lotes y el arranque de producción no exporta la instantánea.
"""

from __future__ import annotations

from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from conftest import (
    DATA_DIR,
    FEED,
    SOURCES,
    SPECS,
    count_round_trips,
    database_url_for_tests,
    requires_db,
)
from logfire.testing import CaptureLogfire
from typer.testing import CliRunner

from oniel.importing import import_fingerprint, import_summary, run_import_all


def _tree(root: Path) -> tuple[Path, Path]:
    data = root / "data"
    src = root / "src"
    (data / "curated").mkdir(parents=True)
    (data / "curated" / "linea.json").write_text('{"id": "linea"}', encoding="utf-8")
    src.mkdir()
    (src / "importer.py").write_text("print('v1')\n", encoding="utf-8")
    return data, src


def test_render_commit_is_the_fingerprint(tmp_path: Path) -> None:
    data, src = _tree(tmp_path)
    assert import_fingerprint(data, src, env={"RENDER_GIT_COMMIT": "abc123"}) == "git:abc123"


def test_file_fingerprint_is_stable_and_tracks_data_and_code(tmp_path: Path) -> None:
    data, src = _tree(tmp_path)
    first = import_fingerprint(data, src, env={})
    assert first.startswith("files:")
    assert import_fingerprint(data, src, env={}) == first

    (data / "curated" / "linea.json").write_text('{"id": "linea", "v": 2}', encoding="utf-8")
    after_data = import_fingerprint(data, src, env={})
    assert after_data != first

    (src / "importer.py").write_text("print('v2')\n", encoding="utf-8")
    assert import_fingerprint(data, src, env={}) != after_data


def test_file_fingerprint_ignores_bytecode(tmp_path: Path) -> None:
    data, src = _tree(tmp_path)
    before = import_fingerprint(data, src, env={})
    cache = src / "__pycache__"
    cache.mkdir()
    (cache / "importer.cpython-313.pyc").write_bytes(b"\x00\x01")
    assert import_fingerprint(data, src, env={}) == before


@requires_db
@pytest.mark.asyncio
async def test_import_all_skips_when_nothing_changed(capfire: CaptureLogfire) -> None:
    from oniel.db.migrate import drop_everything
    from oniel.db.pool import connect
    from oniel.gtfs.history import read_stats, record_import
    from oniel.gtfs.importer import load_gtfs_network
    from oniel.network.adif import release_sections
    from oniel.network.spec import load_feeds

    # La misma edición y los mismos ajustes que en la importación real. Sin ellos
    # los autobuses de Teruel entrarían como trenes al conectar la línea 610.
    feed = next(f for f in load_feeds(SOURCES) if DATA_DIR / f.file == FEED)

    dsn = database_url_for_tests()
    assert dsn is not None
    async with connect(dsn) as conn:

        async def run(if_changed: bool) -> dict[str, Any]:
            return await run_import_all(
                conn,
                specs=SPECS,
                sources=SOURCES,
                feeds=[feed],
                data_dir=DATA_DIR,
                snapshot_dir=None,
                if_changed=if_changed,
            )

        await drop_everything(conn)
        # base vacía: aunque se pida saltar, hay que importar
        # La red comparte la lectura del original. Se suelta antes de empezar
        # los horarios para que ambos picos de memoria no se solapen.
        orden = MagicMock()
        with (
            count_round_trips() as initial,
            patch("oniel.network.adif.release_sections", wraps=release_sections) as liberar,
            patch("oniel.gtfs.importer.load_gtfs_network", wraps=load_gtfs_network) as horarios,
        ):
            orden.attach_mock(liberar, "liberar")
            orden.attach_mock(horarios, "horarios")
            first = await run(if_changed=True)
        assert [c[0] for c in orden.mock_calls] == ["liberar", "horarios"]
        # Una copia por tabla con datos, incluidas las segundas pasadas.
        assert initial["copy_records_to_table"] == 5
        assert first["skipped"] is False
        # los 409, los de las cuatro líneas de Extremadura que no estaban en otra; los 114 del
        # final, los de la línea de Barcelona a Figueres: los Avant de Barcelona a Figueres y los
        # AVE de Barcelona a Lyon
        expected = (
            311  # el 8 de noviembre se descartan seis billetes de enlace a Algeciras
            + 312  # los trenes de la convencional tras aplicar los transbordos de Almuradiel
            - 22
            + 22  # los regionales de Manzanares que añaden viajes
            - 12  # las plazas de los trenes de Madrid a Huércal-Viator
            + 15
            + 37
            + 555
            + 8
            + 13
            + 465
            + 92
            + 175  # sin los seis autobuses entre València y Sagunt
            + 661
            + 409
            + 66
            + 33
            + 77
            + 293
            + 168  # Cádiz, incluidos los trenes que no paran en Córdoba
            + 114
            + 115  # los Avant de Toledo que no estaban en la línea de Valencia
            + 117  # los regionales de Barcelona a Girona y Portbou
            + 63  # los regionales de la costa de Tarragona que no estaban en otra línea
            + 307  # de València a Alicante, sin las 119 variantes de la C2 con bus a Alcoi
            + 475  # los de la línea de Madrid a Valladolid por Ávila que no estaban en otra
            + 20  # los regionales de Valladolid a Santander, que no estaban en otra
            + 61  # regionales del Ebro y Navarra sin el plan alternativo del Jalón
            + 4  # los Intercity de Miranda de Ebro a Bilbao
            + 42  # los regionales de Huelva que no se cuentan en otras líneas
            + 6  # los Intercity de Vitoria a San Sebastián que añade Vitoria–Irún
            + 56  # viajes de Proximidad de Cartagena, sin los autobuses de Albacete
            + 19  # regresos de Cerbère a Portbou
            + 10  # los trenes que empiezan o acaban en Cercedilla
            + 54  # viajes nuevos en el túnel de Zaragoza y la línea de Caspe
            + 48  # Valladolid – Venta de Baños y los dos accesos de Palencia
            + 4  # 18214 y 18215
            + 14  # regionales por Quintana y 37188
            + 28  # viajes nuevos por Monforte de Lemos
            + 22  # regionales por Betanzos
            + 8  # entre Ferrol y Ribadeo
            + 10  # seis a Llanes y cuatro hasta Santander o en sentido inverso
            + 8  # seis de Santander y dos de León en la 780
            + 1  # de Ourense a Guillarei
            + 6  # cuatro regionales de O Carballiño y dos de Santiago por Lalín
            + 4  # variantes de los dos trenes de Cáceres a Valencia de Alcántara
            + 16  # regionales cortos de Zafra
            + 15  # variantes de los regionales del Guadalquivir que no estaban en otras líneas
            + 4  # variantes que separan los días de transbordo por Haro del resto del calendario
            + 6  # días sueltos de seis trenes de Asturias que fueron por la otra vía
            + 1  # el 38015 desde el 13 de diciembre sin un 13015 equivalente en esta edición
        )
        assert first["gtfs"][0]["trips_imported"] == expected
        # misma huella: se salta sin tocar la base
        with (
            patch("oniel.gtfs.importer.analyze_passes") as analyze,
            patch("oniel.network.importer.import_catalogs") as catalogs,
        ):
            second = await run(if_changed=True)
            analyze.assert_not_awaited()
            catalogs.assert_not_awaited()
        assert second["skipped"] is True
        assert second["fingerprint"] == first["fingerprint"]
        assert await conn.fetchval("SELECT count(*) FROM import_runs") == 1
        # Una recarga idéntica no debe reescribir los pasos ni los horarios.
        # xmin cambia al sustituir o actualizar una fila, incluso con los mismos valores.
        versions = (
            " UNION ALL ".join(
                f"SELECT '{table}', xmin::text, count(*) FROM {table} GROUP BY xmin::text"
                for table in (
                    "lines",
                    "line_nodes",
                    "segments",
                    "segment_attributes",
                    "sources",
                    "services",
                    "service_dates",
                    "service_stops",
                    "service_segment_passes",
                    "later_segment_passes",
                )
            )
            + " ORDER BY 1, 2"
        )
        before = await conn.fetch(versions)
        assert len(before) >= 10
        # sin --if-changed siempre se importa
        with count_round_trips() as round_trips:
            third = await run(if_changed=False)
        assert third["skipped"] is False
        assert await conn.fetchval("SELECT count(*) FROM import_runs") == 2
        records = await conn.fetch("SELECT id, stats FROM import_runs ORDER BY id")
        original, rerun = records
        assert original["stats"] == first["gtfs"][0]
        assert rerun["stats"]["base_run"] == original["id"]
        assert "lines" not in rerun["stats"]
        assert await read_stats(conn, original["id"]) == first["gtfs"][0]
        assert await read_stats(conn, rerun["id"]) == third["gtfs"][0]
        another: int | None = None
        # Ni siquiera la tercera escritura encadena referencias. Si después
        # falla el lote, su entrada tampoco pasa al historial.
        with pytest.raises(RuntimeError, match="deshacer la prueba"):
            async with conn.transaction():
                stats = third["gtfs"][0]
                another = await record_import(conn, feed.source_id, stats["feed_version"], stats)
                encoded = await conn.fetchval("SELECT stats FROM import_runs WHERE id=$1", another)
                assert encoded is not None
                assert encoded["base_run"] == original["id"]
                assert await read_stats(conn, another) == stats
                raise RuntimeError("deshacer la prueba")
        assert await conn.fetchval("SELECT count(*) FROM import_runs") == 2
        assert another is not None
        with pytest.raises(ValueError, match="importación correcta"):
            await read_stats(conn, another)
        # Se recalculan las cinco tablas. Cuando coincide cada fila, tampoco
        # hace falta copiar nada para compararlas. El límite de viajes a la
        # base sigue cubriendo la red y los horarios en conjunto.
        assert round_trips["copy_records_to_table"] == 0
        assert await conn.fetch(versions) == before
        # Las 17 variantes entre Madrid y Castelló invierten la marcha en Joaquín Sorolla.
        # Las 17 de Toledo a Albacete recorren dos tramos dos veces para parar en Atocha.
        # Los 14 regionales de Canfranc entran y salen por el acceso de Huesca.
        # Otros 14 repiten los dos tramos entre la aguja de Villalobón y Palencia.
        # En León regresan por Estadio Municipal 30 viajes y por la 130 tres del 12602.
        # Veinte viajes de la 804 entran y salen por el acceso de Betanzos-Infesta.
        assert (
            await conn.fetchval("SELECT count(*) FROM later_segment_passes")
            == 244
            + 4 * 2
            + 17
            + 17 * 2
            + 14
            + 14 * 2
            + 30
            + 3 * 3
            + 20
            + 4  # la segunda pasada en Trubia
            + 52  # segunda pasada por el acceso de Murcia de los trenes entre Elx y Cartagena
            + 7 * 2  # en Miranda invierten siete variantes por sentido, sin las que acaban allí
            + 89  # entrada y salida de Alacant Terminal por el mismo acceso ibérico
        )
        alicante = await conn.fetch(
            "SELECT left(service_id, 5), count(*), min(ordinal), max(ordinal) "
            "FROM later_segment_passes WHERE segment_id = $1 GROUP BY 1 ORDER BY 1",
            "valencia-xativa-alicante:aguja-alicante-iberica:alicante-terminal",
        )
        assert [tuple(row) for row in alicante] == [
            ("01460", 5, 2, 2),
            ("01463", 5, 2, 2),
            ("14123", 34, 2, 2),
            ("14202", 16, 2, 2),
            ("35604", 13, 2, 2),
            ("35623", 16, 2, 2),
        ]
        assert sum(round_trips.values()) < 40 * len(SPECS)
        # y guardan lo mismo: los trenes, con sus días, sus paradas y sus pasos por tramo
        trips = first["gtfs"][0]["trips_imported"]
        assert await conn.fetchval("SELECT count(*) FROM services") == trips
        for table in ("service_dates", "service_stops", "service_segment_passes"):
            assert (
                await conn.fetchval(f"SELECT count(DISTINCT service_id) FROM {table}") == trips
            ), table

    # un tramo por importación, con su resultado y sus recuentos; las consultas cuelgan de él
    runs = [
        s["attributes"]
        for s in capfire.exporter.exported_spans_as_dict()
        if s["name"] == "import all"
    ]
    assert [r["outcome"] for r in runs] == ["completed", "skipped", "completed"]
    assert runs[0]["trips_imported"] == expected
    assert runs[0]["lines"] == len(SPECS) and runs[0]["snapshot_exported"] is False
    assert "trips_imported" not in runs[1]


def test_import_summary_counts_what_was_loaded() -> None:
    skipped = import_summary({"skipped": True, "fingerprint": "git:abc", "migrations": []})
    assert skipped == {"outcome": "skipped", "fingerprint": "git:abc", "migrations": 0}
    done = import_summary(
        {
            "skipped": False,
            "fingerprint": "git:abc",
            "migrations": ["0008"],
            "network": [{}, {}, {}],
            "gtfs": [{"trips_imported": 814}, {"trips_imported": 12}],
            "datasets_removed": ["viejo"],
            "snapshot": {"segments": 60},
        }
    )
    assert done["outcome"] == "completed"
    assert (done["lines"], done["feeds"], done["trips_imported"]) == (3, 2, 826)
    assert done["datasets_removed"] == 1 and done["snapshot_exported"] is True


@pytest.mark.asyncio
async def test_failed_import_leaves_a_failed_span(
    capfire: CaptureLogfire, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    async def boom(*args: Any, **kwargs: Any) -> dict[str, Any]:
        raise RuntimeError("fichero de horarios ilegible")

    monkeypatch.setattr("oniel.importing._import_all", boom)
    conn = MagicMock()
    conn.execute = AsyncMock()
    with pytest.raises(RuntimeError):
        await run_import_all(
            conn,
            specs=[],
            sources=tmp_path / "sources.json",
            feeds=[],
            data_dir=tmp_path,
            snapshot_dir=None,
        )
    conn.transaction.return_value.__aexit__.assert_awaited_once()
    assert conn.transaction.return_value.__aexit__.await_args.args[0] is RuntimeError
    spans = capfire.exporter.exported_spans_as_dict()
    assert [s["name"] for s in spans] == ["import all started", "import all"]
    failed = spans[1]
    assert failed["attributes"]["outcome"] == "failed"
    assert failed["events"][0]["attributes"]["exception.type"] == "RuntimeError"


@pytest.mark.parametrize(
    ("args", "exports"), [([], True), (["--no-snapshot"], False), (["--if-changed"], True)]
)
def test_import_all_exports_the_snapshot_unless_told_not_to(
    monkeypatch: pytest.MonkeyPatch, args: list[str], exports: bool
) -> None:
    import oniel.cli.main as cli
    import oniel.importing as importing

    seen: dict[str, Any] = {}

    @asynccontextmanager
    async def no_database(dsn: str) -> AsyncGenerator[None]:
        yield None

    async def fake_import(conn: Any, **kwargs: Any) -> dict[str, Any]:
        seen.update(kwargs)
        return {"skipped": True}

    monkeypatch.setattr(cli, "connect", no_database)
    monkeypatch.setattr(importing, "run_import_all", fake_import)
    result = CliRunner().invoke(cli.app, ["import", "all", *args])
    assert result.exit_code == 0, result.output
    assert seen["snapshot_dir"] == (cli.SNAPSHOT_DEFAULT if exports else None)
    assert seen["if_changed"] is ("--if-changed" in args)


def test_production_start_does_not_export_the_snapshot() -> None:
    # La instantánea la sirve Vercel desde el repositorio; en el contenedor de la API no la lee
    # nadie, y exportarla era un tercio de la importación al arrancar (docs/despliegue.md).
    entrypoint = (DATA_DIR.parent / "docker-entrypoint.sh").read_text(encoding="utf-8")
    assert "oniel-data import all --if-changed --no-snapshot\n" in entrypoint
