"""Conjuntos de datos fechados: cada fichero de horarios se guarda aparte y el visor lee el activo."""

from __future__ import annotations

import csv
import datetime as dt
import io
import json
import zipfile
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any
from unittest.mock import patch

import asyncpg
import pytest
import pytest_asyncio
from conftest import (
    DATA_DIR,
    FEED,
    FEED_DATASET_ID,
    FEED_OPERATOR_ID,
    FEED_SOURCE_ID,
    SOURCES,
    SPECS,
    database_url_for_tests,
    requires_db,
)

from oniel.gtfs.importer import file_sha256, retrieved_on_from_name
from oniel.network.spec import FeedSpec, load_feeds

#: Día de referencia del fichero del 8 de noviembre de 2026 (un viernes).
REFERENCE = dt.date(2026, 11, 13)
NEWER_ID = "renfe-gtfs-av-ld-md-2026-11-20"


def test_declared_feeds_exist_and_cite_registered_sources() -> None:
    feeds = load_feeds(SOURCES)
    assert feeds, "sources.json tiene que declarar al menos un fichero de horarios"
    assert [f.retrieved_on for f in feeds] == sorted(f.retrieved_on for f in feeds)
    for feed in feeds:
        path = DATA_DIR / feed.file
        assert path.is_file(), feed.file
        # la fecha de descarga es la del nombre del fichero
        assert retrieved_on_from_name(path) == feed.retrieved_on
    # el fichero fijo de las pruebas sigue declarado: es el primer conjunto del histórico
    assert FEED in [DATA_DIR / f.file for f in feeds]


def _sources_file(tmp_path: Path, feeds: list[dict[str, str]]) -> Path:
    path = tmp_path / "sources.json"
    source = {"id": "horarios", "name": "Horarios", "publisher": "Operador"}
    path.write_text(json.dumps({"feeds": feeds, "sources": [source]}), encoding="utf-8")
    return path


def test_feeds_are_sorted_from_oldest_to_newest(tmp_path: Path) -> None:
    def feed(day: str) -> dict[str, str]:
        return {
            "file": f"raw/horarios_{day}.zip",
            "source_id": "horarios",
            "operator_id": "operador",
            "retrieved_on": day,
        }

    feeds = load_feeds(_sources_file(tmp_path, [feed("2026-12-01"), feed("2026-11-08")]))
    assert [f.retrieved_on.isoformat() for f in feeds] == ["2026-11-08", "2026-12-01"]
    assert load_feeds(_sources_file(tmp_path, [])) == []


@pytest.mark.parametrize(
    ("feeds", "message"),
    [
        (
            [
                {
                    "file": "raw/a.zip",
                    "source_id": "otra",
                    "operator_id": "operador",
                    "retrieved_on": "2026-11-08",
                }
            ],
            "no está registrada",
        ),
        (
            [
                {
                    "file": "raw/a.zip",
                    "source_id": "horarios",
                    "operator_id": "operador",
                    "retrieved_on": "2026-11-08",
                }
            ]
            * 2,
            "repetidos",
        ),
        (
            [{"file": "raw/a.zip", "source_id": "horarios", "operator_id": "operador"}],
            "retrieved_on",
        ),
    ],
)
def test_feeds_that_do_not_hold_are_rejected(
    tmp_path: Path, feeds: list[dict[str, str]], message: str
) -> None:
    with pytest.raises(ValueError, match=message):
        load_feeds(_sources_file(tmp_path, feeds))


def test_retrieved_on_comes_from_the_file_name() -> None:
    assert retrieved_on_from_name(FEED) == dt.date(2026, 11, 8)
    assert retrieved_on_from_name(Path("google_transit.zip")) is None


def feed_without_trip(source: Path, target: Path, trip_id: str) -> None:
    """Copia un GTFS quitándole un viaje: un fichero distinto, con un servicio menos."""
    with zipfile.ZipFile(source) as src, zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as out:
        for info in src.infolist():
            data = src.read(info.filename)
            if info.filename == "trips.txt":
                lines = data.decode("utf-8-sig").splitlines(keepends=True)
                column = [c.strip() for c in next(csv.reader(io.StringIO(lines[0])))].index(
                    "trip_id"
                )
                kept = [lines[0]] + [
                    line
                    for line in lines[1:]
                    if next(csv.reader(io.StringIO(line)))[column].strip() != trip_id
                ]
                assert len(kept) == len(lines) - 1
                data = "".join(kept).encode("utf-8")
            out.writestr(info.filename, data)


in_db = pytest.mark.asyncio(loop_scope="module")


@pytest_asyncio.fixture(loop_scope="module", scope="module")
async def conn() -> AsyncIterator[asyncpg.Connection]:
    from oniel.db.migrate import drop_everything, migrate
    from oniel.db.pool import connect
    from oniel.network.importer import import_network

    dsn = database_url_for_tests()
    assert dsn is not None
    async with connect(dsn) as connection:
        await drop_everything(connection)
        await migrate(connection)
        for spec in SPECS:
            await import_network(connection, spec, SOURCES, DATA_DIR)
        yield connection


@pytest_asyncio.fixture(loop_scope="module", scope="module")
async def two_datasets(
    conn: asyncpg.Connection, tmp_path_factory: pytest.TempPathFactory
) -> dict[str, Any]:
    """El fichero fijo y, después, uno más reciente al que le falta un tren del día de referencia."""
    from oniel.gtfs.importer import import_gtfs
    from oniel.repo import services_repo

    # El segundo fichero reproduce exactamente el primero salvo el AVE retirado.
    # Se mantienen los mismos identificadores y cortes en las dos ediciones de la prueba.
    cambios = next(f.trip_changes for f in load_feeds(SOURCES) if DATA_DIR / f.file == FEED)
    first = await import_gtfs(
        conn,
        FEED,
        SPECS,
        source_id=FEED_SOURCE_ID,
        operator_id=FEED_OPERATOR_ID,
        trip_changes=cambios,
        data_dir=DATA_DIR,
    )
    segment_id = "lav-madrid-sevilla:ciudad-real:puertollano"
    before = await services_repo.daily_counts(conn, REFERENCE)
    removed = (await services_repo.passes_on_segment(conn, segment_id, REFERENCE))[0].service
    newer = tmp_path_factory.mktemp("gtfs") / "google_transit_av_ld_md_2026-11-20.zip"
    feed_without_trip(FEED, newer, removed.id)
    second = await import_gtfs(
        conn,
        newer,
        SPECS,
        source_id=FEED_SOURCE_ID,
        operator_id=FEED_OPERATOR_ID,
        trip_changes=cambios,
    )
    return {
        "first": first,
        "second": second,
        "before": before,
        "removed": removed,
        "segment_id": segment_id,
        "newer": newer,
    }


async def _count(conn: asyncpg.Connection, table: str, dataset_id: str) -> int:
    from oniel.db.pool import fetch_int

    return await fetch_int(conn, f"SELECT count(*) FROM {table} WHERE dataset_id = $1", dataset_id)


@requires_db
@in_db
async def test_a_new_file_keeps_the_previous_dataset(
    conn: asyncpg.Connection, two_datasets: dict[str, Any]
) -> None:
    first, second = two_datasets["first"], two_datasets["second"]
    assert first["dataset"] == {
        "id": FEED_DATASET_ID,
        "sha256": file_sha256(FEED),
        "retrieved_on": "2026-11-08",
        "reused": False,
    }
    assert second["dataset"]["id"] == NEWER_ID and second["dataset"]["reused"] is False
    rows = await conn.fetch("SELECT * FROM datasets ORDER BY retrieved_on")
    assert [r["id"] for r in rows] == [FEED_DATASET_ID, NEWER_ID]
    old, new = rows
    assert old["file"] == "raw/renfe/google_transit_av_ld_md_2026-11-08.zip"
    assert old["source_id"] == new["source_id"] == FEED_SOURCE_ID
    assert old["operator_id"] == new["operator_id"] == FEED_OPERATOR_ID
    assert (old["valid_from"], old["valid_to"]) == (dt.date(2026, 11, 7), dt.date(2027, 9, 29))
    # el anterior sigue entero y el nuevo tiene un viaje menos. En cada edición, diez son los Media
    # Distancia de la línea de Linares-Baeza a Granada, que no pasan por ninguna otra
    # y 555 más, los de la alta velocidad de Barcelona que no estaban ya en otra línea (571
    # menos los 16 que también recorren la convencional o las líneas de Málaga y Granada), y 13
    # los directos de Madrid a Málaga, que entran por una regla de recorrido; 465 de la línea
    # de Valencia y 409 de las cuatro líneas de Extremadura (425 menos los 16 Media Distancia de
    # Alcázar de San Juan a Badajoz por Ciudad Real, que ya estaban en la convencional)
    # los 33 del final, los de la línea de León a Gijón que no estaban en otra: los 25 regionales
    # que suben el puerto de Pajares y 8 Media Distancia de León a Gijón
    # y los 77 de la línea de Burgos a Vitoria que no estaban en otra: los regionales de Miranda de
    # Ebro y de Vitoria, los de Madrid-Príncipe Pío por la línea convencional y los Intercity de
    # Salamanca a Zaragoza
    # y los 293 de las dos líneas de Galicia que no estaban en otra: los Avant de Ourense a
    # A Coruña y los regionales de A Coruña a Vigo, y los 115 Avant del ramal de Toledo que no
    # estaban en la línea de Valencia
    # y los 114 de la línea de Barcelona a Figueres que no estaban en otra: los Avant de Barcelona
    # a Figueres y los AVE de Barcelona a Lyon
    # y los 307 de la línea de València a Alicante por Xàtiva que no estaban en otra: los
    # regionales de València a Alicante y a Albacete y los de Villena a Alicante
    # y los 475 de la línea de Madrid a Valladolid por Ávila que no estaban en otra: los regionales
    # y Media Distancia de Madrid a Ávila, Salamanca, Valladolid y León, los de Madrid a Segovia por
    # Villalba y los de Valladolid a Medina del Campo, Salamanca y Puebla de Sanabria
    # y los 20 de la línea de Palencia a Santander que no estaban en otra: los regionales de
    # Valladolid a Santander, que van a Palencia por la convencional; sus Alvia ya estaban en la
    # alta velocidad
    assert (
        await _count(conn, "services", FEED_DATASET_ID)
        == 601
        + 6  # pasos por la otra vía de Asturias, separados en su fecha
        + 10
        + 15
        + 37
        + 555
        + 8
        + 13
        + 465
        + 92
        + 175
        + 661
        + 409
        + 66
        + 33
        + 77
        + 293
        + 6  # regionales por O Carballiño
        + 4  # dos variantes por sentido de Cáceres a Valencia de Alcántara
        + 16  # los 17815, 17817 y 17823 de Mérida y Zafra
        + 16  # Villarrubia y Palma del Río, sin repetir el tren de Cádiz
        + 168  # 145 regionales, 13 Alvia y 10 AVE al incorporar Cádiz
        + 114
        + 115
        + 117
        + 63  # los regionales de la costa de Tarragona que no estaban en otra línea
        + 54  # Zaragoza y Caspe
        + 307  # sin las 119 variantes de los 118 enlaces de la C2 con los autobuses a Alcoi
        + 475
        + 20  # los regionales de Valladolid a Santander
        + 61  # regionales del Ebro y Navarra sin el plan alternativo del Jalón
        + 4  # los Intercity de Miranda de Ebro a Bilbao
        + 4  # variantes que siguen en tren a uno de los lados del corte de Haro
        + 42  # regionales en la línea de Huelva que no se cuentan en otras líneas
        + 6  # los Intercity de Vitoria a San Sebastián que añade Vitoria–Irún
        + 56  # trenes de Proximidad de Cartagena
        + 19  # regresos de Cerbère a Portbou
        + 10  # los trenes que empiezan o acaban en Cercedilla
        + 48  # Valladolid – Venta de Baños y los dos accesos de Palencia
        + 4  # 18214 y 18215
        + 14  # regionales por Quintana y 37188
        + 28  # viajes nuevos por Monforte de Lemos
        + 22  # regionales por Betanzos
        + 8  # cuatro regionales por sentido en la 740
        + 10  # seis viajes de Llanes y cuatro de Santander en la 770
        + 8  # seis de Santander y dos de León en la 780
        + 1  # de Ourense a Guillarei
    )
    assert (
        await _count(conn, "services", NEWER_ID)
        == 600
        + 10
        + 15
        + 37
        + 555
        + 8
        + 13
        + 465
        + 92
        + 175
        + 661
        + 409
        + 66
        + 33
        + 77
        + 293
        + 6  # regionales por O Carballiño
        + 4  # dos variantes por sentido de Cáceres a Valencia de Alcántara
        + 16  # los 17815, 17817 y 17823 de Mérida y Zafra
        + 16  # Villarrubia y Palma del Río, sin repetir el tren de Cádiz
        + 168  # 145 regionales, 13 Alvia y 10 AVE al incorporar Cádiz
        + 114
        + 115
        + 117
        + 63  # los regionales de la costa de Tarragona que no estaban en otra línea
        + 54  # Zaragoza y Caspe
        + 307  # sin las 119 variantes de los 118 enlaces de la C2 con los autobuses a Alcoi
        + 475
        + 20  # los regionales de Valladolid a Santander
        + 61  # regionales del Ebro y Navarra sin el plan alternativo del Jalón
        + 4  # los Intercity de Miranda de Ebro a Bilbao
        + 4  # variantes que siguen en tren a uno de los lados del corte de Haro
        + 42  # regionales en la línea de Huelva que no se cuentan en otras líneas
        + 6  # los Intercity de Vitoria a San Sebastián que añade Vitoria–Irún
        + 56  # trenes de Proximidad de Cartagena
        + 19  # regresos de Cerbère a Portbou
        + 10  # los trenes que empiezan o acaban en Cercedilla
        + 48  # Valladolid – Venta de Baños y los dos accesos de Palencia
        + 4  # 18214 y 18215
        + 14  # regionales por Quintana y 37188
        + 28  # viajes nuevos por Monforte de Lemos
        + 22  # regionales por Betanzos
        + 8  # cuatro regionales por sentido en la 740
        + 10  # seis viajes de Llanes y cuatro de Santander en la 770
        + 8  # seis de Santander y dos de León en la 780
        + 1  # de Ourense a Guillarei
        + 6  # pasos por la otra vía de Asturias, separados en su fecha
    )
    # (los 267 de la convencional son los de los trenes de la línea de Extremadura entre
    # Madrid-Atocha Cercanías y la bifurcación Planetario)
    passes = (4216 + 121) + (1143 + 267 + 414) + (60 + 372) + (38 + 6) + (478 + 516)
    passes += (1226 + 68) + 498  # las dos líneas de alta velocidad a Málaga y a Granada
    passes += 63  # el puesto de Íllora divide el paso de cada viaje de Tocón a La Chana
    # la alta velocidad de Barcelona, todos estimados: 7.148 en la línea y 97 y 224 en los
    # baipases de Zaragoza y de Lleida. Serían 8.015 si el tren que no para figuraba por la
    # estación: el que rodea Zaragoza deja tres tramos y gana uno; el que rodea Lleida, dos y uno
    passes += 7179 + 97 + 224
    passes += 40 * 2  # el cambiador de Delicias
    # la de Madrid a Valencia, todos estimados: eran 4.314 antes de cargar el trecho de
    # Madrid-Chamartín a Torrejón de Velasco, que añade dos tramos a los 367 viajes de Chamartín
    passes += 5302  # otros 254 entre la bifurcación Jesús y la terminal
    passes += 40 * 2  # Atocha a Torrejón en los trenes de Cuenca
    passes += 17 * 2  # los dos tramos de la 044 para seguir a Castelló o volver de allí
    passes += 1979  # la de Albacete a Alicante, todos estimados
    passes += 677 + 120  # la de Monforte del Cid a Murcia
    passes += 4169 + 2107  # la de Valencia a Camp de Tarragona
    passes += 3409  # la de Madrid a Valladolid, todos estimados
    passes += 2807  # la de Valladolid a León, todos estimados
    passes += 2340 + 2 * 160  # dos cortes en la salida de Zamora hacia Galicia
    passes += 16 * 16  # regionales de Puebla de Sanabria, ya cargados entre Valladolid y Medina
    passes += 490  # la de Venta de Baños a Burgos, todos estimados
    passes += 1950 + 50  # la de León a Gijón
    passes += 25 * 9  # los 25 regionales por la rampa de Pajares
    passes += 920 + 177  # variantes de la línea de Burgos a Vitoria
    passes += 30 - 14  # las de Haro que faltan en la entrada común de Miranda
    passes += 396  # acceso al cambiador de Burgos
    passes += 216 + 78 + 159  # Vilecha, Clasificación y Quintana
    passes += 20 * 4  # los Alvia a Avilés siguen más allá de Villabona
    passes += 53 * 13  # los mismos trenes de Quintana llegan a Ponferrada
    passes += 16 * 15 + 48 * 7  # de Ponferrada a Monforte y de allí a Ourense
    passes += 30 * 8 + 4 * 29 + 20 * 10  # Lugo, toda la línea o solo Betanzos y A Coruña
    passes += 20 * 10  # la 804, tras invertir en Betanzos-Infesta
    passes += 4 * 13 + 49 * 2  # hasta Guillarei o entre Redondela y Guixar
    passes += 66 * 5 + 6 * 2 + 49 * 7  # incluye la aguja compartida de Redondela
    passes += 4 * 3 + 2 * 7  # regionales por O Carballiño, dos de ellos hasta Santiago
    passes += 4 * 4  # Cáceres a Valencia de Alcántara
    passes += 33 * 7 + 24 * 17  # los de Zafra y los que pasan por Los Rosales
    passes += 30 + 30  # los dos tramos propios de Haro
    passes += 854 + 288 + 6 + 2 * 2  # accesos de Ourense y Santiago compartidos con la 822
    passes += 10  # las diez variantes del 04515 y el 04384 van por el enlace de Conxo
    passes += 12 + 12 * 2  # el ramal de San Jerónimo y los dos tramos del cambiador hasta él
    passes += 68 + 64 - 134  # Olloniego y Villallana quitan esos pasos de la 130
    # las seis variantes separadas en Asturias repiten el recorrido entero de su tren
    passes += 88 + 18 + 20 + 30 + 60 + 12 + 30 + 8
    passes += 18  # el 17031 ya pasa por la 026 frente a Montijo
    passes += 3452 + 248  # la de A Coruña a Vigo, sin contar por la directa los trenes de Portela
    passes += 1463 + 839  # la de Sevilla a Cádiz
    passes += 1094 + 208  # la de Barcelona a Figueres: publicados, de Girona a Figueres-Vilafant
    passes += 2 * 54  # dos tramos de la I001 para los internacionales
    passes += 2 * 42 + 6  # la 620 y la 630
    passes += 37  # accesos ibéricos de Portbou a la frontera y viceversa
    # los 132 Avant de Toledo: 4 tramos en la de Sevilla y el del ramal; los 11 AVE de Huesca
    passes += 4 * 132 + 132 + (11 + 11)
    passes += 1486 + 1282  # la de Barcelona a Portbou
    passes += 209 + 394  # la de Tarragona a Barcelona por la costa
    passes += 91  # el enlace de Monforte del Cid: los viajes que paran en Alicante, estimados
    # Extremadura, estimados y publicados: la convencional de Madrid a Plasencia, la línea nueva
    # hasta Badajoz, el ramal de Mérida (todos estimados) y el trazado antiguo por Cañaveral
    passes += (2051 + 582) + 1999 + 344 + (26 + 26)
    passes += (391 + 50) + 78 + 41 + 57  # La Isla–San Nicolás y los tres enlaces con la 026
    passes += 550 + 3049  # de València a Alicante por la aguja común, sin la C2
    passes += 2375 + 3164  # Madrid a Valladolid con el acceso de Ávila
    passes += 372 + 993  # la de Palencia a Santander, publicados y estimados
    passes += 417 + 1650  # la de Zaragoza a Logroño, publicados y estimados
    passes += 192 + 448  # la de Castejón a Pamplona, publicados y estimados
    passes += 18 + 57  # la de Miranda de Ebro a Bilbao, publicados y estimados
    passes += 48 + 460  # Sevilla a Huelva, incluida la aguja donde entra la vía de Zafra
    passes += 6 + 100 + 35  # el tramo compartido de la 516 y los de la 512
    passes += (
        301 + 849 + 87
    )  # Por el cambiador de Majarabique y de Córdoba a Los Naranjos por Palma del Río
    passes += 300 + 428  # de Ciudad Real a Mérida por Cabeza del Buey
    passes += 76 + 374  # de la bifurcación Utrera a Bobadilla por Osuna
    passes += 24 + 130 + 22  # a Huércal-Viator por el enlace de Moreda
    passes += 108 * 5  # Cartagena y el acceso a Murcia
    passes += 89 * 12 + 256  # La 336 y la división del acceso de la 354
    passes += 35 + 121  # de Bobadilla a Málaga por El Chorro
    passes += 8 * 51  # de Ferrol a Ribadeo
    passes += 4 * (35 + 9 + 9)  # de Ribadeo a Oviedo por Trubia
    passes += 6 * 39 + 4 * 53  # hasta Llanes o hasta Santander
    passes += 6 * 38 + 2 * 13  # Santander y el acceso a Bilbao desde Aranguren
    passes += 2 * 50  # los dos trenes de León ya están contados en la 780
    # Soto de Cerrato, Aljucén a La Garrovilla, Recoletos (129 viajes) y Sol (185)
    passes += 6 + 128 + 3 * 129 + 2 * 185
    passes += 1427 + 342  # Vitoria–Irún
    passes += 462 + 78  # ampliación a La Encina y enlace a Caudete
    passes += 6  # la 014, sin incorporar viajes
    passes += 76  # un paso por cada candidato a la 534
    passes += 934 + 100  # la 120 y el cambiador
    passes += 172 + 996  # interior de la 122 y acceso salmantino
    passes += 153 * 8  # el acceso de Príncipe Pío, con los mismos trenes de la principal
    passes += 141 + 48 + 36  # Pamplona–Altsasu y su enlace hacia Vitoria
    passes += 117 + 83 * 4  # el nuevo tramo de la 270 y los cuatro de Estació de França
    passes += 4  # los AVE de Valencia a Sevilla y de vuelta pasan por la 024
    passes += 8 + 8  # Zaragoza–Córdoba y Zaragoza–Ciudad Real por la 068
    passes -= 4  # dos circulaciones por sentido de Huelva usan la 400 y el cambiador de Majarabique
    passes += 56 + 24 + 49  # Valls, La Plana a Reus y el acceso desde Vila-seca
    passes += 270 + 182 + 82  # de Zaragoza a Reus por Caspe
    passes += 60 + 454 + 28  # la 200 y los regionales de la 070
    passes += 80 * 3  # entre la 050 y la 200 por el cambiador de Plasencia de Jalón
    passes += 80 * 2  # los mismos trenes, por la 200 hasta Grisén y por la 702 hasta Cabañas
    passes += 12 * 3  # Los dos regionales de Príncipe Pío a Atocha, por el Pasillo Verde
    passes += 1207 + 185  # de Villalba a Segovia
    passes += (
        1180 + 467 + 651 + 73 + 180
    )  # de Valladolid a Burgos, las entradas de Palencia y el cambiador
    passes += 1364 + 122  # Palencia a León
    passes += 39 + 14 * 16  # la división de la 070 y los dieciséis tramos propios de Canfranc
    # Los catorce regionales de Canfranc vuelven a pasar tras detenerse en Huesca.
    # En los catorce viajes por el ramal de Magaz se repiten dos tramos de Palencia.
    # En León vuelven por Estadio Municipal 30 viajes y por los tres tramos
    # de la vía ibérica hasta la bifurcación de Quintana, tres del 12602.
    # Los veinte viajes de Ferrol repiten el acceso hasta Betanzos-Infesta.
    assert (
        await _count(conn, "later_segment_passes", FEED_DATASET_ID)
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
        + 52  # de Elx a Cartagena y viceversa se invierte la marcha en Murcia
        + 89  # la vuelta por el acceso ibérico de Alicante Terminal
        + 7 * 2  # los 04687 y 04786 repiten la entrada de Miranda en los días de paso por Haro
    )
    assert await _count(conn, "service_segment_passes", FEED_DATASET_ID) == passes
    assert await _count(conn, "service_segment_passes", NEWER_ID) < passes


@requires_db
@in_db
async def test_counts_and_coverage_come_from_the_active_dataset(
    conn: asyncpg.Connection, two_datasets: dict[str, Any]
) -> None:
    from oniel.repo import network_repo, services_repo

    segment_id, removed = two_datasets["segment_id"], two_datasets["removed"]
    coverage = await network_repo.fetch_coverage(conn)
    assert coverage.reference_date == REFERENCE
    assert [d.id for d in coverage.datasets] == [NEWER_ID]
    assert coverage.feed_end == dt.date(2027, 1, 24)
    assert coverage.history_end == dt.date(2027, 9, 29)
    # el tren retirado circulaba el día de referencia: en el conjunto activo ya no pasa
    before = two_datasets["before"]
    now = await services_repo.daily_counts(conn, REFERENCE)
    assert now[segment_id] == before[segment_id] - 1
    assert sum(now.values()) < sum(before.values())
    assert await services_repo.daily_counts(conn, REFERENCE, FEED_DATASET_ID) == before
    on_segment = await services_repo.passes_on_segment(conn, segment_id, REFERENCE)
    assert len(on_segment) == now[segment_id]
    assert removed.id not in {d.service.id for d in on_segment}
    # los viajes no se cuentan dos veces aunque estén en los dos conjuntos
    assert len({d.service.id for d in on_segment}) == len(on_segment)
    # la ficha de un viaje que solo está en el conjunto anterior se sigue pudiendo leer
    found = await services_repo.fetch_service(conn, removed.id)
    assert found is not None and found[0].train_number == removed.train_number
    actual = on_segment[0].service
    fichas = await services_repo.fetch_services(conn, [removed.id, actual.id], REFERENCE)
    assert set(fichas) == {actual.id}
    assert fichas[actual.id][0] == actual and fichas[actual.id][1]


@requires_db
@in_db
async def test_history_compares_the_two_datasets_each_on_its_reference_day(
    conn: asyncpg.Connection, two_datasets: dict[str, Any]
) -> None:
    """Dos ficheros de la misma fuente: la ficha puede decir cuántos trenes daba cada uno."""
    from oniel.repo import datasets_repo, services_repo

    segment_id, removed = two_datasets["segment_id"], two_datasets["removed"]
    assert await datasets_repo.reference_dates(conn) == {
        FEED_DATASET_ID: REFERENCE,
        NEWER_ID: REFERENCE,
    }
    old, new = await services_repo.segment_history(conn, segment_id)
    assert (old.dataset_id, old.retrieved_on) == (FEED_DATASET_ID, dt.date(2026, 11, 8))
    assert (new.dataset_id, new.retrieved_on) == (NEWER_ID, dt.date(2026, 11, 20))
    assert old.source_id == new.source_id == FEED_SOURCE_ID
    assert old.operator_id == new.operator_id == FEED_OPERATOR_ID
    assert old.date == new.date == REFERENCE
    # al fichero nuevo le falta un tren del día de referencia: uno menos, y de su tipo
    assert old.trains == two_datasets["before"][segment_id]
    assert new.trains == old.trains - 1
    by_product = {p.product: p.trains for p in new.products}
    assert {p.product: p.trains for p in old.products} == {
        **by_product,
        removed.product: by_product.get(removed.product, 0) + 1,
    }
    assert sum(p.trains for p in new.products) == new.trains
    # el primero de la fuente no tiene con quién compararse; el segundo, con él y en los mismos
    # días: las cuatro primeras semanas que cubren los dos
    assert old.change is None and new.change is not None
    change = new.change
    assert (change.previous_dataset_id, change.previous_retrieved_on) == (
        FEED_DATASET_ID,
        dt.date(2026, 11, 8),
    )
    assert (change.date_from, change.date_to) == (dt.date(2026, 11, 7), dt.date(2026, 12, 4))
    # el tren retirado falta todos los días de esas semanas en los que circulaba
    days = await conn.fetchval(
        """
        SELECT count(*) FROM service_dates WHERE dataset_id = $1 AND service_id = $2
          AND service_date BETWEEN $3 AND $4
        """,
        FEED_DATASET_ID,
        removed.id,
        change.date_from,
        change.date_to,
    )
    assert isinstance(days, int) and days >= 1
    assert change.trains_after == change.trains_before - days
    assert change.trains_before > 28 * new.trains / 2
    # el punto del conjunto activo cuenta lo mismo que la ficha del tramo
    assert new.trains == len(await services_repo.passes_on_segment(conn, segment_id, REFERENCE))

    # en una estación en la que paraba el tren retirado, también uno menos
    found = await services_repo.fetch_service(conn, removed.id)
    assert found is not None
    node_id = next(s.node_id for s in found[1] if s.node_id)
    old, new = await services_repo.node_history(conn, node_id)
    assert new.trains == old.trains - 1
    assert new.trains == len(await services_repo.calls_at_node(conn, node_id, REFERENCE))
    # y en un tramo por el que no pasaba, los mismos
    cerrado = "convencional-madrid-alcazar-cordoba:andujar:villa-del-rio"
    assert not await services_repo.passes_on_segment(conn, cerrado, REFERENCE)
    other = "convencional-madrid-alcazar-cordoba:santa-cruz-de-mudela:almuradiel-viso-del-marques"
    assert removed.id not in {
        d.service.id for d in await services_repo.passes_on_segment(conn, other, REFERENCE)
    }
    old, new = await services_repo.segment_history(conn, other)
    assert old.trains == new.trains > 0 and old.products == new.products
    assert new.change is not None and new.change.trains_before == new.change.trains_after > 0


@requires_db
@in_db
async def test_each_dataset_is_counted_on_its_own_reference_day(
    conn: asyncpg.Connection, two_datasets: dict[str, Any]
) -> None:
    """Si el día de referencia de un fichero es otro, su punto lleva ese día y sus trenes."""
    from oniel.repo import datasets_repo, services_repo

    segment_id = two_datasets["segment_id"]
    later = dt.date(2026, 11, 20)
    transaction = conn.transaction()
    await transaction.start()
    try:
        # el fichero nuevo, como los que publica Renfe cada noche, ya no trae los días pasados
        await conn.execute(
            "DELETE FROM service_dates WHERE dataset_id = $1 AND service_date < $2", NEWER_ID, later
        )
        refs = await datasets_repo.reference_dates(conn)
        assert refs[FEED_DATASET_ID] == REFERENCE and refs[NEWER_ID] >= later
        old, new = await services_repo.segment_history(conn, segment_id)
        assert (old.date, new.date) == (REFERENCE, refs[NEWER_ID])
        assert old.trains == two_datasets["before"][segment_id]
        assert new.trains == len(
            await services_repo.passes_on_segment(conn, segment_id, refs[NEWER_ID])
        )
        # la comparación en los mismos días no depende del día de referencia: sigue contando las
        # cuatro semanas desde que valen los dos ficheros, y al nuevo le faltan los días borrados
        assert new.change is not None
        assert (new.change.date_from, new.change.date_to) == (
            dt.date(2026, 11, 7),
            dt.date(2026, 12, 4),
        )
        assert 0 < new.change.trains_after < new.change.trains_before
        # los días ya calculados se pueden pasar, como hace la exportación
        assert await services_repo.segment_history(conn, segment_id, refs) == [old, new]
    finally:
        await transaction.rollback()


@requires_db
@in_db
async def test_the_first_day_does_not_count_if_it_had_passed_when_the_file_was_downloaded(
    conn: asyncpg.Connection, two_datasets: dict[str, Any]
) -> None:
    """Renfe publica cada fichero con un primer día ya pasado que trae el servicio a medias (el
    del 17 de noviembre de 2026 empieza el 16 casi sin Alvia ni Intercity y con más servicios que
    ningún otro laborable). Ese día no puede ser el de referencia; si el fichero empieza el mismo
    día en que se descarga, sí."""
    from oniel.repo import datasets_repo

    monday = dt.date(2026, 11, 9)
    transaction = conn.transaction()
    await transaction.start()
    try:
        # el fichero empieza un lunes, y ese lunes tiene todos los servicios del fichero
        await conn.execute(
            "DELETE FROM service_dates WHERE dataset_id = $1 AND service_date < $2",
            FEED_DATASET_ID,
            monday,
        )
        await conn.execute(
            """
            INSERT INTO service_dates (dataset_id, service_id, service_date)
            SELECT dataset_id, id, $2 FROM services WHERE dataset_id = $1
            ON CONFLICT DO NOTHING
            """,
            FEED_DATASET_ID,
            monday,
        )
        set_retrieved = "UPDATE datasets SET retrieved_on = $2 WHERE id = $1"
        # se descargó el martes: el lunes ya había pasado y no cuenta
        await conn.execute(set_retrieved, FEED_DATASET_ID, monday + dt.timedelta(days=1))
        start, _, ref = await datasets_repo.feed_bounds(conn, FEED_DATASET_ID)
        assert start == monday and ref == REFERENCE
        # se descargó el mismo lunes: es el día más cargado y es el de referencia
        await conn.execute(set_retrieved, FEED_DATASET_ID, monday)
        assert (await datasets_repo.feed_bounds(conn, FEED_DATASET_ID))[2] == monday

        # Dos días parciales antes del lunes no convierten ese lunes en un día
        # completo a ojos de una edición que se descargó el martes.
        saturday = monday - dt.timedelta(days=2)
        sunday = monday - dt.timedelta(days=1)
        for day in (saturday, sunday):
            await conn.execute(
                """
                INSERT INTO service_dates (dataset_id, service_id, service_date)
                SELECT dataset_id, id, $2 FROM services
                WHERE dataset_id = $1 ORDER BY id LIMIT 1
                """,
                FEED_DATASET_ID,
                day,
            )
        await conn.execute(
            "UPDATE datasets SET calendar_limits = $2 WHERE id = $1",
            FEED_DATASET_ID,
            [
                {
                    "start": saturday.isoformat(),
                    "end": sunday.isoformat(),
                    "kind": "partial",
                    "min_numbers": 1,
                    "max_numbers": 1,
                }
            ],
        )
        assert (await datasets_repo.feed_bounds(conn, FEED_DATASET_ID))[2] == monday
        await conn.execute(set_retrieved, FEED_DATASET_ID, monday + dt.timedelta(days=1))
        assert (await datasets_repo.feed_bounds(conn, FEED_DATASET_ID))[2] == REFERENCE
        # La edición y sus fechas parciales se conservan para consultas explícitas.
        assert (
            await conn.fetchval(
                "SELECT count(*) FROM service_dates WHERE dataset_id = $1 AND service_date < $2",
                FEED_DATASET_ID,
                monday,
            )
            == 2
        )
    finally:
        await transaction.rollback()


@requires_db
@in_db
async def test_counts_are_split_by_operator_and_the_reference_day_is_common_to_all(
    conn: asyncpg.Connection, two_datasets: dict[str, Any]
) -> None:
    """Un segundo operador, con su propia fuente y una validez distinta, suma sus pasos aparte."""
    from oniel.repo import datasets_repo, services_repo

    segment_id = two_datasets["segment_id"]
    renfe = await services_repo.daily_counts(conn, REFERENCE)
    assert await services_repo.daily_counts_by_operator(conn, REFERENCE) == {
        segment: {FEED_OPERATOR_ID: n} for segment, n in renfe.items()
    }
    other, dataset_id = "otro-operador", "otra-fuente-2026-07-02"
    transaction = conn.transaction()
    await transaction.start()
    try:
        await conn.execute(
            "INSERT INTO operators (id, name, role) VALUES ($1, 'Otro operador', 'operador')", other
        )
        # su fichero empieza a valer en junio y termina en diciembre, antes que el de Renfe
        await conn.execute(
            """
            INSERT INTO datasets (id, source_id, operator_id, file, sha256, retrieved_on, valid_from, valid_to)
            VALUES ($1, 'adif-mapa-red', $2, 'raw/otro/horarios_2026-07-02.zip', 'sha-de-prueba',
                    '2026-07-02', '2026-06-26', '2026-12-12')
            """,
            dataset_id,
            other,
        )
        await conn.execute(
            """
            INSERT INTO services (dataset_id, id, operator_id, train_number, product, valid_from, valid_to, resolution)
            VALUES ($1, 'viaje-1', $2, '06510', 'Otro', '2026-06-26', '2026-12-12', 'completa')
            """,
            dataset_id,
            other,
        )
        days = [dt.date(2026, 6, 26), dt.date(2026, 6, 29), REFERENCE, dt.date(2026, 12, 12)]
        await conn.executemany(
            "INSERT INTO service_dates (dataset_id, service_id, service_date) VALUES ($1, 'viaje-1', $2)",
            [(dataset_id, day) for day in days],
        )
        await conn.execute(
            """
            INSERT INTO service_segment_passes (dataset_id, service_id, segment_id, kind, enter_s, exit_s,
                                                enter_margin_s, exit_margin_s, km_increasing, basis)
            VALUES ($1, 'viaje-1', $2, 'estimado', 36000, 36600, 60, 60, true, 'de prueba')
            """,
            dataset_id,
            segment_id,
        )
        # el día de referencia sale de los días que cubren los dos ficheros a la vez
        assert await datasets_repo.feed_bounds(conn) == (
            dt.date(2026, 11, 7),
            dt.date(2026, 12, 12),
            REFERENCE,
        )
        split = await services_repo.daily_counts_by_operator(conn, REFERENCE)
        assert split[segment_id] == {FEED_OPERATOR_ID: renfe[segment_id], other: 1}
        totals = await services_repo.daily_counts(conn, REFERENCE)
        assert totals[segment_id] == renfe[segment_id] + 1
        assert {s: sum(by.values()) for s, by in split.items()} == totals
        on_segment = await services_repo.passes_on_segment(conn, segment_id, REFERENCE)
        assert [d.service.train_number for d in on_segment if d.service.operator_id == other] == [
            "06510"
        ]
        # un día que solo cubre el segundo fichero cuenta solo a su operador
        assert await services_repo.daily_counts_by_operator(conn, dt.date(2026, 6, 29)) == {
            segment_id: {other: 1}
        }
        # Una nueva descarga de Renfe ya no coincide con el otro horario. Se conserva
        # el histórico de ambos sin usar junio como referencia de la nueva instantánea.
        await conn.execute(
            "UPDATE datasets SET retrieved_on = '2026-12-16' WHERE id = $1", NEWER_ID
        )
        from oniel.repo import network_repo

        partial = await network_repo.fetch_coverage(conn)
        assert partial.feed_start == dt.date(2026, 12, 16)
        assert partial.reference_date is not None and partial.reference_date >= dt.date(
            2026, 12, 16
        )
        assert [d.id for d in partial.datasets] == [NEWER_ID]
        assert [d.id for d in partial.unavailable_datasets] == [dataset_id]
        assert partial.history_start == dt.date(2026, 6, 26)
        assert "Horario no disponible para Otro operador" in partial.notice
        assert await services_repo.daily_counts_by_operator(conn, dt.date(2026, 6, 29)) == {
            segment_id: {other: 1}
        }
    finally:
        await transaction.rollback()
    assert (await datasets_repo.feed_bounds(conn))[2] == REFERENCE


@requires_db
@in_db
async def test_the_active_dataset_is_the_newest_one_valid_that_day(
    conn: asyncpg.Connection, two_datasets: dict[str, Any]
) -> None:
    from oniel.repo import datasets_repo, services_repo

    # La segunda edición ha de ser visible también para el planificador antes
    # de consultar el día de diciembre en los dos conjuntos.
    for table in ("service_dates", "service_segment_passes"):
        values = await conn.fetchval(
            "SELECT most_common_vals::text FROM pg_stats "
            "WHERE schemaname = current_schema() AND tablename = $1 AND attname = 'dataset_id'",
            table,
        )
        assert values is not None and FEED_DATASET_ID in values and NEWER_ID in values
    later = dt.date(2026, 12, 2)
    async with conn.transaction():
        # si el fichero nuevo empezara a valer el 1 de diciembre, hasta entonces manda el anterior
        await conn.execute("UPDATE datasets SET valid_from = '2026-12-01' WHERE id = $1", NEWER_ID)
        assert [d.id for d in await datasets_repo.fetch_active_datasets(conn, REFERENCE)] == [
            FEED_DATASET_ID
        ]
        assert await services_repo.daily_counts(conn, REFERENCE) == two_datasets["before"]
        assert [d.id for d in await datasets_repo.fetch_active_datasets(conn, later)] == [NEWER_ID]
        assert await services_repo.daily_counts(conn, later) == await services_repo.daily_counts(
            conn, later, NEWER_ID
        )
        # y fuera de la validez de todos no hay nada que mostrar
        assert await datasets_repo.fetch_active_datasets(conn, dt.date(2025, 1, 1)) == []
        assert await services_repo.daily_counts(conn, dt.date(2025, 1, 1)) == {}
        await conn.execute("UPDATE datasets SET valid_from = '2026-11-07' WHERE id = $1", NEWER_ID)


@requires_db
@in_db
async def test_los_billetes_sucesivos_solo_figuran_en_su_parte_del_tren(
    conn: asyncpg.Connection, two_datasets: dict[str, Any]
) -> None:
    from oniel.repo.services_repo import passes_on_segments

    antes = "madrid-avila-valladolid:viana:valladolid-campo-grande"
    despues = "valladolid-burgos:valladolid-campo-grande:valladolid-universidad"
    lejos = "burgos-miranda-vitoria:manzanos:la-puebla-de-arganzon"
    tramos = {antes: "37431", despues: "37631", lejos: None}
    # El fichero de prueba más reciente conserva los tres números. La otra
    # edición cubre el mismo día y no se modifica.
    ids = {
        row["train_number"]: row["id"]
        for row in await conn.fetch(
            """SELECT s.id, s.train_number FROM services s JOIN service_dates d
                ON d.dataset_id=s.dataset_id AND d.service_id=s.id
                WHERE s.dataset_id=$1 AND d.service_date=$2
                  AND s.train_number IN ('00631','37431','37631')""",
            NEWER_ID,
            REFERENCE,
        )
    }
    assert set(ids) == {"00631", "37431", "37631"}
    before = await passes_on_segments(conn, list(tramos), REFERENCE)
    tx = conn.transaction()
    await tx.start()
    try:
        stmt = """UPDATE service_dates SET train_service_id=$3,seat_order=$4
                 WHERE dataset_id=$1 AND service_date=$2 AND service_id=$5"""
        args = (NEWER_ID, REFERENCE, ids["00631"])
        assert await conn.execute(stmt, *args, 1, ids["37431"]) == "UPDATE 1"
        with pytest.raises(asyncpg.UniqueViolationError):
            async with conn.transaction():
                await conn.execute(stmt, *args, 1, ids["37631"])
        assert await conn.execute(stmt, *args, 2, ids["37631"]) == "UPDATE 1"
        assert (
            await conn.fetchval(
                """SELECT count(*) FROM service_dates WHERE dataset_id=$1 AND service_date=$2
               AND train_service_id=$3""",
                FEED_DATASET_ID,
                REFERENCE,
                ids["00631"],
            )
            == 0
        )
        rows = await passes_on_segments(conn, list(tramos), REFERENCE)
        for k, numero in tramos.items():
            items = [p.service for p in rows[k] if p.service.train_number in ids]
            assert [(s.train_number, s.regional_number) for s in items] == [("00631", numero)]
            assert len(before[k]) == len(rows[k]) + int(numero is not None)
    finally:
        await tx.rollback()
    assert before == await passes_on_segments(conn, list(tramos), REFERENCE)


@requires_db
@in_db
async def test_reconcile_a_revision_keeps_other_feeds_and_rolls_back(
    conn: asyncpg.Connection,
) -> None:
    from oniel.gtfs.importer import _write_rows

    columns = [
        "dataset_id",
        "service_id",
        "seq",
        "stop_id",
        "stop_name",
        "arrival_s",
        "departure_s",
        "pickup_type",
        "drop_off_type",
    ]
    first = ("a", "1", 1, "X", "Una", 60, 120, None, 1)
    last = ("a", "1", 2, "Y", "Dos", 180, 240, 1, None)
    other = ("b", *first[1:])
    corrected = ("a", "1", 1, "X", "Una", 60, 150, 0, 1)
    added = ("a", "1", 3, "Z", "Tres", 360, 420, 1, 0)

    async def read() -> list[tuple[Any, ...]]:
        rows = await conn.fetch(
            f"SELECT {', '.join(columns)} FROM service_stops ORDER BY dataset_id, seq"
        )
        return [tuple(row) for row in rows]

    async def replace(rows: list[tuple[Any, ...]]) -> None:
        await _write_rows(
            conn, "service_stops", dataset_id="a", records=rows, columns=columns, reused=True
        )

    async with conn.transaction():
        # Aislamos dos ediciones con la misma clave de viaje y las restricciones reales.
        await conn.execute(
            "CREATE TEMP TABLE service_stops (LIKE public.service_stops INCLUDING ALL) ON COMMIT DROP"
        )
        await conn.copy_records_to_table(
            "service_stops", records=[first, last, other], columns=columns
        )
        schema = "SELECT oid FROM pg_class WHERE relnamespace = pg_my_temp_schema() ORDER BY oid"
        initial = await conn.fetch(schema)
        # Una clave duplicada falla después de retirar las filas obsoletas.
        with pytest.raises(asyncpg.UniqueViolationError):
            async with conn.transaction():
                await replace([corrected, added, added])
        assert await read() == [first, last, other]
        with pytest.raises(asyncpg.UniqueViolationError):
            async with conn.transaction():
                await replace([first, first, last])
        assert await read() == [first, last, other]
        await replace([corrected, added])
        assert await read() == [corrected, added, other]
        await replace([])
        assert await read() == [other]
        await replace([last])
        assert await read() == [last, other]
        assert await conn.fetch(schema) == initial


@requires_db
@in_db
async def test_importing_the_same_file_again_duplicates_nothing(
    conn: asyncpg.Connection, two_datasets: dict[str, Any]
) -> None:
    from oniel.gtfs.importer import import_gtfs

    again = await import_gtfs(
        conn,
        two_datasets["newer"],
        SPECS,
        source_id=FEED_SOURCE_ID,
        operator_id=FEED_OPERATOR_ID,
        trip_changes=next(f.trip_changes for f in load_feeds(SOURCES) if DATA_DIR / f.file == FEED),
    )
    assert again["dataset"]["id"] == NEWER_ID and again["dataset"]["reused"] is True
    assert await conn.fetchval("SELECT count(*) FROM datasets") == 2
    # los 175 son los de la línea de Valencia a Camp de Tarragona que no estaban en otra; los
    # 409 del final, los de las cuatro líneas de Extremadura
    assert (
        await _count(conn, "services", NEWER_ID)
        == 625
        + 6  # pasos por la otra vía de Asturias, separados en su fecha
        + 37
        + 555
        + 8
        + 13
        + 465
        + 92
        + 175
        + 661
        + 409
        + 66
        + 33
        + 77
        + 293
        + 6  # regionales por O Carballiño
        + 4  # dos variantes por sentido de Cáceres a Valencia de Alcántara
        + 16  # los 17815, 17817 y 17823 de Mérida y Zafra
        + 16  # Villarrubia y Palma del Río, sin repetir el tren de Cádiz
        + 168  # 145 regionales, 13 Alvia y 10 AVE al incorporar Cádiz
        + 114
        + 115
        + 117
        + 63  # los regionales de la costa de Tarragona que no estaban en otra línea
        + 54  # Zaragoza y Caspe
        + 307  # sin las 119 variantes de los 118 enlaces de la C2 con los autobuses a Alcoi
        + 475
        + 20  # los regionales de Valladolid a Santander
        + 61  # regionales del Ebro y Navarra sin el plan alternativo del Jalón
        + 4  # los Intercity de Miranda de Ebro a Bilbao
        + 4  # variantes que siguen en tren a uno de los lados del corte de Haro
        + 42  # regionales en la línea de Huelva que no se cuentan en otras líneas
        + 6  # los Intercity de Vitoria a San Sebastián que añade Vitoria–Irún
        + 56  # trenes de Proximidad de Cartagena
        + 19  # regresos de Cerbère a Portbou
        + 10  # los trenes que empiezan o acaban en Cercedilla
        + 48  # Valladolid – Venta de Baños y los dos accesos de Palencia
        + 4  # 18214 y 18215
        + 14  # regionales por Quintana y 37188
        + 28  # viajes nuevos por Monforte de Lemos
        + 22  # regionales por Betanzos
        + 8  # cuatro regionales por sentido en la 740
        + 10  # seis viajes de Llanes y cuatro de Santander en la 770
        + 8  # seis de Santander y dos de León en la 780
        + 1  # de Ourense a Guillarei
    )
    assert await conn.fetchval("SELECT count(*) FROM services") == 626 + 625 + 2 * (
        37
        + 555
        + 8
        + 13
        + 465
        + 92
        + 175
        + 661
        + 409
        + 66
        + 33
        + 77
        + 293
        + 6  # regionales por O Carballiño
        + 4  # dos variantes por sentido de Cáceres a Valencia de Alcántara
        + 16  # los 17815, 17817 y 17823 de Mérida y Zafra
        + 16  # Villarrubia y Palma del Río, sin repetir el tren de Cádiz
        + 168  # 145 regionales, 13 Alvia y 10 AVE al incorporar Cádiz
        + 114
        + 115
        + 117
        + 63
        + 54  # Zaragoza y Caspe
        + 307  # sin las 119 variantes de los 118 enlaces de la C2 con los autobuses a Alcoi
        + 475
        + 20  # los regionales de Valladolid a Santander
        + 61  # regionales del Ebro y Navarra sin el plan alternativo del Jalón
        + 4  # los Intercity de Miranda de Ebro a Bilbao
        + 4  # variantes que siguen en tren a uno de los lados del corte de Haro
        + 42  # regionales en la línea de Huelva que no se cuentan en otras líneas
        + 6  # los Intercity de Vitoria a San Sebastián que añade Vitoria–Irún
        + 56  # trenes de Proximidad de Cartagena
        + 19  # regresos de Cerbère a Portbou
        + 10  # los trenes que empiezan o acaban en Cercedilla
        + 48  # Valladolid – Venta de Baños y los dos accesos de Palencia
        + 4  # 18214 y 18215
        + 14  # regionales por Quintana y 37188
        + 28  # viajes nuevos por Monforte de Lemos
        + 22  # regionales por Betanzos
        + 8  # cuatro regionales por sentido en la 740
        + 10  # seis viajes de Llanes y cuatro de Santander en la 770
        + 8  # seis de Santander y dos de León en la 780
        + 1  # de Ourense a Guillarei
        + 6  # pasos por la otra vía de Asturias, separados en su fecha
    )


@requires_db
@in_db
async def test_import_all_takes_several_files_and_drops_undeclared_datasets(
    conn: asyncpg.Connection, two_datasets: dict[str, Any], tmp_path: Path
) -> None:
    from oniel.importing import run_import_all

    def feed(path: Path, day: dt.date) -> FeedSpec:
        return FeedSpec(
            file=str(path),
            source_id=FEED_SOURCE_ID,
            operator_id=FEED_OPERATOR_ID,
            trip_changes=next(
                f.trip_changes for f in load_feeds(SOURCES) if DATA_DIR / f.file == FEED
            ),
            retrieved_on=day,
        )

    async def run(feeds: list[FeedSpec], snapshot_dir: Path | None) -> dict[str, Any]:
        return await run_import_all(
            conn,
            specs=SPECS,
            sources=SOURCES,
            feeds=feeds,
            data_dir=DATA_DIR,
            snapshot_dir=snapshot_dir,
        )

    both = [feed(FEED, dt.date(2026, 11, 8)), feed(two_datasets["newer"], dt.date(2026, 11, 20))]
    from oniel.gtfs import importer

    with (
        patch.object(importer, "analyze_passes", wraps=importer.analyze_passes) as stats,
        patch.object(importer, "load_line_model", wraps=importer.load_line_model) as models,
    ):
        result = await run(both, tmp_path)
        assert models.await_count == len(SPECS)
        stats.assert_awaited_once_with(conn)
    assert [g["dataset"]["id"] for g in result["gtfs"]] == [FEED_DATASET_ID, NEWER_ID]
    # los 409 del final son los de las cuatro líneas de Extremadura que no estaban en otra
    assert [g["trips_imported"] for g in result["gtfs"]] == [
        626
        + 6  # pasos por la otra vía de Asturias, separados en su fecha
        + 37
        + 555
        + 8
        + 13
        + 465
        + 92
        + 175
        + 661
        + 409
        + 66
        + 33
        + 77
        + 293
        + 6  # regionales por O Carballiño
        + 4  # dos variantes por sentido de Cáceres a Valencia de Alcántara
        + 16  # los 17815, 17817 y 17823 de Mérida y Zafra
        + 16  # Villarrubia y Palma del Río, sin repetir el tren de Cádiz
        + 168  # 145 regionales, 13 Alvia y 10 AVE al incorporar Cádiz
        + 114
        + 115
        + 117
        + 63
        + 54  # Zaragoza y Caspe
        + 307  # sin las 119 variantes de los 118 enlaces de la C2 con los autobuses a Alcoi
        + 475
        + 20  # los regionales de Valladolid a Santander
        + 61  # regionales del Ebro y Navarra sin el plan alternativo del Jalón
        + 4  # los Intercity de Miranda de Ebro a Bilbao
        + 4  # variantes que siguen en tren a uno de los lados del corte de Haro
        + 42  # regionales en la línea de Huelva que no se cuentan en otras líneas
        + 6  # los Intercity de Vitoria a San Sebastián
        + 56  # trenes de Proximidad de Cartagena
        + 19  # regresos de Cerbère a Portbou
        + 10  # los trenes que empiezan o acaban en Cercedilla
        + 48  # Valladolid – Venta de Baños y los dos accesos de Palencia
        + 4  # 18214 y 18215
        + 14  # regionales por Quintana y 37188
        + 28  # viajes nuevos por Monforte de Lemos
        + 22  # regionales por Betanzos
        + 8  # cuatro regionales por sentido en la 740
        + 10  # seis viajes de Llanes y cuatro de Santander en la 770
        + 8  # seis de Santander y dos de León en la 780
        + 1,  # de Ourense a Guillarei
        625
        + 37
        + 555
        + 8
        + 13
        + 465
        + 92
        + 175
        + 661
        + 409
        + 66
        + 33
        + 77
        + 293
        + 6  # regionales por O Carballiño
        + 4  # dos variantes por sentido de Cáceres a Valencia de Alcántara
        + 16  # los 17815, 17817 y 17823 de Mérida y Zafra
        + 16  # Villarrubia y Palma del Río, sin repetir el tren de Cádiz
        + 168  # 145 regionales, 13 Alvia y 10 AVE al incorporar Cádiz
        + 114
        + 115
        + 117
        + 63
        + 54  # Zaragoza y Caspe
        + 307  # sin las 119 variantes de los 118 enlaces de la C2 con los autobuses a Alcoi
        + 475
        + 20  # los regionales de Valladolid a Santander
        + 61  # regionales del Ebro y Navarra sin el plan alternativo del Jalón
        + 4  # los Intercity de Miranda de Ebro a Bilbao
        + 4  # variantes que siguen en tren a uno de los lados del corte de Haro
        + 42  # regionales en la línea de Huelva que no se cuentan en otras líneas
        + 6  # los Intercity de Vitoria a San Sebastián
        + 56  # trenes de Proximidad de Cartagena
        + 19  # regresos de Cerbère a Portbou
        + 10  # los trenes que empiezan o acaban en Cercedilla
        + 48  # Valladolid – Venta de Baños y los dos accesos de Palencia
        + 4  # 18214 y 18215
        + 14  # regionales por Quintana y 37188
        + 28  # viajes nuevos por Monforte de Lemos
        + 22  # regionales por Betanzos
        + 8  # cuatro regionales por sentido en la 740
        + 10  # seis viajes de Llanes y cuatro de Santander en la 770
        + 8  # seis de Santander y dos de León en la 780
        + 6  # pasos por la otra vía de Asturias, separados en su fecha
        + 1,  # de Ourense a Guillarei
    ]
    assert result["datasets_removed"] == []
    # la instantánea lleva el estado actual (el conjunto activo) y un recuento compacto por conjunto
    coverage = json.loads((tmp_path / "coverage.json").read_text(encoding="utf-8"))
    assert [d["id"] for d in coverage["datasets"]] == [NEWER_ID]
    # el estado actual va repartido en un fichero por línea
    lines = [json.loads(p.read_text(encoding="utf-8")) for p in (tmp_path / "lines").glob("*.json")]
    assert {d["date"] for d in lines} == {REFERENCE.isoformat()}
    current = {
        "date": REFERENCE.isoformat(),
        "counts": {k: v for d in lines for k, v in d["counts"].items() if v},
    }
    history = {
        p.parent.name: json.loads(p.read_text(encoding="utf-8"))
        for p in (tmp_path / "historico").glob("*/segment-counts.json")
    }
    assert set(history) == {FEED_DATASET_ID, NEWER_ID}
    assert history[FEED_DATASET_ID]["counts"] == two_datasets["before"]
    assert history[NEWER_ID]["counts"] == current["counts"]
    assert history[NEWER_ID]["date"] == current["date"] == REFERENCE.isoformat()
    # y, por tramo y por nodo, los trenes de cada conjunto: lo que compara la ficha
    by_segment = json.loads(
        (
            tmp_path
            / "historico"
            / "segments"
            / f"{two_datasets['segment_id']}.json".replace(":", "--")
        ).read_text(encoding="utf-8")
    )
    assert by_segment["id"] == two_datasets["segment_id"]
    assert [(p["dataset_id"], p["date"]) for p in by_segment["points"]] == [
        (FEED_DATASET_ID, REFERENCE.isoformat()),
        (NEWER_ID, REFERENCE.isoformat()),
    ]
    first, second = (p["trains"] for p in by_segment["points"])
    assert second == first - 1
    # un conjunto que deja de estar declarado se retira, también de la instantánea
    result = await run(both[:1], tmp_path)
    assert result["datasets_removed"] == [NEWER_ID]
    assert await conn.fetchval("SELECT count(*) FROM services") == (
        626
        + 6  # pasos por la otra vía de Asturias, separados en su fecha
        + 37
        + 555
        + 8
        + 13
        + 465
        + 92
        + 175
        + 661
        + 409
        + 66
        + 33
        + 77
        + 293
        + 6  # regionales por O Carballiño
        + 4  # dos variantes por sentido de Cáceres a Valencia de Alcántara
        + 16  # los 17815, 17817 y 17823 de Mérida y Zafra
        + 16  # Villarrubia y Palma del Río, sin repetir el tren de Cádiz
        + 168  # 145 regionales, 13 Alvia y 10 AVE al incorporar Cádiz
        + 114
        + 115
        + 117
        + 63
        + 54  # Zaragoza y Caspe
        + 307  # sin las 119 variantes de los 118 enlaces de la C2 con los autobuses a Alcoi
        + 475
        + 20  # los regionales de Valladolid a Santander
        + 61  # regionales del Ebro y Navarra sin el plan alternativo del Jalón
        + 4  # los Intercity de Miranda de Ebro a Bilbao
        + 4  # variantes que siguen en tren a uno de los lados del corte de Haro
        + 42  # regionales en la línea de Huelva que no se cuentan en otras líneas
        + 6  # los Intercity de Vitoria a San Sebastián que añade Vitoria–Irún
        + 56  # trenes de Proximidad de Cartagena
        + 19  # regresos de Cerbère a Portbou
        + 10  # los trenes que empiezan o acaban en Cercedilla
        + 48  # Valladolid – Venta de Baños y los dos accesos de Palencia
        + 4  # 18214 y 18215
        + 14  # regionales por Quintana y 37188
        + 28  # viajes nuevos por Monforte de Lemos
        + 22  # regionales por Betanzos
        + 8  # cuatro regionales por sentido en la 740
        + 10  # seis viajes de Llanes y cuatro de Santander en la 770
        + 8  # seis de Santander y dos de León en la 780
        + 1  # de Ourense a Guillarei
    )
    assert sorted(p.name for p in (tmp_path / "historico").iterdir()) == sorted(
        [FEED_DATASET_ID, "nodes", "segments"]
    )
    by_segment = json.loads(
        (
            tmp_path
            / "historico"
            / "segments"
            / f"{two_datasets['segment_id']}.json".replace(":", "--")
        ).read_text(encoding="utf-8")
    )
    assert [p["dataset_id"] for p in by_segment["points"]] == [FEED_DATASET_ID]


@requires_db
@in_db
async def test_history_distinguishes_identical_checks_corrections_and_removals(
    conn: asyncpg.Connection,
) -> None:
    from oniel.gtfs.history import PendingImport, read_stats, record_checks
    from oniel.gtfs.importer import _write_rows

    columns = [
        "dataset_id",
        "service_id",
        "seq",
        "stop_id",
        "stop_name",
        "arrival_s",
        "departure_s",
        "pickup_type",
        "drop_off_type",
    ]
    first = ("a", "1", 1, "X", "Una", 60, 120, None, 1)
    last = ("a", "1", 2, "Y", "Dos", 180, 240, 1, None)
    stats: dict[str, Any] = {"dataset": {"reused": True, "id": "a", "sha256": "abc"}, "lines": {}}
    checked: list[int] = []

    async def load(rows: list[tuple[Any, ...]], info: dict[str, Any] = stats) -> int | None:
        entry = PendingImport("test", "version", info)
        await _write_rows(
            conn,
            "service_stops",
            dataset_id="a",
            records=rows,
            columns=columns,
            reused=True,
            history=entry,
        )
        await entry.finish(conn, checked)
        return entry.run_id

    before = await conn.fetchval("SELECT count(*) FROM import_runs")
    assert isinstance(before, int)
    with pytest.raises(RuntimeError, match="deshacer la comprobación"):
        async with conn.transaction():
            await conn.execute(
                "CREATE TEMP TABLE service_stops (LIKE public.service_stops INCLUDING ALL) ON COMMIT DROP"
            )
            # Una consulta preparada puede seguir apuntando a la tabla pública
            # si ya existía el esquema temporal cuando se preparó.
            await conn.reload_schema_state()
            original = await load([first, last])
            assert original is not None
            assert await load([first, last]) is None
            assert checked == [original]
            changed = await load([(*first[:6], 130, *first[7:]), last])
            assert changed is not None and changed != original
            assert await read_stats(conn, changed) == stats
            assert await load([(*first[:6], 130, *first[7:]), last]) is None
            assert checked == [original, changed]
            await record_checks(conn, checked, "firma")
            check = await conn.fetchval(
                "SELECT stats FROM import_runs WHERE command='check gtfs' ORDER BY id DESC LIMIT 1"
            )
            assert check == {"verified_runs": [original, changed], "fingerprint": "firma"}
            assert await load([last]) is not None
            assert await load([]) is not None
            revised = stats | {"lines": {"nueva": {"pasos": 0}}}
            updated = await load([], revised)
            assert updated is not None and await read_stats(conn, updated) == revised
            assert checked == [original, changed]
            assert await conn.fetchval("SELECT count(*) FROM import_runs") == before + 6
            with pytest.raises(ValueError, match="dos veces"):
                await record_checks(conn, [original, original], "firma")
            raise RuntimeError("deshacer la comprobación")
    assert await conn.fetchval("SELECT count(*) FROM import_runs") == before


@requires_db
@in_db
async def test_history_writes_a_service_header_only_after_its_new_import(
    conn: asyncpg.Connection,
) -> None:
    from oniel.gtfs.history import PendingImport
    from oniel.gtfs.importer import _write_rows

    with pytest.raises(RuntimeError, match="deshacer la carga"):
        async with conn.transaction():
            # PostgreSQL exige que ambas tablas de una FK temporal lo sean.
            await conn.execute(
                "CREATE TEMP TABLE import_runs (LIKE public.import_runs INCLUDING ALL) ON COMMIT DROP"
            )
            await conn.execute("""CREATE TEMP TABLE services (
                dataset_id text, id text, train_number text,
                import_run_id int NOT NULL REFERENCES import_runs(id),
                PRIMARY KEY (dataset_id,id)
            ) ON COMMIT DROP""")
            stats: dict[str, Any] = {
                "dataset": {"reused": True, "id": "a", "sha256": "cde"},
                "lines": {},
            }
            # La conexión también se ha usado con las tablas permanentes.
            await conn.reload_schema_state()
            entry = PendingImport("test", "v2", stats)
            await _write_rows(
                conn,
                "services",
                dataset_id="a",
                records=[("a", "uno", "00530", None), ("a", "dos", "00533", None)],
                columns=["dataset_id", "id", "train_number", "import_run_id"],
                reused=True,
                history=entry,
            )
            assert entry.run_id is not None
            assert (
                await conn.fetchval(
                    "SELECT count(*) FROM services WHERE import_run_id=$1", entry.run_id
                )
                == 2
            )
            raise RuntimeError("deshacer la carga")


@requires_db
@in_db
async def test_corregir_el_calendario_conserva_los_hijos_del_mismo_tren(
    conn: asyncpg.Connection,
) -> None:
    from oniel.gtfs.history import PendingImport
    from oniel.gtfs.importer import _write_rows

    async def load(rows: list[tuple[Any, ...]]) -> int | None:
        stats: dict[str, Any] = {
            "dataset": {"reused": True, "id": "a", "sha256": "abc"},
            "lines": {},
        }
        entry = PendingImport("test", "v2", stats)
        await _write_rows(
            conn,
            "services",
            dataset_id="a",
            records=rows,
            columns=["dataset_id", "id", "valid_from", "train_number", "import_run_id"],
            reused=True,
            history=entry,
        )
        return entry.run_id

    with pytest.raises(RuntimeError, match="deshacer la carga"):
        async with conn.transaction():
            await conn.execute("""
                CREATE TEMP TABLE import_runs (LIKE public.import_runs INCLUDING ALL) ON COMMIT DROP;
                CREATE TEMP TABLE services (
                    dataset_id text, id text, valid_from date, train_number text,
                    import_run_id int NOT NULL REFERENCES import_runs(id),
                    PRIMARY KEY (dataset_id,id)
                ) ON COMMIT DROP;
                CREATE TEMP TABLE pasos (
                    dataset_id text, service_id text, tramo text,
                    FOREIGN KEY (dataset_id, service_id)
                        REFERENCES services(dataset_id, id) ON DELETE CASCADE
                ) ON COMMIT DROP;
            """)
            await conn.reload_schema_state()
            first = ("a", "uno", dt.date(2026, 12, 19), "04110", None)
            old = ("a", "dos", dt.date(2026, 12, 19), "04140", None)
            fixed = ("a", "uno", dt.date(2026, 12, 21), "04110", None)
            added = ("a", "tres", dt.date(2026, 12, 20), "04140", None)
            before = await load([first, old])
            await conn.execute("INSERT INTO pasos VALUES ('a','uno','x'), ('a','dos','y')")
            # No se debe aceptar la misma clave dos veces, aunque ya existiera.
            for duplicate in [first, added]:
                with pytest.raises(asyncpg.UniqueViolationError):
                    async with conn.transaction():
                        await load([duplicate, duplicate])
                assert await conn.fetchval("SELECT count(*) FROM pasos") == 2

            assert await load([old, first]) is None
            after = await load([added, fixed])
            assert before is not None and after is not None and before != after
            assert await conn.fetchval("SELECT array_agg(tramo) FROM pasos") == ["x"]
            assert (
                await conn.fetchval("SELECT count(*) FROM services WHERE import_run_id=$1", after)
                == 2
            )
            assert await conn.fetchval("SELECT valid_from FROM services WHERE id='uno'") == fixed[2]
            assert await load([fixed, added]) is None
            assert await load([]) is not None
            assert await conn.fetchval("SELECT count(*) FROM pasos") == 0
            raise RuntimeError("deshacer la carga")


@requires_db
@in_db
async def test_la_e1_solo_comparte_clave_al_ampliar_su_unico_recorte(
    conn: asyncpg.Connection,
) -> None:
    from oniel.domain.availability import E1_498, E1_506, EUSKOTREN_440, EUSKOTREN_473
    from oniel.gtfs.importer import upsert_dataset

    clave = "euskotren-e1-gtfs-2026-12-20"

    async def recorte(dia: int, sha: str, unico: bool = True) -> tuple[str, bool]:
        return await upsert_dataset(
            conn,
            source_id="euskotren-e1-gtfs",
            operator_id="euskotren",
            file=f"raw/euskotren/gtfs_euskotren_e1_2026-12-{dia}.zip",
            sha256=sha,
            retrieved_on=dt.date(2026, 12, dia),
            valid_from=dt.date(2026, 12, 19),
            valid_to=dt.date(2027, 1, 24),
            limits=(),
            sole_extract=unico,
        )

    for caso in ("nueva", "ampliar", "dos", "otra", "anterior"):
        tr = conn.transaction()
        await tr.start()
        try:
            if caso == "nueva":
                assert await recorte(21, E1_506) == (clave, False)
            else:
                anterior = E1_498 if caso != "anterior" else "a" * 64
                assert await recorte(20, anterior) == (clave, False)
                if caso == "ampliar":
                    assert await recorte(21, E1_506) == (clave, True)
                else:
                    actual = E1_506 if caso != "otra" else "b" * 64
                    nueva, reusada = await recorte(21, actual, caso != "dos")
                    assert not reusada and nueva != clave
                    assert (
                        await conn.fetchval("SELECT sha256 FROM datasets WHERE id=$1", clave)
                        == anterior
                    )
                    continue
            assert await recorte(21, E1_506) == (clave, True)
            fila = await conn.fetchrow(
                "SELECT sha256, retrieved_on, file FROM datasets WHERE id=$1", clave
            )
            assert fila is not None
            assert tuple(fila) == (
                E1_506,
                dt.date(2026, 12, 21),
                "raw/euskotren/gtfs_euskotren_e1_2026-12-21.zip",
            )
            # La nueva publicación mantiene el recorte de los días 19 a 21.
            nueva = "euskotren-e1-gtfs-2026-12-22"
            for repetida in (False, True):
                assert await upsert_dataset(
                    conn,
                    source_id="euskotren-e1-gtfs",
                    operator_id="euskotren",
                    file="raw/euskotren/gtfs_euskotren_regionales_2026-12-22.zip",
                    sha256=EUSKOTREN_440,
                    retrieved_on=dt.date(2026, 12, 22),
                    valid_from=dt.date(2026, 12, 22),
                    valid_to=dt.date(2027, 1, 31),
                    limits=(),
                    sole_extract=False,
                ) == (nueva, repetida)
            assert dict(
                await conn.fetch(
                    "SELECT id, sha256 FROM datasets WHERE source_id='euskotren-e1-gtfs'"
                )
            ) == {clave: E1_506, nueva: EUSKOTREN_440}
            enero = "euskotren-e1-gtfs-2026-12-23"
            for repetida in (False, True):
                assert await upsert_dataset(
                    conn,
                    source_id="euskotren-e1-gtfs",
                    operator_id="euskotren",
                    file="raw/euskotren/gtfs_euskotren_regionales_2026-12-23.zip",
                    sha256=EUSKOTREN_473,
                    retrieved_on=dt.date(2026, 12, 23),
                    valid_from=dt.date(2026, 12, 23),
                    valid_to=dt.date(2027, 1, 31),
                    limits=(),
                    sole_extract=False,
                ) == (enero, repetida)
            assert dict(
                await conn.fetch(
                    "SELECT id, sha256 FROM datasets WHERE source_id='euskotren-e1-gtfs'"
                )
            ) == {clave: E1_506, nueva: EUSKOTREN_440, enero: EUSKOTREN_473}
        finally:
            await tr.rollback()
