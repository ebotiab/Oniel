"""Una carga fallida o simultánea conserva la correspondencia entre los datos y su huella."""

from __future__ import annotations

import asyncio
import hashlib
import json
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any
from unittest.mock import patch
from uuid import uuid4

import asyncpg
import pytest
import pytest_asyncio
from conftest import (
    CONV_SPEC,
    DATA_DIR,
    MADRID_AVILA_VALLADOLID_SPEC,
    SOURCES,
    SPEC,
    database_url_for_tests,
    requires_db,
)

from oniel.db.pool import connect
from oniel.importing import last_import_fingerprint, run_import_all
from oniel.network import importer
from oniel.network.annotations import import_annotations
from oniel.network.spec import load_zones

pytestmark = requires_db


@pytest_asyncio.fixture
async def connections() -> AsyncIterator[tuple[asyncpg.Connection, asyncpg.Connection]]:
    dsn = database_url_for_tests()
    assert dsn is not None
    schema = f"importacion_{uuid4().hex}"
    async with connect(dsn) as writer, connect(dsn) as reader:
        await writer.execute(f"CREATE SCHEMA {schema}")
        try:
            for conn in (writer, reader):
                await conn.execute(f"SET search_path TO {schema}")
            yield writer, reader
        finally:
            await writer.execute(f"DROP SCHEMA {schema} CASCADE")


async def _run(
    conn: asyncpg.Connection, specs: list[Path], snapshot: Path | None = None
) -> dict[str, Any]:
    return await run_import_all(
        conn,
        specs=specs,
        sources=SOURCES,
        feeds=[],
        data_dir=DATA_DIR,
        snapshot_dir=snapshot,
        if_changed=True,
    )


@pytest.mark.parametrize("stage", ["segunda línea", "instantánea"])
async def test_un_fallo_conserva_la_version_anterior_y_permite_reintentar(
    connections: tuple[asyncpg.Connection, asyncpg.Connection],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    stage: str,
) -> None:
    writer, reader = connections
    line = json.loads(SPEC.read_text(encoding="utf-8"))
    line_id = line["line"]["id"]
    old_name = line["line"]["name"]
    by_id = "SELECT name FROM lines WHERE id = $1"
    version = "SELECT version FROM data_version"
    monkeypatch.setenv("RENDER_GIT_COMMIT", "anterior")
    assert not (await _run(writer, [SPEC]))["skipped"]
    old_version = await reader.fetchval(version)
    assert isinstance(old_version, int)

    changed = tmp_path / SPEC.name
    line["line"]["name"] = "Nombre modificado"
    changed.write_text(json.dumps(line), encoding="utf-8")
    monkeypatch.setenv("RENDER_GIT_COMMIT", "nueva")
    if stage == "segunda línea":
        with pytest.raises(FileNotFoundError):
            await _run(writer, [changed, tmp_path / "ausente.json"])
    else:
        # Un fichero impide crear el directorio de salida de la instantánea.
        output = tmp_path / "salida"
        output.touch()
        with pytest.raises(FileExistsError):
            await _run(writer, [changed], output)

    monkeypatch.setenv("RENDER_GIT_COMMIT", "anterior")
    assert (await _run(writer, [SPEC]))["skipped"]
    assert await reader.fetchval(by_id, line_id) == old_name
    assert await reader.fetchval(version) == old_version
    assert await last_import_fingerprint(reader) == "git:anterior"

    monkeypatch.setenv("RENDER_GIT_COMMIT", "nueva")
    assert not (await _run(writer, [changed]))["skipped"]
    assert await reader.fetchval(by_id, line_id) == "Nombre modificado"
    assert await reader.fetchval(version) == old_version + 1
    assert await last_import_fingerprint(reader) == "git:nueva"


async def test_dos_arranques_en_una_base_vacia_solo_importan_una_vez(
    connections: tuple[asyncpg.Connection, asyncpg.Connection],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    writer, reader = connections
    monkeypatch.setenv("RENDER_GIT_COMMIT", "compartida")
    async with asyncio.timeout(30):
        results = await asyncio.gather(_run(writer, [SPEC]), _run(reader, [SPEC]))
    assert sorted(result["skipped"] for result in results) == [False, True]
    assert await writer.fetchval("SELECT version FROM data_version") == 1
    assert await last_import_fingerprint(reader) == "git:compartida"


async def test_los_catalogos_se_cargan_una_vez_y_se_renuevan_en_cada_importacion(
    connections: tuple[asyncpg.Connection, asyncpg.Connection], tmp_path: Path
) -> None:
    writer, reader = connections
    original = tmp_path / "original"
    sources = tmp_path / "sources.json"
    registry = json.loads(SOURCES.read_text(encoding="utf-8"))
    registry["sources"].append(
        {"id": "prueba", "name": "Prueba", "publisher": "Oniel", "file": str(original)}
    )
    sources.write_text(json.dumps(registry), encoding="utf-8")
    annotations = tmp_path / "anotaciones.json"
    annotations.write_text('{"annotations": []}', encoding="utf-8")

    for data in (b"primera", b"segunda"):
        original.write_bytes(data)
        with (
            patch.object(importer, "_sha256", wraps=importer._sha256) as checksum,
            patch.object(importer, "upsert_zones", wraps=importer.upsert_zones) as zones,
        ):
            await run_import_all(
                writer,
                specs=[SPEC, CONV_SPEC],
                sources=sources,
                feeds=[],
                annotations=annotations,
                data_dir=DATA_DIR,
                snapshot_dir=None,
            )
        assert sum(call.args[0] == original for call in checksum.call_args_list) == 1
        zones.assert_awaited_once()
        value = await reader.fetchval("SELECT checksum_sha256 FROM sources WHERE id = 'prueba'")
        assert value == hashlib.sha256(data).hexdigest()


async def test_la_segunda_linea_tambien_comprueba_su_zona(
    connections: tuple[asyncpg.Connection, asyncpg.Connection], tmp_path: Path
) -> None:
    writer, _ = connections
    changed = tmp_path / CONV_SPEC.name
    line = json.loads(CONV_SPEC.read_text(encoding="utf-8"))
    line["line"]["zone"] = "zona-desconocida"
    changed.write_text(json.dumps(line), encoding="utf-8")
    with pytest.raises(ValueError, match="declara la zona zona-desconocida"):
        await _run(writer, [SPEC, changed])


async def test_una_referencia_deja_de_ser_parada_solo_al_actualizar_toda_la_red(
    connections: tuple[asyncpg.Connection, asyncpg.Connection],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    writer, reader = connections
    acceso = DATA_DIR / "curated" / "enlace-principe-pio-pinar.json"
    linea = MADRID_AVILA_VALLADOLID_SPEC
    anterior = json.loads(acceso.read_text(encoding="utf-8"))
    referencias = {"10007": "majadahonda", "10010": "el-barrial-centro-comercial-pozuelo"}
    for code, node in referencias.items():
        anterior["stop_mappings"][code] = {"node": node}
        next(n for n in anterior["nodes"] if n["id"] == node)["kind"] = "estacion"
    old = tmp_path / acceso.name
    old.write_text(json.dumps(anterior), encoding="utf-8")
    codes = "SELECT stop_id, node_id, exit_node_ids FROM stop_mappings ORDER BY stop_id"
    monkeypatch.setenv("RENDER_GIT_COMMIT", "antes")
    await _run(writer, [linea, old])
    original = await reader.fetch(codes)
    assert {
        r["stop_id"]: r["node_id"] for r in original if r["stop_id"] in referencias
    } == referencias

    # Una sola ficha no puede retirar las paradas de la otra, ni degradar una estación a salida.
    monkeypatch.setenv("RENDER_GIT_COMMIT", "parcial")
    await _run(writer, [acceso])
    assert await reader.fetch(codes) == original
    monkeypatch.setenv("RENDER_GIT_COMMIT", "completa")
    fallo = tmp_path / "instantanea"
    fallo.touch()
    with pytest.raises(FileExistsError):
        await _run(writer, [linea, acceso], fallo)
    assert await reader.fetch(codes) == original

    await _run(writer, [linea, acceso])
    final = await reader.fetch(codes)
    assert final == [r for r in original if r["stop_id"] not in referencias]
    assert (
        await reader.fetchval(
            "SELECT count(*) FROM nodes WHERE id=ANY($1::text[])", list(referencias.values())
        )
        == 2
    )
    assert (await _run(writer, [linea, acceso]))["skipped"]
    monkeypatch.setenv("RENDER_GIT_COMMIT", "otra")
    await _run(writer, [acceso, linea])
    assert await reader.fetch(codes) == final
    assert (
        await reader.fetchval("SELECT node_id FROM stop_mappings WHERE stop_id='10200'")
        == "villalba-de-guadarrama"
    )


async def test_una_parada_puede_pasar_a_ser_solo_una_salida(
    connections: tuple[asyncpg.Connection, asyncpg.Connection],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    writer, reader = connections
    ficha = json.loads(SPEC.read_text(encoding="utf-8"))
    ficha["stop_mappings"]["PRUEBA"] = {"node": "ciudad-real"}
    path = tmp_path / SPEC.name
    path.write_text(json.dumps(ficha), encoding="utf-8")
    monkeypatch.setenv("RENDER_GIT_COMMIT", "origen")
    await _run(writer, [path])
    await writer.execute(
        "UPDATE stop_mappings SET stop_name='Nombre del fichero' WHERE stop_id='PRUEBA'"
    )
    ficha["stop_mappings"]["PRUEBA"] = {"exits": ["puertollano"]}
    path.write_text(json.dumps(ficha), encoding="utf-8")
    monkeypatch.setenv("RENDER_GIT_COMMIT", "destino")
    await _run(writer, [path])
    row = await reader.fetchrow(
        "SELECT node_id, exit_node_ids, stop_name FROM stop_mappings WHERE stop_id='PRUEBA'"
    )
    assert row is not None
    assert tuple(row) == (None, ["puertollano"], "Nombre del fichero")


async def test_operadores_y_zonas_solo_se_reescriben_si_cambian(
    connections: tuple[asyncpg.Connection, asyncpg.Connection],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    writer, reader = connections

    async def huellas() -> dict[tuple[str, str], str]:
        rows = await reader.fetch(
            """
            SELECT 'zona' AS clase, id, xmin::text AS version FROM zones
            UNION ALL SELECT 'operador', id, xmin::text FROM operators
            UNION ALL SELECT line_id, operator_id, xmin::text FROM line_operators
            """
        )
        return {(r["clase"], r["id"]): r["version"] for r in rows}

    monkeypatch.setenv("RENDER_GIT_COMMIT", "primera")
    await _run(writer, [SPEC, CONV_SPEC])
    antes = await huellas()
    monkeypatch.setenv("RENDER_GIT_COMMIT", "segunda")
    assert not (await _run(writer, [SPEC, CONV_SPEC])).get("skipped")
    assert await huellas() == antes

    original = json.loads(SPEC.read_text(encoding="utf-8"))
    linea = original["line"]["id"]
    operadores = original["operators"]
    iryo = next(op for op in operadores if op["id"] == "iryo")
    ouigo = next(op for op in operadores if op["id"] == "ouigo")
    assert (linea, "iryo") in antes
    assert (linea, "ouigo") in antes
    assert (linea, "adif") not in antes
    operadores.remove(iryo)
    ouigo["name"] = "Prueba de actualización"
    nueva = tmp_path / SPEC.name

    async def cargar() -> None:
        nueva.write_text(json.dumps(original), encoding="utf-8")
        await importer.import_network(writer, nueva, SOURCES, DATA_DIR, refresh_services=True)

    await cargar()
    despues = await huellas()
    assert antes.keys() - despues.keys() == {(linea, "iryo")}
    assert {k for k, valor in despues.items() if antes[k] != valor} == {("operador", "ouigo")}
    assert await reader.fetchval("SELECT name FROM operators WHERE id='ouigo'") == ouigo["name"]

    # El error de una ficha con un operador repetido revierte también el cambio de nombre.
    ouigo["name"] = "Este cambio debe revertirse"
    operadores.append(ouigo)
    with pytest.raises(asyncpg.UniqueViolationError):
        await cargar()
    assert await huellas() == despues
    await importer.import_network(writer, SPEC, SOURCES, DATA_DIR, refresh_services=True)
    repuestas = await huellas()
    assert antes.keys() == repuestas.keys()
    assert {k for k in antes if antes[k] != repuestas[k]} == {
        (linea, "iryo"),
        ("operador", "ouigo"),
    }

    zona = load_zones(DATA_DIR / importer.ZONES_FILE)[0]
    assert ("zona", zona.id) in antes
    cambio = zona.model_copy(update={"cities": [*zona.cities, "Ciudad de prueba"]})
    assert await importer.upsert_zones(writer, [cambio]) == 1
    final = await huellas()
    assert {k for k in repuestas if repuestas[k] != final[k]} == {("zona", zona.id)}
    assert await reader.fetchval("SELECT cities FROM zones WHERE id=$1", zona.id) == cambio.cities


async def test_anotaciones_sin_cambios_conservan_la_fila_y_los_hitos(
    connections: tuple[asyncpg.Connection, asyncpg.Connection], tmp_path: Path
) -> None:
    writer, reader = connections
    await _run(writer, [SPEC])
    path = tmp_path / "avisos.json"
    original = json.loads((DATA_DIR / "curated/anotaciones.json").read_text(encoding="utf-8"))
    a, b = [v for v in original["annotations"] if v.get("line_id") == "lav-madrid-sevilla"]
    hito = {"date": a["start_date"], "text": "Inicio del corte.", "source_id": a["source_ids"][0]}
    a["milestones"] = [hito]

    async def cargar(*avisos: dict[str, Any]) -> dict[str, str]:
        path.write_text(json.dumps({"annotations": avisos}), encoding="utf-8")
        resultado = await import_annotations(writer, path, SOURCES, DATA_DIR)
        assert resultado["ids"] == [x["id"] for x in avisos]
        return {
            r["id"]: r["version"]
            for r in await reader.fetch("SELECT id, xmin::text AS version FROM annotations")
        }

    antes = await cargar(a, b)
    assert len(antes) == 2
    assert await cargar(b, a) == antes
    hito["text"] = "Aviso revisado."
    despues = await cargar(a, b)
    assert antes[a["id"]] != despues[a["id"]]
    assert antes[b["id"]] == despues[b["id"]]
    assert await reader.fetchval("SELECT milestones FROM annotations WHERE id=$1", a["id"]) == [
        hito
    ]
    with pytest.raises(ValueError, match="repetidos"):
        await cargar(a, a)
    with pytest.raises(ValueError, match="no encaja"):
        await cargar({**a, "from_node": "nodo-desconocido"})
    assert await cargar(a, b) == despues
    assert await cargar(a) == {a["id"]: despues[a["id"]]}
    assert await cargar() == {}


async def test_conexiones_conservan_titular_y_extremos_y_rechazan_duplicados(
    connections: tuple[asyncpg.Connection, asyncpg.Connection], tmp_path: Path
) -> None:
    writer, reader = connections
    await _run(writer, [SPEC, CONV_SPEC])
    a = {
        "id": "prueba-ida",
        "node_id": "cordoba",
        "name": "Prueba",
        "towards": "Madrid",
        "to_node_id": "madrid-puerta-de-atocha",
        "towards_back": "Córdoba",
        "sketch": [[-4.5, 38.9], [-3.689, 40.406]],
    }
    b = {"id": "prueba-enlace", "node_id": "cordoba", "name": "Enlace", "towards": "Norte"}

    async def cargar(base: Path, *enlaces: dict[str, Any]) -> dict[str, str]:
        path = tmp_path / base.name
        spec = json.loads(base.read_text(encoding="utf-8"))
        spec["connections"] = [*spec.get("connections", []), *enlaces]
        path.write_text(json.dumps(spec), encoding="utf-8")
        await importer.import_network(writer, path, SOURCES, DATA_DIR)
        return {
            r["id"]: r["version"]
            for r in await reader.fetch(
                "SELECT id, xmin::text AS version FROM connections WHERE id LIKE 'prueba-%'"
            )
        }

    antes = await cargar(SPEC, a, b)
    assert len(antes) == 2
    assert await cargar(SPEC, b, a) == antes
    assert await cargar(CONV_SPEC) == antes
    corregida = {**a, "towards_back": "Córdoba Central", "sketch": [[-4.3, 39.2], [-3.689, 40.406]]}
    despues = await cargar(SPEC, corregida, b)
    assert antes["prueba-ida"] != despues["prueba-ida"]
    assert antes["prueba-enlace"] == despues["prueba-enlace"]
    assert (
        await reader.fetchval("SELECT towards_back FROM connections WHERE id='prueba-ida'")
        == "Córdoba Central"
    )
    with pytest.raises(ValueError, match="ids de conexión repetidos"):
        await cargar(SPEC, a, a)
    assert await cargar(SPEC, corregida, b) == despues
    traspaso = await cargar(CONV_SPEC, b)
    assert traspaso["prueba-enlace"] != despues["prueba-enlace"]
    assert (
        await reader.fetchval("SELECT declared_by FROM connections WHERE id='prueba-enlace'")
        == json.loads(CONV_SPEC.read_text(encoding="utf-8"))["line"]["id"]
    )
    assert await cargar(SPEC) == {"prueba-enlace": traspaso["prueba-enlace"]}
    await writer.execute("UPDATE connections SET declared_by=NULL WHERE id='prueba-enlace'")
    assert await cargar(SPEC) == {}
