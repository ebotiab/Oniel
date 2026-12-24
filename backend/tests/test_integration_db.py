"""Pruebas con PostgreSQL: importación repetible y API. Requieren ONIEL_TEST_DATABASE_URL."""

from __future__ import annotations

import datetime as dt
import json
import threading
from collections import Counter
from collections.abc import AsyncIterator, Iterator
from pathlib import Path
from typing import Any

import asyncpg
import httpx
import pytest
import pytest_asyncio
from asgi_lifespan import LifespanManager
from conftest import (
    DATA_DIR,
    FEED,
    OUIGO_DATASET_ID,
    OUIGO_FEED,
    OUIGO_OPERATOR_ID,
    OUIGO_PRODUCT,
    OUIGO_SOURCE_ID,
    OUIGO_STOP_ID_PREFIX,
    SOURCES,
    SPEC,
    SPECS,
    count_round_trips,
    database_url_for_tests,
    requires_db,
)
from test_criticality import assert_alternatives_of_13_november_2026

from oniel.domain.schemas import AlternativesOut
from oniel.domain.station_closures import STATION_CLOSURES

LAV, CONV, MZCR, JAEN, LBMG, ALBACETE = (
    "lav-madrid-sevilla",
    "convencional-madrid-alcazar-cordoba",
    "manzanares-ciudad-real",
    "espeluy-jaen",
    "linares-baeza-moreda-granada",
    "alcazar-albacete",
)
SAN_JERONIMO = "enlace-san-jeronimo:bif-san-jeronimo-cambiador:bif-san-jeronimo"
LAV_MALAGA, LAV_GRANADA = "lav-cordoba-malaga", "lav-antequera-granada"
BCN = "lav-madrid-barcelona"
LAV_VALENCIA = "lav-madrid-valencia"
BYPASS_ZARAGOZA, BYPASS_LLEIDA = "baipas-zaragoza", "baipas-lleida"
LAV_ALICANTE = "lav-albacete-alicante"
LAV_MURCIA = "lav-monforte-murcia"
MEDITERRANEO = "valencia-castello-tarragona"
LAV_VALLADOLID = "lav-madrid-valladolid"
LAV_LEON = "lav-valladolid-leon"
LAV_OURENSE = "lav-olmedo-ourense"
LAV_BURGOS = "lav-venta-de-banos-burgos"
LEON_GIJON = "leon-oviedo-gijon"
BURGOS_VITORIA = "burgos-miranda-vitoria"
LAV_SANTIAGO = "lav-ourense-santiago"
EJE_ATLANTICO = "eje-atlantico"
SEVILLA_CADIZ = "sevilla-cadiz"
LAV_FIGUERES = "lav-barcelona-figueres"
TARRAGONA_BARCELONA = "tarragona-barcelona"
LINK_MONFORTE = "enlace-monforte-del-cid"
#: Las cuatro líneas de Extremadura: la convencional de Madrid a Plasencia, la de alta velocidad
#: de Plasencia a Badajoz, el ramal de Mérida y el trazado antiguo de Monfragüe a Cáceres.
MADRID_PLASENCIA, LAV_BADAJOZ, RAMAL_MERIDA, MONFRAGUE_CACERES = (
    "madrid-plasencia",
    "lav-plasencia-badajoz",
    "ramal-merida",
    "monfrague-caceres",
)
EXTREMADURA = [MADRID_PLASENCIA, LAV_BADAJOZ, RAMAL_MERIDA, MONFRAGUE_CACERES]
RULES = {
    "atocha-cercanias-ciudad-real-por-manzanares": 20,
}
#: La convencional incluye los trenes de Extremadura que la recorren de Atocha Cercanías
#: a la bifurcación Planetario: 260 con Leganés como primera parada y 7 regionales de Talavera de
#: la Reina que no paran allí y tienen Fuenlabrada.
EXTREMADURA_RULES = {
    "atocha-cercanias-leganes-linea-de-extremadura": 260,
    "atocha-cercanias-fuenlabrada-linea-de-extremadura": 7,
}
#: La alta velocidad Madrid – Sevilla tiene además las de los AVE que no paran en Madrid: los de
#: Barcelona entran por la bifurcación Los Gavilanes y los de Valencia, por la de Yeles.
#: Los directos de Madrid a Málaga, en la alta velocidad de Sevilla y en la de Málaga.
MALAGA_RULES = {"madrid-malaga-sin-paradas": 13}
CADIZ_RULES = {
    "madrid-sevilla-sin-paradas": 10,
    "cadiz-por-cordoba": 12,
    "cadiz-via-sevilla": 8,
    "madrid-jerez-sin-paradas": 5,
}
AWAY_RULES = {
    "huelva-con-parada-en-santa-justa": 4,
    "huelva-sin-parada-en-sevilla": 12,
    "barcelona-cordoba-sin-parar-en-madrid": 8,
    "barcelona-ciudad-real-sin-parar-en-madrid": 8,
    "valencia-ciudad-real-sin-parar-en-madrid": 4,
}
#: Reglas de la alta velocidad de Barcelona que encajan con el fichero de Renfe; la de los Ouigo
#: que siguen a Andalucía parando en Madrid solo encaja con el de Ouigo (4 viajes).
BCN_RULES = {
    "delicias-cambiador-tudela": 35,
    "plazas-regional-delicias-cambiador-transbordo-logrono": 5,
    "calatayud-tudela-por-plasencia-de-jalon": 24,
    "calatayud-pamplona-por-plasencia-de-jalon": 3,
    "madrid-tudela-por-plasencia-de-jalon": 53,
    "zaragoza-huesca": 11,
    "barcelona-cordoba-por-perales": 8,
    "barcelona-ciudad-real-por-perales": 8,
    "barcelona-cordoba-por-valencia": 14,
}
ANNOTATIONS = DATA_DIR / "curated" / "anotaciones.json"
LAV_CUT = "lav-madrid-andalucia-2026-10-28"
WORKS_CUT = "convencional-obras-autopista-ferroviaria-2026-09-06"
TUNNELS_PROJECT = "proyecto-galibo-tuneles-venta-de-cardenas-montoro"
#: Día en que se comprobaron las dos interrupciones iniciales: ambas estaban vigentes. Las pruebas
#: que dependen de la fecha usan este día, que no cambia aunque después se registre su final.
CHECKED = "2026-11-10"

pytestmark = [requires_db, pytest.mark.asyncio(loop_scope="module")]


@pytest.fixture(scope="module")
def dsn() -> str:
    url = database_url_for_tests()
    assert url is not None
    return url


@pytest_asyncio.fixture(loop_scope="module", scope="module")
async def imported(dsn: str) -> dict[str, Any]:
    from oniel.db.migrate import drop_everything, migrate
    from oniel.db.pool import connect
    from oniel.gtfs.importer import import_gtfs
    from oniel.network.annotations import import_annotations
    from oniel.network.importer import import_network
    from oniel.network.spec import load_feeds

    changes = next(f.trip_changes for f in load_feeds(SOURCES) if DATA_DIR / f.file == FEED)
    async with connect(dsn) as conn:
        await drop_everything(conn)
        await migrate(conn)
        net1 = [await import_network(conn, s, SOURCES, DATA_DIR) for s in SPECS]
        cuts1 = await import_annotations(conn, ANNOTATIONS, SOURCES, DATA_DIR)
        gtfs1 = await import_gtfs(
            conn,
            FEED,
            SPECS,
            source_id="renfe-gtfs-av-ld-md",
            operator_id="renfe",
            data_dir=DATA_DIR,
            trip_changes=changes,
        )
        ouigo1 = await import_gtfs(
            conn,
            OUIGO_FEED,
            SPECS,
            source_id=OUIGO_SOURCE_ID,
            operator_id=OUIGO_OPERATOR_ID,
            data_dir=DATA_DIR,
            product=OUIGO_PRODUCT,
            stop_id_prefix=OUIGO_STOP_ID_PREFIX,
        )
        # repetir la importación debe dejar exactamente el mismo estado
        net2 = [await import_network(conn, s, SOURCES, DATA_DIR) for s in SPECS]
        cuts2 = await import_annotations(conn, ANNOTATIONS, SOURCES, DATA_DIR)
        gtfs2 = await import_gtfs(
            conn,
            FEED,
            SPECS,
            source_id="renfe-gtfs-av-ld-md",
            operator_id="renfe",
            data_dir=DATA_DIR,
            trip_changes=changes,
        )
        ouigo2 = await import_gtfs(
            conn,
            OUIGO_FEED,
            SPECS,
            source_id=OUIGO_SOURCE_ID,
            operator_id=OUIGO_OPERATOR_ID,
            data_dir=DATA_DIR,
            product=OUIGO_PRODUCT,
            stop_id_prefix=OUIGO_STOP_ID_PREFIX,
        )
        counts = {
            t: await conn.fetchval(f"SELECT count(*) FROM {t}")
            for t in (
                "lines",
                "nodes",
                "segments",
                "services",
                "service_dates",
                "service_stops",
                "service_segment_passes",
                "import_runs",
                "annotations",
                "datasets",
            )
        }
    return {
        "net": (net1, net2),
        "gtfs": (gtfs1, gtfs2),
        "ouigo": (ouigo1, ouigo2),
        "interruptions": (cuts1, cuts2),
        "counts": counts,
    }


async def test_import_is_repeatable(imported: dict[str, Any]) -> None:
    net1, net2 = imported["net"]
    gtfs1, gtfs2 = imported["gtfs"]
    assert net1 == net2
    # Los viajes son ya uno por número de tren y día: el fichero trae 6.841 y quedan 204 números de tren
    # repetidos algún día, que al leerlo se juntan (``oniel.gtfs.variants``).
    # 311 viajes en la LAV y 310 en la convencional antes de añadir los de Extremadura.
    # Los 20 Intercity que llegan o salen por Manzanares cuentan en las dos.
    # Los 144 de Manzanares a Ciudad Real ya estaban en la convencional. En el ramal
    # de Jaén no hay trenes. Los autobuses no aportan viajes ni pasos en la red.
    # De los 22 de Linares-Baeza a Granada, 12 Alvia ya estaban en la LAV.
    # De los 142 de la línea de Alcázar de San Juan a Albacete, 127 ya estaban en la convencional
    # y 15 solo paran en ella una vez (Regional Exprés entre Alcázar de San Juan y Valencia).
    # Antes de separar las variantes de Haro, la LAV de Barcelona añade 571 viajes.
    # De ellos ya estaban en otra línea 16, los Alvia
    # Barcelona – València – Alcázar de San Juan – Almuradiel, que recorren también la convencional,
    # y los AVE de Barcelona a Andalucía de las líneas de Málaga y Granada.
    # y 8 más que solo recorren la alta velocidad Madrid – Sevilla sin parar en Madrid: 4 Avant de
    # Sevilla a Córdoba y 4 AVE de Valencia a Sevilla
    assert gtfs1["trips_in_feed"] == 6841 and gtfs1["merged_train_numbers"] == 204
    # Y 13 directos de Madrid a Málaga, que no paran en Córdoba y entran por una regla de
    # recorrido en la alta velocidad de Sevilla y en la de Málaga.
    # De los 469 de la línea de Madrid a Valencia, 465 no pasan por ninguna otra línea cargada; los
    # otros 4 son los AVE de Valencia a Sevilla, que ya cuentan en la línea de Sevilla.
    # Con la línea de Albacete a Alicante entran 92 más: los 72 Avant de Alicante a Murcia y los
    # 20 AVE de Madrid a Murcia sin parada hasta Elche AV, que no paran en ninguna estación
    # cargada y cuentan también en la de Valencia por una regla de recorrido (469 + 20 = 489).
    # Sus otros 215 viajes ya estaban en la de Valencia: la dejan en la bifurcación de Albacete.
    # Los seis autobuses de Teruel no prestan servicio ferroviario entre València y Sagunt.
    # De los 247 de la línea de Valencia a Camp de Tarragona, 175 no pasan por ninguna otra: los
    # otros 72 siguen por la alta velocidad de Barcelona o por la de Valencia, o son el Alvia de
    # Barcelona a Almuradiel, que ya contaba en la convencional.
    # Las cuatro líneas de Extremadura traen 267, 330, 198 y 13 viajes, que son 425 distintos:
    # casi todos recorren más de una. De ellos, 409 no estaban; los otros 16 son los Media
    # Distancia de Alcázar de San Juan a Badajoz por Ciudad Real, que ya recorren la convencional
    # y la de Manzanares y aquí entran por Mérida. Otros 267 de los 425 salen de Madrid-Atocha
    # Cercanías y cuentan también en el primer tramo de la convencional por dos reglas de
    # recorrido (310 + 267 = 577), sin sumar viajes: son los mismos.
    # Con la de Madrid a Valladolid entran 661: sus 761 viajes menos los 100 que cruzan Madrid y
    # siguen a Levante, que ya estaban en la de Valencia.
    # Con la de Valladolid a León entran 60, los Media Distancia que empiezan o acaban en
    # Valladolid y van por la alta velocidad: de sus 381 viajes, 315 ya estaban en la de Madrid a
    # Valladolid y 6, los Alvia de Barcelona a León y Galicia, en la de Barcelona. Eran 66 con
    # los 6 regionales de Valladolid a Burgos y Miranda de Ebro, que van por la línea
    # convencional y entran ahora con la de Burgos a Vitoria
    trips = 311 + 310 - 20 + 10 + 15 + 37 + 571 - 16 + 8 + 13 + 465 + 92 + 175 + 661 + 425 - 16
    trips += 60
    # En València – Alicante por Xàtiva quedan fuera las 119 variantes de la C2 con
    # los autobuses a Alcoi. Otros 130 viajes ya estaban en otra línea.
    trips += 307
    # Con la de Madrid a Valladolid por Ávila entran 475: los regionales y Media Distancia de Madrid a
    # Ávila, Salamanca, Valladolid y León, los de Madrid a Segovia por Villalba y los de Valladolid a
    # Medina del Campo, Salamanca y Puebla de Sanabria. Los otros 27 de sus 502 viajes ya estaban en
    # la de Burgos a Vitoria: los de Madrid-Príncipe Pío a Vitoria e Irún y los de Salamanca a Zaragoza
    trips += 475
    # Con la de Palencia a Santander entran 20: los regionales de Valladolid a Santander, que van de
    # Valladolid a Palencia por la línea convencional. Los otros 45 de sus 65 viajes, los Alvia de
    # Madrid y de Alicante a Santander, ya estaban en las líneas de alta velocidad
    trips += 20
    # En el Ebro y Navarra, 190 viajes distintos. De ellos, 129 ya estaban en otra línea.
    # Se separan los 23 autobuses que antes se contaban entre Delicias y Casetas.
    trips += 61
    # Con la de Miranda de Ebro a Bilbao entran 4: los Intercity que el horario trae de Miranda de
    # Ebro a Bilbao por Llodio. Los otros 24 de sus 28 viajes, los Alvia de Madrid y de Barcelona,
    # ya estaban en otra línea
    trips += 4
    # La línea de Huelva añade 42 viajes. Las ofertas de Jaén que comparten
    # un regional por Lora del Río ya cuentan una sola vez con su número principal.
    # Llegan además 25 variantes de Cádiz por Los Naranjos, sin sumar otros trenes.
    assert gtfs1["lines"]["sevilla-huelva"]["trips"] == 196
    assert gtfs1["lines"]["sevilla-huelva"]["resolution"] == {"completa": 196}
    trips += 42
    # Se excluyen del túnel las doce combinaciones con Cercanías del plan de Sigüenza.
    recoletos = gtfs1["lines"]["enlace-atocha-chamartin"]
    assert (recoletos["trips"], recoletos["passes"]) == (129, {"publicado": 387})
    sol = gtfs1["lines"]["enlace-tunel-sol"]
    assert (sol["trips"], sol["passes"]) == (185, {"estimado": 370})
    # Seis viajes Intercity de Vitoria a San Sebastián; los otros 139 ya contaban en otras líneas.
    trips += 6
    trips += 56  # Proximidad de Cartagena. Los 52 pasantes ya estaban en València
    trips += 19  # solo Cerbère a Portbou. Las idas ya entraban en la 270
    trips += 10  # servicios con cabecera en Cercedilla
    # Con la de León a Gijón entran 33: los 25 regionales de León y de Valladolid a Gijón, que
    # suben el puerto de Pajares por la vía antigua, y 8 Media Distancia de León a Gijón. Los
    # otros 108 de sus 141 viajes ya estaban en la de Valladolid a León
    trips += 33
    # Con la de Burgos a Vitoria entran 83: los 6 de Valladolid a Burgos y Miranda de Ebro, que
    # ya no cuentan en la alta velocidad, y otros 77, los regionales de Miranda de Ebro a Vitoria, Altsasu,
    # Pamplona y San Sebastián, los de Madrid-Príncipe Pío a Vitoria e Irún, que llegan a Burgos
    # por la línea convencional, y los Intercity de Salamanca a Zaragoza por Pamplona. Los otros
    # 99 de sus 182 viajes ya estaban en las líneas de alta velocidad
    trips += 83
    # Al incorporar Cádiz con la LAV se suman 145 regionales, 13 Alvia de Madrid
    # que no paran en Córdoba y 10 AVE sin paradas entre Madrid y Sevilla.
    trips += 145 + 13 + 10
    # Con el ramal de Toledo entran 115 de sus 132 Avant: los 17 que siguen de Madrid a Cuenca y
    # Albacete ya estaban en la de Valencia. Los 11 AVE de Huesca ya estaban en la de Barcelona
    trips += 115
    assert gtfs1["lines"][BURGOS_VITORIA]["trips"] == 182
    assert gtfs1["lines"][BURGOS_VITORIA]["route_overrides"] == {
        "palencia-burgos-por-soto-de-cerrato": 6,
        "miranda-por-la-convencional-sin-paradas": 12,
        "cambiador-burgos-valladolid": 93,
    }
    trips += 48  # regionales por Venta de Baños que aún no recorrían una línea cargada
    trips += 4  # dos variantes por sentido de los regionales de Palencia a León
    trips += 11 + 3  # cinco regionales por Quintana y el 37188
    trips += 28  # viajes nuevos en la 810 y la 800 por Monforte
    trips += 22  # regionales de A Coruña por Betanzos
    trips += 1  # de Ourense a Guillarei, sin paso por el Sil
    # La edición de noviembre conserva los días sin obra. Las variantes con
    # transbordo por Haro solo cuentan en los tramos que siguen en tren.
    trips += 4
    haro = gtfs1["lines"]["logrono-miranda"]
    assert haro["trips"] == 30
    assert haro["passes"] == {"publicado": 30, "estimado": 60}
    # Con las dos de Galicia entran 293: los Avant de Ourense a Santiago y A Coruña y los
    # regionales de A Coruña a Vigo. Los de Madrid ya estaban en la línea de Olmedo a Ourense
    trips += 293
    trips += 6  # entre Ourense y O Carballiño o Santiago por la 822
    trips += 4  # regionales a Valencia de Alcántara
    trips += 16  # tres regionales entre Mérida y Zafra
    trips += 16  # Villarrubia y Palma del Río, sin repetir el tren de Cádiz
    trips += 8  # cuatro por sentido entre Ferrol y Ribadeo en la edición de noviembre
    trips += 10  # de Oviedo a Llanes y Santander en la misma edición
    trips += 8  # seis de Santander y dos de León por Aranguren
    assert gtfs1["lines"][LAV_SANTIAGO]["trips"] == 294
    assert gtfs1["lines"][EJE_ATLANTICO]["trips"] == 432
    for line_id in (LAV_SANTIAGO, EJE_ATLANTICO):
        assert gtfs1["lines"][line_id]["route_overrides"] == {"ourense-vilagarcia-sin-santiago": 10}
    assert gtfs1["lines"][SEVILLA_CADIZ]["trips"] == 170
    assert gtfs1["lines"][SEVILLA_CADIZ]["route_overrides"] == {
        "cordoba-por-la-alta-velocidad": 12,
        "cadiz-sin-paradas": 5,
    }
    # Con la de Barcelona a Figueres entran 114: los Avant de Barcelona a Figueres y los AVE de
    # Barcelona a Lyon. Los otros 94 de sus 208 viajes, los de Madrid y València y los de
    # Marsella, ya estaban en la línea de Madrid a Barcelona
    trips += 114
    assert gtfs1["lines"][LAV_FIGUERES]["trips"] == 208
    # Con la de Barcelona a Portbou entran sus 117 regionales: ninguno estaba en otra línea
    trips += 117
    assert gtfs1["lines"]["barcelona-girona-portbou"]["trips"] == 117
    franca = gtfs1["lines"]["barcelona-sants-franca"]
    assert franca["trips"] == 83
    assert franca["passes"] == {"publicado": 83, "estimado": 249}
    assert gtfs1["lines"][LAV_FIGUERES]["passes"] == {"estimado": 1094, "publicado": 208}
    assert gtfs1["lines"][LAV_FIGUERES]["route_overrides"] == {}
    tortosa = gtfs1["lines"]["tortosa-l-aldea"]
    assert tortosa["trips"] == 42
    assert tortosa["passes"] == {"estimado": 68, "publicado": 16}
    iberico = gtfs1["lines"]["portbou-iberico"]
    assert iberico["trips"] == 37
    assert iberico["passes"] == {"estimado": 37}
    assert gtfs1["lines"]["portbou-estandar"]["trips"] == 0
    salou = gtfs1["lines"]["salou-tarragona"]
    assert salou["trips"] == 6
    assert salou["passes"] == {"publicado": 6}
    perthus = gtfs1["lines"]["llers-frontera-pertus"]
    assert perthus["trips"] == 54
    assert perthus["passes"] == {"estimado": 108}
    assert perthus["route_overrides"] == {"figueres-perpinan": 54}
    # Con la de Tarragona a Barcelona por la costa entran 63: los regionales de Reus, Móra la Nova,
    # Caspe, Zaragoza, Lleida y Salou-Port Aventura. Los otros 28 de sus 91 viajes, los regionales e
    # Intercity que llegan por La Feredat, ya estaban en la línea de València
    trips += 63
    # Los dos corredores de Zaragoza comparten los regionales de Caspe.
    # Otros trenes ya figuraban en las líneas de Logroño o Tarragona.
    trips += 54
    tunel = gtfs1["lines"]["zaragoza-delicias-miraflores"]
    assert (tunel["trips"], tunel["train_numbers"]) == (90, 52)
    assert tunel["passes"] == {"publicado": 270}
    # Los trenes de Tardienta ya pasaban por el túnel de Zaragoza.
    monzon = gtfs1["lines"]["miraflores-tardienta-lleida"]
    assert (monzon["trips"], monzon["train_numbers"]) == (48, 24)
    assert monzon["passes"] == {"publicado": 60, "estimado": 454}
    huesca = gtfs1["lines"]["lav-zaragoza-huesca"]
    assert (huesca["trips"], huesca["train_numbers"]) == (39, 19)
    # Tras la división de la vía mixta, los tiempos en la bifurcación son estimados.
    assert huesca["passes"] == {"estimado": 39 * 2 + 11}
    canfranc = gtfs1["lines"]["canfranc-huesca"]
    assert (canfranc["trips"], canfranc["train_numbers"]) == (14, 6)
    assert canfranc["passes"] == {"publicado": 84, "estimado": 154}
    caspe = gtfs1["lines"]["miraflores-caspe-reus"]
    assert (caspe["trips"], caspe["train_numbers"]) == (18, 15)
    assert caspe["passes"] == {"publicado": 182, "estimado": 82}
    assert gtfs1["lines"][TARRAGONA_BARCELONA]["trips"] == 91
    assert gtfs1["lines"][TARRAGONA_BARCELONA]["passes"] == {"estimado": 209, "publicado": 394}
    assert gtfs1["lines"][TARRAGONA_BARCELONA]["route_overrides"] == {"lleida-por-valls": 8}
    assert gtfs1["lines"][LAV_VALENCIA]["trips"] == 489
    # 4.314 pasos hasta que la línea empezó en Madrid-Chamartín: sus 367 viajes de Chamartín
    # recorren además los dos tramos nuevos, el túnel y el acceso (4.314 + 2 × 367 = 5.048)
    assert gtfs1["lines"][LAV_VALENCIA]["passes"] == {"estimado": 5302}
    jesus = gtfs1["lines"]["enlace-jesus-joaquin-sorolla"]
    assert (jesus["trips"], jesus["train_numbers"]) == (17, 4)
    assert jesus["passes"] == {"estimado": 34}
    assert jesus["resolution"] == {"completa": 17}
    segovia = gtfs1["lines"]["villalba-segovia"]
    assert (segovia["trips"], segovia["train_numbers"]) == (103, 18)
    assert segovia["passes"] == {"publicado": 1207, "estimado": 185}
    assert segovia["resolution"] == {"completa": 103}
    pasillo = gtfs1["lines"]["enlace-pasillo-verde"]
    assert (pasillo["trips"], pasillo["train_numbers"], pasillo["passes"]) == (
        12,
        2,
        {"estimado": 36},
    )
    henares = gtfs1["lines"]["madrid-guadalajara"]
    assert (henares["trips"], henares["train_numbers"], henares["passes"]) == (0, 0, {})
    cambiador = gtfs1["lines"]["enlace-cambiador-plasencia-de-jalon"]
    assert (cambiador["trips"], cambiador["train_numbers"], cambiador["passes"]) == (
        80,
        20,
        {"estimado": 240},
    )
    jalon = gtfs1["lines"]["guadalajara-casetas"]
    # Solo los Intercity y Alvia que siguen del cambiador a Cabañas de Ebro.
    assert (jalon["trips"], jalon["train_numbers"], jalon["passes"]) == (80, 20, {"estimado": 80})
    grisen = gtfs1["lines"]["enlace-grisen"]
    assert (grisen["trips"], grisen["train_numbers"], grisen["passes"]) == (
        80,
        20,
        {"estimado": 80},
    )
    ebro = gtfs1["lines"]["zaragoza-castejon-logrono"]
    assert (ebro["trips"], ebro["train_numbers"]) == (189, 60)
    assert ebro["passes"] == {"publicado": 417, "estimado": 1650}
    for linea, viajes, numeros, pasos in (
        ("valladolid-burgos", 224, 58, {"publicado": 467, "estimado": 1180}),
        ("venta-de-banos-palencia", 232, 58, {"estimado": 651}),
        ("ramal-magaz", 59, 16, {"estimado": 73}),
        ("enlace-cambiador-villamuriel", 45, 10, {"estimado": 180}),
        ("enlace-cambiador-burgos", 99, 19, {"estimado": 396}),
        ("palencia-leon", 204, 40, {"estimado": 1364, "publicado": 122}),
        ("enlace-cambiador-vilecha", 108, 17, {"estimado": 216}),
        ("enlace-cambiador-clasificacion", 39, 9, {"estimado": 78}),
        ("enlace-quintana-raneros", 53, 15, {"estimado": 159}),
        ("villabona-aviles", 20, 2, {"estimado": 80}),
        ("astorga-ponferrada", 53, 15, {"estimado": 493, "publicado": 196}),
        ("ponferrada-monforte", 16, 8, {"estimado": 213, "publicado": 27}),
        ("monforte-ourense", 48, 18, {"estimado": 322, "publicado": 14}),
        ("monforte-lugo-coruna", 54, 22, {"estimado": 498, "publicado": 58}),
        ("betanzos-ferrol", 20, 10, {"estimado": 155, "publicado": 45}),
        ("ourense-vigo-guixar", 53, 19, {"estimado": 171, "publicado": 28}),
        ("angueira-vilagarcia", 66, 20, {"estimado": 212, "publicado": 118}),
        ("faxil-san-amaro", 6, 2, {"estimado": 12}),
        ("arcade-redondela", 49, 15, {"estimado": 294}),
        ("conv-ourense-santiago", 6, 6, {"estimado": 20, "publicado": 6}),
        ("medina-zamora-sanabria", 16, 2, {"estimado": 176, "publicado": 80}),
        ("caceres-valencia-de-alcantara", 4, 2, {"estimado": 8, "publicado": 8}),
        ("merida-zafra-los-rosales", 63, 11, {"estimado": 192, "publicado": 453}),
        ("zafra-huelva", 13, 4, {"publicado": 100, "estimado": 35}),
        ("cordoba-sevilla-convencional", 174, 52, {"publicado": 301, "estimado": 849}),
        ("ciudad-real-puertollano-merida", 52, 9, {"publicado": 300, "estimado": 428}),
        ("utrera-osuna-bobadilla", 38, 14, {"publicado": 76, "estimado": 374}),
        ("bobadilla-el-chorro-malaga", 26, 12, {"publicado": 35, "estimado": 121}),
        ("ferrol-ribadeo", 8, 8, {"publicado": 408}),
        ("ribadeo-pravia", 4, 4, {"publicado": 85, "estimado": 55}),
        ("pravia-trubia", 4, 4, {"publicado": 32, "estimado": 4}),
        ("oviedo-trubia", 4, 4, {"publicado": 28, "estimado": 8}),
        ("oviedo-llanes-santander", 10, 8, {"publicado": 394, "estimado": 52}),
        ("santander-bilbao-concordia", 8, 8, {"publicado": 177, "estimado": 77}),
        ("asuncion-aranguren", 2, 2, {"publicado": 92, "estimado": 8}),
        ("xativa-alcoi", 0, 0, {}),
        ("bobadilla-ronda-algeciras", 0, 0, {}),
        ("antequera-av-las-maravillas", 0, 0, {}),
        ("enlace-cambiador-antequera", 0, 0, {}),
        ("moreda-guadix-almeria", 22, 10, {"estimado": 130, "publicado": 24}),
        ("enlace-moreda", 22, 10, {"estimado": 22}),
        ("murcia-cartagena", 108, 23, {"estimado": 324, "publicado": 108}),
        ("alicante-elx-murcia", 89, 6, {"estimado": 813, "publicado": 344}),
        ("chinchilla-murcia", 0, 0, {}),
        ("rampa-pajares", 25, 3, {"estimado": 25, "publicado": 200}),
        ("variante-olloniego", 68, 12, {"estimado": 68}),
        ("villallana-ujo", 64, 10, {"estimado": 64}),
        ("la-isla-san-nicolas", 91, 13, {"estimado": 391, "publicado": 50}),
        ("enlace-bif-la-isla", 78, 11, {"estimado": 78}),
        ("enlace-montijo-este", 41, 5, {"estimado": 41}),
        ("enlace-montijo-oeste", 57, 7, {"estimado": 57}),
        ("enlace-cambiador-majarabique", 41, 13, {"estimado": 111}),
        ("guillarei-tui", 0, 0, {}),
        ("enlace-guillarei", 0, 0, {}),
    ):
        norte = gtfs1["lines"][linea]
        assert (norte["trips"], norte["train_numbers"], norte["passes"]) == (viajes, numeros, pasos)
    soria = gtfs1["lines"]["torralba-soria"]
    assert (soria["trips"], soria["train_numbers"], soria["passes"]) == (0, 0, {})
    teruel = gtfs1["lines"]["zaragoza-teruel-sagunt"]
    assert (teruel["trips"], teruel["train_numbers"], teruel["passes"]) == (0, 0, {})
    assert gtfs1["lines"][MEDITERRANEO]["trips"] == 247
    assert gtfs1["lines"][MEDITERRANEO]["passes"] == {"estimado": 4169, "publicado": 2107}
    assert gtfs1["lines"][MEDITERRANEO]["route_overrides"] == {
        "cambrils-vila-seca-por-la-feredat": 22,
        "castello-tarragona-por-la-feredat": 4,
        "l-aldea-tarragona-por-la-feredat": 2,
    }
    assert gtfs1["lines"][MADRID_PLASENCIA]["trips"] == 267
    assert gtfs1["lines"][MADRID_PLASENCIA]["passes"] == {"estimado": 2051, "publicado": 582}
    assert gtfs1["lines"][MADRID_PLASENCIA]["route_overrides"] == {
        "a-plasencia-desde-navalmoral": 37,
        "a-plasencia-desde-monfrague": 46,
        "plasencia-entre-monfrague-y-mirabel": 13,
    }
    assert gtfs1["lines"][LAV_BADAJOZ]["trips"] == 330
    # Garrovilla, Montijo, El Molino y Guadiana pertenecen a la 520. Los pasos entre
    # bifurcaciones de la 026 se estiman. El 17031 conserva los extremos confirmados.
    assert gtfs1["lines"][LAV_BADAJOZ]["passes"] == {"estimado": 2017}
    assert gtfs1["lines"][LAV_BADAJOZ]["resolution"] == {"completa": 330}
    assert gtfs1["lines"][LAV_BADAJOZ]["route_overrides"] == {
        "desde-plasencia-tras-navalmoral": 37,
        "desde-plasencia-tras-monfrague": 59,
        "por-guadiana": 34,
        "desde-el-molino": 16,
    }
    # a Mérida se entra por una bifurcación o por Aljucén, que no son estaciones: todo estimado
    assert gtfs1["lines"][RAMAL_MERIDA]["trips"] == 198
    assert gtfs1["lines"][RAMAL_MERIDA]["passes"] == {"estimado": 344}
    assert gtfs1["lines"][MONFRAGUE_CACERES]["trips"] == 13
    assert gtfs1["lines"][MONFRAGUE_CACERES]["passes"] == {"estimado": 26, "publicado": 26}
    assert gtfs1["lines"][RAMAL_MERIDA]["route_overrides"] == {}
    assert gtfs1["lines"][MONFRAGUE_CACERES]["route_overrides"] == {}
    assert gtfs1["lines"][LAV_LEON]["trips"] == 390
    assert gtfs1["lines"][LAV_LEON]["passes"] == {"estimado": 2807}
    assert gtfs1["lines"][LAV_LEON]["route_overrides"] == {
        "burgos-palencia-leon": 6,
        "por-vilecha-10600-15211": 8,
        "por-vilecha-14100-15122": 51,
        "villamuriel-aguilar": 28,
        "por-vilecha-14100-15203": 21,
        "por-vilecha-14100-15211": 12,
        "villamuriel-reinosa": 17,
        "por-vilecha-17000-15211": 4,
        "por-vilecha-10600-15203": 12,
        "clasificacion-veguellina": 3,
        "clasificacion-astorga": 6,
    }
    assert gtfs1["lines"][LAV_VALENCIA]["route_overrides"] == {
        "madrid-valencia-sin-parada": 62,
        "madrid-albacete-sin-parada": 31,
        "madrid-alicante-sin-parada": 27,
        "madrid-elche-sin-parada": 20,
    }
    assert gtfs1["lines"][LAV_ALICANTE]["trips"] == 307
    assert gtfs1["lines"][LAV_ALICANTE]["passes"] == {"estimado": 1979}
    # (la de los Ouigo de Albacete a Elche no encaja con ningún viaje de Renfe y no figura)
    assert gtfs1["lines"][LAV_ALICANTE]["route_overrides"] == {
        "madrid-albacete-sin-cuenca": 31,
        "madrid-alicante-sin-parada": 27,
        "madrid-elche-sin-parada": 20,
    }
    # La línea de Monforte del Cid a Murcia no añade viajes: sus 111 (los 72 Avant de Alicante a
    # Murcia, los 20 AVE de Madrid sin parada hasta Elche AV y los 19 que entran antes en Alicante)
    # ya estaban en la de Albacete a Alicante. Entre Elche AV y Murcia los tramos van de estación
    # a estación salvo donde hay un PAET o una bifurcación: 120 pasos son publicados.
    assert gtfs1["lines"][LAV_MURCIA]["trips"] == 111 + 108 + 37
    assert gtfs1["lines"][LAV_MURCIA]["passes"] == {"estimado": 677 + 108 + 256, "publicado": 120}
    # (la del AVE de Madrid-Puerta de Atocha a Murcia sin paradas no encaja con ningún viaje de
    # este fichero: está en el del 12 de noviembre)
    assert gtfs1["lines"][LAV_MURCIA]["route_overrides"] == {
        "madrid-elche-sin-parada": 20,
        "acceso-cartagena": 56,
        "elx-murcia-cartagena": 52,
        "acceso-desde-callosa-convencional": 37,
    }
    # la de Madrid a Valladolid: 761 viajes, 100 de ellos de los que siguen a Levante y ya estaban
    # en la de Valencia; de los que no paran en Segovia-Guiomar, cinco reglas
    assert gtfs1["lines"][LAV_VALLADOLID]["trips"] == 761
    assert gtfs1["lines"][LAV_VALLADOLID]["passes"] == {"estimado": 3409}
    assert gtfs1["lines"][LAV_VALLADOLID]["route_overrides"] == {
        "madrid-valladolid-sin-parada": 188,
        "madrid-leon-sin-parada": 4,
        "madrid-medina-sin-parada": 14,
        "madrid-vigo-por-zamora": 10,
        "madrid-zamora-sin-parada": 105,
        "madrid-ourense-sin-parada": 6,
    }
    trips += 6  # seis pasos por la otra vía de Asturias, separados en su fecha
    assert gtfs1["trips_imported"] == gtfs2["trips_imported"] == trips
    assert gtfs1["lines"][BCN]["trips"] == 578
    assert gtfs1["lines"][BCN]["route_overrides"] == BCN_RULES
    # ningún tramo de esa línea va de una estación a la siguiente (entre dos estaciones siempre
    # hay un PAET o una bifurcación), así que todos sus pasos son estimados. Serían 8.015 si el
    # tren que no para en Zaragoza o en Lleida figuraba por la estación; ahora va por el baipás
    assert gtfs1["lines"][BCN]["passes"] == {"estimado": 7179}
    # los baipases no eligen viajes: llevan los de la línea que no paran entre sus bifurcaciones
    assert gtfs1["lines"][BYPASS_ZARAGOZA] == {
        "trips": 97,
        "train_numbers": 23,
        "passes": {"estimado": 97},
        "resolution": {"completa": 97},
        "route_overrides": {},
    }
    assert gtfs1["lines"][BYPASS_LLEIDA]["trips"] == 224
    assert gtfs1["lines"][BYPASS_LLEIDA]["passes"] == {"estimado": 224}
    # Las dos líneas de alta velocidad de Córdoba a Granada traen 175 y 63 viajes. De ellos, 37 no
    # estaban: los Avant de Sevilla a Málaga y a Granada, los de Málaga a Granada y los AVE
    # de Barcelona a Málaga y a Granada, que no paran en Madrid.
    # La de Málaga, ya hasta Málaga-María Zambrano, suma a sus 175 los 13 directos de Madrid y
    # los 6 Avant de Málaga a Granada, que la recorren hasta la bifurcación Gobantes.
    assert gtfs1["lines"][LAV_MALAGA]["trips"] == 175 + 13 + 6
    assert gtfs1["lines"][LAV_MALAGA]["route_overrides"] == MALAGA_RULES | {
        "malaga-granada-por-gobantes": 6
    }
    assert gtfs1["lines"][LAV_GRANADA]["trips"] == 63
    assert gtfs1["lines"][LAV_MALAGA]["passes"] == {"estimado": 1226, "publicado": 68}
    assert gtfs1["lines"][LAV_GRANADA]["passes"] == {"estimado": 561}
    # En la alta velocidad Madrid – Sevilla, 311 paran en Córdoba y en Madrid y 47 la recorren sin
    # parar en Madrid: 27 Avant de Sevilla y 20 AVE de Barcelona y de Valencia. De esos 47, 31 ya
    # se importaban por las líneas de Málaga y de Granada y 16 son nuevos (4 Avant Sevilla – Córdoba,
    # 8 AVE Barcelona – Sevilla y 4 AVE Valencia – Sevilla). Y 36 no paran en Córdoba: 13 directos
    # de Madrid a Málaga y, desde la línea de Sevilla a Cádiz, 10 AVE de Madrid a Sevilla y 13 Alvia
    # de Madrid a Cádiz. Los 132 Avant de Toledo entran por su regla de recorrido y cuentan de Madrid
    # a la bifurcación La Sagra.
    # Otros 40 de Atocha a Cuenca. Diecisiete de los de Toledo usan dos veces el acceso.
    assert gtfs1["lines"][LAV]["trips"] == 311 + 47 + 36 + 132 + 40
    assert gtfs1["lines"][CONV]["trips"] == 310 + 267
    assert gtfs1["lines"][MZCR]["trips"] == 124 + 20
    assert gtfs1["lines"][JAEN]["trips"] == 0
    assert gtfs1["lines"]["enlace-espeluy"]["trips"] == 0
    assert gtfs1["lines"]["enlace-espeluy"]["passes"] == {}
    assert gtfs1["lines"][LAV][
        "route_overrides"
    ] == RULES | AWAY_RULES | MALAGA_RULES | CADIZ_RULES | {
        "madrid-toledo": 115,
        "cuenca-atocha-toledo": 17,
        "atocha-cuenca": 40,
    }
    assert gtfs1["lines"][MZCR]["route_overrides"] == RULES
    assert gtfs1["lines"][CONV]["route_overrides"] == RULES | EXTREMADURA_RULES
    # los 267 de la línea de Extremadura solo cuentan en el primer tramo, con paso estimado
    assert gtfs1["lines"][CONV]["passes"] == {"estimado": 1143 + 267, "publicado": 414}
    assert gtfs1["lines"][JAEN]["route_overrides"] == {}
    assert gtfs1["lines"][JAEN]["passes"] == {}
    assert gtfs1["lines"][MZCR]["passes"] == {"publicado": 124 * 3, "estimado": 20 * 3}
    assert gtfs1["lines"][LBMG]["trips"] == 10 + 12
    assert gtfs1["lines"][ALBACETE]["trips"] == 127 + 15 + 28
    assert gtfs1["lines"][ALBACETE]["route_overrides"] == {}
    assert gtfs1["lines"][ALBACETE]["passes"] == {"publicado": 555, "estimado": 901}
    assert gtfs1["lines"][LBMG]["route_overrides"] == {}
    assert gtfs1["lines"][LBMG]["passes"] == {"publicado": 6, "estimado": 38}
    assert "indeterminado" not in gtfs1["passes"] and gtfs1["unmapped_stops"] == {}
    # Ouigo: 25 viajes Madrid–Córdoba–Sevilla o Málaga (4 de ellos vienen de Barcelona o siguen
    # hasta allí), todos por la LAV y ninguno por las líneas convencionales. Solo paran en Madrid,
    # Córdoba y Sevilla, así que el paso por cada tramo es estimado: 295 pasos.
    ouigo1, ouigo2 = imported["ouigo"]
    # Y otros 25 por la alta velocidad de Barcelona; los 4 que enlazan con Andalucía cuentan en
    # las dos líneas, así que son 46 viajes distintos y 500 pasos más, también estimados. Con el
    # directo de Madrid a Málaga, que entra por la regla de recorrido, 47.
    # y otros 22 van de Madrid a Valencia o a Albacete, Alicante y Murcia por la línea de Cuenca
    assert ouigo1["trips_imported"] == ouigo2["trips_imported"] == 25 + 25 - 4 + 1 + 22
    assert ouigo1["train_numbers"] == 30 + 18
    assert ouigo1["lines"][LAV_VALENCIA]["trips"] == 22
    # sus 22 viajes salen todos de Madrid-Chamartín: dos tramos más cada uno (224 + 44)
    assert ouigo1["lines"][LAV_VALENCIA]["passes"] == {"estimado": 280}
    assert ouigo1["lines"]["enlace-jesus-joaquin-sorolla"]["trips"] == 0
    # 10 de ellos siguen por la línea de Albacete a Alicante; dos dejan la línea en la bifurcación
    # de Murcia sin entrar en Alicante, por su regla de recorrido
    assert ouigo1["lines"][LAV_ALICANTE]["trips"] == 10
    assert ouigo1["lines"][LAV_ALICANTE]["passes"] == {"estimado": 86}
    assert ouigo1["lines"][LAV_ALICANTE]["route_overrides"] == {
        "albacete-elche-sin-alicante": 2,
        "madrid-albacete-sin-cuenca": 3,
    }
    # y 7 llegan a Murcia: 5 entran antes en Alicante y 2 van de Albacete a Elche AV
    assert ouigo1["lines"][LAV_MURCIA]["trips"] == 7
    assert ouigo1["lines"][LAV_MURCIA]["passes"] == {"estimado": 51 + 7}
    assert ouigo1["lines"][LAV_MURCIA]["route_overrides"] == {"albacete-elche-sin-alicante": 2}
    assert ouigo1["lines"][BCN]["trips"] == 25
    assert ouigo1["lines"][BCN]["route_overrides"] == {
        "barcelona-andalucia-con-parada-en-madrid": 4
    }
    assert ouigo1["lines"][LAV]["trips"] == 26
    assert ouigo1["lines"][CONV]["trips"] == ouigo1["lines"][MZCR]["trips"] == 0
    assert ouigo1["lines"][JAEN]["trips"] == 0
    assert ouigo1["lines"][LBMG]["trips"] == 0
    assert ouigo1["lines"][ALBACETE]["trips"] == 0
    assert ouigo1["lines"][MEDITERRANEO]["trips"] == 0
    assert all(ouigo1["lines"][line]["trips"] == 0 for line in EXTREMADURA)
    # los 16 de Málaga siguen por la línea de Córdoba a Málaga sin parar hasta Málaga: 8 tramos
    assert ouigo1["lines"][LAV_MALAGA]["trips"] == 16 and ouigo1["lines"][LAV_GRANADA]["trips"] == 0
    assert ouigo1["lines"][LAV_MALAGA]["passes"] == {"estimado": 16 * 8}
    # en la de Barcelona, 25 viajes: ninguno para en Lleida y 10 tampoco en Zaragoza. Son 435
    # pasos por la línea (15 × 19 y 10 × 15) y 35 por los baipases, en vez de 25 × 21
    assert ouigo1["lines"][BCN]["passes"] == {"estimado": 435}
    assert ouigo1["lines"][BYPASS_ZARAGOZA]["trips"] == 10
    assert ouigo1["lines"][BYPASS_LLEIDA]["trips"] == 25
    # y los 8 que vienen de Valladolid o van a ella recorren entera la línea de Madrid a Valladolid
    assert ouigo1["lines"][LAV_VALLADOLID]["trips"] == 8
    assert ouigo1["lines"][LAV_VALLADOLID]["passes"] == {"estimado": 8 * 5}
    # los 5 de Ouigo a Murcia que paran en Alicante pasan además por el enlace de Monforte del Cid
    assert ouigo1["lines"][LINK_MONFORTE]["trips"] == 5
    assert ouigo1["lines"][LINK_MONFORTE]["passes"] == {"estimado": 5}
    assert ouigo1["passes"] == {"estimado": 306 + 128 + 435 + 35 + 280 + 86 + 51 + 7 + 40 + 5}
    assert ouigo1["unmapped_stops"] == {}
    assert ouigo1["resolution"] == {"completa": 47 + 22}
    assert ouigo1["dataset"]["id"] == ouigo2["dataset"]["id"] == OUIGO_DATASET_ID
    assert (ouigo1["feed_start"], ouigo1["feed_end"]) == ("2026-06-26", "2026-12-12")
    c = imported["counts"]
    # catorce líneas, los dos baipases y el enlace de Monforte del Cid, que son líneas cortas de
    # un tramo, y las cuatro de Extremadura
    # la de Valladolid a León, la de Olmedo a Ourense, la de Venta de Baños a Burgos y la de León
    # a Gijón, y la de Burgos a Vitoria
    # y las dos de Galicia, la de Sevilla a Cádiz y la de Barcelona a Figueres, y los dos ramales de
    # Toledo y de Huesca, la de Barcelona a Portbou y la de Tarragona a Barcelona por la costa
    # y la de València a Alicante por Xàtiva y la de Madrid a Valladolid por Ávila
    # y la de Palencia a Santander
    # y las de Zaragoza a Logroño y de Castejón a Pamplona, y la de Miranda de Ebro a Bilbao
    # y la de Sevilla a Huelva, y los tres enlaces de #260
    assert c["lines"] == (
        14
        + 2
        + 1
        + 4
        + 1
        + 1
        + 1
        + 1
        + 1
        + 2
        + 1
        + 1
        + 2
        + 1
        + 1
        + 1
        + 1
        + 1
        + 2
        + 1
        + 1
        + 3
        + 2
        + 1  # el acceso de Príncipe Pío
        + 1  # la línea de Ávila a Salamanca
        + 2  # la 120 y el enlace del cambiador
        + 1  # la 534
        + 1  # la 014
        + 1  # el enlace de Conxo
        + 1  # la línea de Haro
        + 2  # Pamplona–Altsasu y su enlace hacia Vitoria
        + 1  # sección internacional de Llers a la frontera del Pertús
        + 2  # ramales de Tortosa y Salou-Port Aventura
        + 2  # accesos de Portbou a la frontera
        + 1  # regionales de Lleida a La Pobla de Segur
        + 1  # Regional Raiano en la 508
        + 1  # el enlace de la 024, de Blancales a Yeles
        + 1  # el acceso a Estació de França por la 200
        + 2  # la 240 y el acceso a Sants por la 276
        + 1  # enlace de Perales del Río
        + 1  # enlace de Jesús a Joaquín Sorolla UIC
        + 3  # Valls, La Plana a Reus y el acceso por Vila-seca
        + 2  # túnel de Zaragoza y línea de Caspe
        + 1  # de Miraflores a Lleida por Tardienta
        + 1  # cambiador de Zaragoza-Delicias
        + 1  # 052 y 282 por el cambiador de Plasencia de Jalón
        + 1  # Espelúy desde Linares-Baeza por la 404
        + 1  # Canfranc a Huesca
        + 1  # Zaragoza a Sagunt por Teruel
        + 1  # Pasillo Verde
        + 1  # Villalba a Segovia
        + 1  # Torralba a Soria
        + 3  # líneas 100 y 130 y ramal de Magaz
        + 1  # línea 130 entre Palencia y León
        + 1  # cambiador de Villamuriel
        + 1  # cambiador de Burgos
        + 3  # los cambiadores de León y el enlace de Quintana
        + 1  # de Villabona a Avilés
        + 1  # de Quintana-Raneros a Ponferrada
        + 2  # por Monforte de Lemos hasta Ourense
        + 1  # la 800 por Lugo y Betanzos
        + 1  # la 804 a Ferrol
        + 3  # el Miño, el acceso a Tui y el enlace de Guillarei
        + 3  # Padrón, Portela y Cesantes
        + 1  # Ourense – Santiago por O Carballiño
        + 1  # Medina del Campo – Zamora – Puebla de Sanabria
        + 1  # Cáceres – Valencia de Alcántara
        + 1  # Mérida – Zafra – Los Rosales
        + 1  # Zafra – Huelva
        + 1  # Córdoba – Sevilla por Palma del Río
        + 1  # Ciudad Real – Mérida por Puertollano
        + 1  # Bifurcación Utrera – Bobadilla por Osuna
        + 1  # Bobadilla – Málaga por El Chorro
        + 1  # Ferrol – Ribadeo
        + 3  # De Ribadeo a Pravia, de Pravia a Trubia y de Oviedo a Trubia
        + 1  # Oviedo – Llanes – Santander
        + 1  # Santander – Bilbao La Concordia
        + 1  # el ramal de San Jerónimo
        + 1  # La Asunción Universidad – Aranguren
        + 1  # Xàtiva – Alcoi
        + 1  # Bobadilla – Ronda – Algeciras
        + 2  # Las Maravillas y el cambiador de Antequera
        + 2  # de Moreda a Almería y su enlace con Granada
        + 1  # El Reguerón a Cartagena
        + 1  # Alicante a la aguja de El Reguerón por Elx
        + 1  # Chinchilla a Murcia por Cieza
        + 1  # Rampa de Pajares
        + 1  # Variante de Olloniego
        + 1  # Villallana – Ujo por el río Lena
        + 1  # Guadalajara a Casetas
        + 1  # Madrid a Guadalajara
        + 4  # La Isla – San Nicolás y sus tres enlaces con la 026
        + 1  # El enlace del cambiador de Majarabique
        + 1  # El túnel de Sol
        + 1  # Bilbao-Matiko a Pasaia
        + 1  # Pasaia a la frontera del Bidasoa
        + 1  # el enlace de Grisén
    )
    # los 9 y los 8 son los tramos de la línea de Albacete a Alicante y de la de Monforte del Cid
    # a Murcia; los 35, los de la de Valencia a Camp de Tarragona; los 5, la de Madrid a
    # Valladolid; el 1, el enlace de Monforte del Cid; los 13, 13, 2 y 4 del final,
    # los de las cuatro líneas de Extremadura
    assert c["segments"] == (
        13
        + 25
        + 3
        + 2
        + 6
        + 7
        + 8
        + 8
        + 20
        + 14
        + 2
        + 9
        + 8
        + 35
        + 5
        + 1
        + 13
        + 13
        + 2
        + 4
        + 8
        + 13
        + 4
        + 15  # la de León a Gijón con los desdoblamientos de El Padrún y Villallana
        + 8  # la de Burgos a Vitoria, incluido el acceso común
        + 3  # la de Ourense a Santiago
        + 17  # la de A Coruña a Vigo, con las agujas de Faxil, San Amaro y Arcade
        + 16  # la de Sevilla a Cádiz
        + 7  # la de Barcelona a Figueres
        + 1  # el ramal de Toledo
        + 2  # la línea de Huesca
        + 27  # la de Barcelona a Portbou, con la bifurcación de Aragó
        + 2  # de Aragó a Estació de França, sin duplicar el túnel de Sants
        + (6 + 1)  # la 240 y el enlace por la 276
        + 8  # la de Tarragona a Barcelona por la costa
        + 12  # la de València a Alicante por Xàtiva
        + 27  # la de Madrid a Valladolid por Ávila
        + 21  # la de Palencia a Santander
        + (18 + 5)  # las de Zaragoza a Logroño y de Castejón a Pamplona
        + 3  # la de Miranda de Ebro a Bilbao
        + 2  # los dos tramos propios de Haro
        + 13  # Sevilla a Huelva por San Jerónimo
        + (1 + 1 + 3 + 2)  # Soto de Cerrato, Aljucén y los túneles de Recoletos y Sol
        + 3  # Plasencia de Jalón, dos tramos de ancho estándar y uno ibérico
        + 4  # Dos cortes en la 400, uno en la 402 y la directa 404
        + 20  # Vitoria–Irún
        + 5  # ampliación a La Encina y enlace a Caudete
        + 8  # el acceso de Príncipe Pío
        + 16  # quince tramos propios y la división del acceso en Ávila
        + 14  # la 120, el enlace y el corte en la LAV
        + 1  # la 534
        + 1  # la 014
        + 2  # la 842 y la división de la 822
        + 6  # cinco tramos de Pamplona a Altsasu y el enlace hacia Vitoria
        + 2  # Llers, boca sur y frontera del Pertús
        + 3  # dos tramos de Tortosa y uno de Salou
        + 2  # los dos tramos de Portbou
        + 18  # de Lleida a La Pobla de Segur, incluido el acceso por la 206
        + 1  # Badajoz a la frontera portuguesa
        + 1  # enlace de Blancales a Yeles
        + 1  # la 068 desde Vallecas a Los Gavilanes
        + 3  # dos tramos de la 044 y la bifurcación Jesús en la 040
        + 18
        + 3
        + 1  # Valls, La Plana a Reus y el acceso por Vila-seca
        + 3
        + 23  # de Zaragoza a Reus por Caspe
        + 15  # de Miraflores a Lleida por Tardienta
        + 4  # dos tramos del cambiador y una división en cada acceso
        + 17  # dieciséis de Canfranc y la división de la vía mixta en Hoya de Huesca
        + 39  # el acceso hasta la aguja de la CIM es el de la 200
        + 3  # Príncipe Pío a Atocha por el Pasillo Verde
        + 14  # Villalba a Segovia por Cercedilla
        + 6  # Torralba a Soria
        + 17  # Valladolid a Burgos y las dos entradas de Palencia
        + 18  # Palencia a León por Sahagún
        + 6  # cuatro del cambiador y dos agujas en la 084
        + 5  # acceso al cambiador de Burgos y aguja en la 100
        + 10  # tres agujas y siete tramos de enlace en León
        + 4  # de Villabona a Avilés por Nubledo
        + 13  # de Quintana-Raneros a Ponferrada
        + 22  # por el Sil y el Miño hasta Ourense
        + 29  # de Monforte de Lemos a A Coruña
        + 10  # de la aguja de Betanzos a Ferrol
        + 20
        + 3
        + 1  # Ourense–Guixar, Guillarei–Tui y enlace
        + 1
        + 5
        + 2
        + 6  # aguja de Redondela, Padrón, Portela y Cesantes
        + 7  # de Coto da Torre a A Grandeira
        + 2
        + 15  # aguja de Zamora, Valorio y los tramos propios de la 820 y la 822
        + 4  # de Cáceres a Valencia de Alcántara
        + 17  # desde Mérida hasta la aguja de Los Rosales
        + 12  # entre las agujas de Zafra y Huelva
        + 12  # de Córdoba a Los Naranjos
        + 22  # de Ciudad Real a Mérida
        + 15  # de la bifurcación Utrera a Bobadilla
        + 6  # de Bobadilla a Málaga por El Chorro
        + 51  # de Ferrol a Ribadeo
        + 35
        + 9
        + 9  # de Ribadeo a Oviedo, con una sola entrada a Trubia
        + 53  # de Oviedo a Santander
        + 38  # de Santander a Bilbao La Concordia
        + 50  # de La Asunción Universidad a Aranguren
        + 11  # de Xàtiva a Alcoi
        + 15  # de Bobadilla a Algeciras
        + 9
        + 1  # de Moreda a Almería y el enlace con Granada
        + 4  # El Reguerón a Cartagena
        + 13  # Doce tramos propios de la 336 y la división del acceso de Murcia
        + 8  # Chinchilla a Murcia
        + 9  # Rampa de Pajares
        + 1  # Variante de Olloniego
        + 1  # Villallana – Ujo por el río Lena
        + 4
        + 2  # acceso a Antequera AV desde la aguja de Las Maravillas y cambiador
        + 35  # Guadalajara a Casetas por el valle del Jalón
        + 6  # Chamartín a Guadalajara por la vía de contorno
        + 7
        + 3  # La Isla – San Nicolás y sus tres enlaces con la 026
        + 3  # De la 010 a la 400 por el cambiador de Majarabique
        + 1  # El puesto de Íllora divide el tramo de Tocón a La Chana
        + 63  # La E1 entre Matiko y Pasaia
        + 15  # De Pasaia al límite del Bidasoa
        + 1  # De Grisén a Cabañas de Ebro
        + 1  # De Majarabique a San Jerónimo
    )
    assert c["services"] == trips + 47 + 22
    # (los 267 de la convencional son los de los trenes de la línea de Extremadura entre
    # Madrid-Atocha Cercanías y la bifurcación Planetario)
    renfe_passes = (4216 + 121) + (1143 + 267 + 414) + (60 + 372) + (38 + 6) + (478 + 516)
    renfe_passes += (1226 + 68) + 561 + 7179 + 97 + 224 + 5302 + 1979 + (677 + 120) + (4169 + 2107)
    # Extremadura: Madrid – Plasencia, Plasencia – Badajoz, el ramal de Mérida y el trazado antiguo
    renfe_passes += (2051 + 582) + 1999 + 344 + (26 + 26)
    renfe_passes += (391 + 50) + 78 + 41 + 57  # La Isla–San Nicolás y los tres enlaces con la 026
    renfe_passes += 3409  # la de Madrid a Valladolid, todos estimados
    renfe_passes += 91  # el enlace de Monforte del Cid
    renfe_passes += 2807  # la de Valladolid a León, todos estimados
    renfe_passes += 1364 + 122  # la 130 de Palencia a León
    renfe_passes += (
        (1180 + 467) + 651 + 73 + 180
    )  # Valladolid – Burgos, Venta de Baños – Palencia y Magaz
    renfe_passes += 2340 + 2 * 160  # dos cortes en la salida de Zamora hacia Galicia
    renfe_passes += (
        16 * 16
    )  # regionales de Puebla de Sanabria, ya cargados entre Valladolid y Medina
    renfe_passes += 490  # la de Venta de Baños a Burgos, todos estimados
    renfe_passes += 1950 + 50  # la de León a Gijón
    renfe_passes += 25 * 9  # los regionales por Busdongo, todos los tramos de la rampa
    assert gtfs1["lines"][BURGOS_VITORIA]["passes"] == {"estimado": 920, "publicado": 177}
    renfe_passes += 920 + 177  # variantes seleccionadas entre Burgos y Vitoria
    # De las 30 variantes por Haro, las 14 del 04687 y el 04786 ya cuentan en la de Burgos.
    # Las otras 16 también pasan por el tramo compartido desde la aguja hasta Miranda.
    renfe_passes += 30 - 14
    renfe_passes += 396  # acceso al cambiador de Burgos
    renfe_passes += 216 + 78 + 159  # Vilecha, Clasificación y Quintana
    renfe_passes += 20 * 4  # los Alvia a Avilés siguen más allá de Villabona
    renfe_passes += 53 * 13  # los mismos trenes de Quintana llegan a Ponferrada
    renfe_passes += 16 * 15 + 48 * 7  # de Ponferrada a Monforte y de allí a Ourense
    renfe_passes += 30 * 8 + 4 * 29 + 20 * 10  # Lugo, toda la línea o solo Betanzos y A Coruña
    renfe_passes += 20 * 10  # la 804, tras invertir en Betanzos-Infesta
    renfe_passes += 4 * 13 + 49 * 2  # hasta Guillarei o entre Redondela y Guixar
    renfe_passes += 66 * 5 + 6 * 2 + 49 * 7  # incluye la aguja compartida de Redondela
    renfe_passes += 4 * 3 + 2 * 7  # regionales por O Carballiño, dos de ellos hasta Santiago
    renfe_passes += 4 * 4  # de Cáceres a Valencia de Alcántara
    renfe_passes += 33 * 7 + 24 * 17  # Zafra y Los Rosales
    renfe_passes += 30 + 30  # Haro: un paso publicado y otro estimado por variante
    renfe_passes += 854 + 288 + 6 + 2 * 2  # accesos de Ourense y Santiago compartidos con la 822
    renfe_passes += 5  # cinco variantes del 04515 y el 04384 con 57 pasos fechados por la 842
    renfe_passes += (
        3452 + 248
    )  # la de A Coruña a Vigo, sin contar por la directa los trenes de Portela
    renfe_passes += 1463 + 839  # la de Sevilla a Cádiz
    renfe_passes += 1094 + 208  # la de Barcelona a Figueres
    renfe_passes += 2 * 54  # dos tramos de la I001 para los internacionales
    renfe_passes += 2 * 42 + 6  # 620 y 630
    renfe_passes += 37  # un paso por tren en el túnel de los Belitres
    # los 132 Avant de Toledo: 4 tramos en la de Sevilla y el del ramal; los 11 AVE de Huesca
    renfe_passes += 4 * 132 + 132 + (11 + 11)
    renfe_passes += 1720 + 1165  # la de Barcelona a Portbou con un paso más por tren
    renfe_passes += 249 + 83  # regionales del sur desde Sants hasta Estació de França
    renfe_passes += 209 + 394  # la de Tarragona a Barcelona por la costa
    renfe_passes += (
        550 + 3049
    )  # València a Alicante, con el acceso a la terminal y sin los enlaces de la C2
    renfe_passes += 2375 + 3164  # la de Madrid a Valladolid, con el acceso compartido en Ávila
    renfe_passes += 372 + 993  # la de Palencia a Santander
    renfe_passes += 417 + 1650  # la de Zaragoza a Logroño
    renfe_passes += 40 * 2  # el cambiador de Delicias entre la 054 y la 200
    renfe_passes += 80 * 3  # 052 y 282 entre la 050 y la 200
    renfe_passes += 192 + 448  # la de Castejón a Pamplona
    renfe_passes += 18 + 57  # la de Miranda de Ebro a Bilbao
    renfe_passes += 48 + 460  # la de Sevilla a Huelva
    renfe_passes += 6 + 100 + 35  # Zafra a Huelva con la salida por la 516
    renfe_passes += (
        301 + 849 + 87
    )  # Por el cambiador de Majarabique y de Córdoba a Sevilla por Palma del Río
    renfe_passes += 300 + 428  # la 520 por Puertollano y Cabeza del Buey
    renfe_passes += 76 + 374  # de la bifurcación Utrera a Bobadilla
    renfe_passes += 24 + 130 + 22  # a Huércal-Viator desde la bifurcación Almería
    renfe_passes += 108 * 5  # Murcia a Cartagena, con la entrada común por El Reguerón
    renfe_passes += (
        89 * 12 + 256
    )  # Por Elx sin contar dos veces la vía 5 y la división en El Reguerón
    renfe_passes += 35 + 121  # de Bobadilla a Málaga por El Chorro
    renfe_passes += 8 * 51  # ocho regionales de la costa de Galicia
    renfe_passes += 4 * (35 + 9 + 9)  # en Trubia hay dos visitas a un solo tramo
    renfe_passes += 6 * 39 + 4 * 53  # seis viajes de Llanes y cuatro de Santander
    renfe_passes += 6 * 38 + 2 * 13  # los de León se incorporan en Aranguren
    renfe_passes += 2 * 50  # de La Asunción Universidad a Aranguren
    # Soto de Cerrato, Aljucén a La Garrovilla, Recoletos y Sol
    renfe_passes += 6 + 128 + 387 + 370
    renfe_passes += 1427 + 342  # Vitoria–Irún
    renfe_passes += 462 + 78  # ampliación y enlace
    renfe_passes += 6  # un paso estimado por Avant entre Málaga y Granada
    renfe_passes += 76  # la 534, en servicios que ya circulaban por las líneas vecinas
    renfe_passes += 934 + 100  # la 120 y el cambiador
    renfe_passes += 172 + 996  # interior de la 122 y acceso salmantino
    renfe_passes += 153 * 8  # los mismos 153 regionales en los ocho tramos del nuevo acceso
    renfe_passes += 141 + 48 + 36  # Pamplona–Altsasu y su enlace hacia Vitoria
    renfe_passes += 4  # dos variantes por sentido del AVE de Valencia a Sevilla por la 024
    renfe_passes += 8 + 8  # Zaragoza–Córdoba y Zaragoza–Ciudad Real por la 068
    renfe_passes += 2 * 40  # Atocha a Torrejón en los trenes de Cuenca
    renfe_passes += 2 * 17  # los dos tramos de la 044 en cada variante hacia Castelló
    renfe_passes += 56 + 24 + 49  # Valls, La Plana a Reus y el acceso por Vila-seca
    renfe_passes += 270 + 182 + 82  # de Zaragoza a Reus por Caspe
    renfe_passes += 60 + 454 + 28  # por Monzón y la vía mixta de Huesca
    renfe_passes += 12 * 3  # Pasillo Verde, los mismos regionales que pasan por Pinar y Recoletos
    renfe_passes += 1207 + 185  # de Villalba a Segovia
    renfe_passes += 39 + 14 * 16  # la división de la 070 y los dieciséis tramos propios de Canfranc
    renfe_passes += 80 * 2  # por Grisén y la 702, los trenes del cambiador de Plasencia
    renfe_passes -= 4  # Intercity de Huelva en Santa Justa por la 400 y el cambiador
    renfe_passes += 24 + 12 + 5 + 18  # Majarabique, San Jerónimo, Conxo y el 17031 por la 026
    renfe_passes += 68 + 64 - 134  # Olloniego y Villallana, que dejan los tramos de la 130
    # Los seis viajes con otra vía en un día suelto repiten en su copia los demás pasos.
    renfe_passes += 88 + 18 + 20 + 30 + 60 + 12 + 30 + 8
    assert (
        c["service_segment_passes"]
        == renfe_passes + 306 + 128 + 435 + 35 + 280 + 86 + 51 + 7 + 40 + 5
    )
    assert c["import_runs"] == 4
    # el mismo fichero dos veces es un solo conjunto de datos, reconocido por su SHA-256
    assert c["datasets"] == 2
    assert gtfs1["dataset"]["id"] == gtfs2["dataset"]["id"] == "renfe-gtfs-av-ld-md-2026-11-08"
    assert (gtfs1["dataset"]["reused"], gtfs2["dataset"]["reused"]) == (False, True)


async def test_la_cabecera_y_el_destino_llevan_el_nombre_del_nodo(
    imported: dict[str, Any], dsn: str
) -> None:
    """Una parada que es un nodo cargado se llama como el nodo, en el fichero que sea (#263)."""
    from oniel.db.pool import connect

    async with connect(dsn) as conn:
        ends = await conn.fetch(
            """
            WITH ends AS (
                SELECT origin_stop_id AS stop_id, origin_name AS name FROM services
                UNION ALL
                SELECT destination_stop_id, destination_name FROM services
            )
            SELECT e.stop_id, e.name, n.name AS node_name, count(*) AS trains
            FROM ends e
            LEFT JOIN stop_mappings m ON m.stop_id = e.stop_id
            LEFT JOIN nodes n ON n.id = m.node_id
            GROUP BY 1, 2, 3
            """
        )
        stops = await conn.fetch(
            """
            SELECT DISTINCT ss.stop_id, ss.stop_name, n.name AS node_name
            FROM service_stops ss
            JOIN stop_mappings m ON m.stop_id = ss.stop_id
            JOIN nodes n ON n.id = m.node_id
            WHERE ss.stop_name <> n.name
            """
        )
    at_nodes = [r for r in ends if r["node_name"] is not None]
    assert len(at_nodes) > 50
    assert [dict(r) for r in at_nodes if r["name"] != r["node_name"]] == []
    # y lo mismo cada parada intermedia
    assert [dict(r) for r in stops] == []
    # ninguna estación, de dentro o de fuera de la red, sale con dos nombres
    names: dict[str, set[str]] = {}
    for r in ends:
        names.setdefault(r["stop_id"], set()).add(r["name"])
    assert {k: v for k, v in names.items() if len(v) > 1} == {}
    by_id = {r["stop_id"]: r["name"] for r in ends}
    assert by_id["17000"] == "Madrid-Chamartín"
    assert by_id["18000"] == by_id["60000"] == "Madrid-Puerta de Atocha"
    assert by_id["11600"] == "Irun"


async def test_interruptions_import_is_repeatable_and_survives_a_network_reimport(
    imported: dict[str, Any],
) -> None:
    from oniel.network.spec import load_annotations

    cuts1, cuts2 = imported["interruptions"]
    assert cuts1 == cuts2
    # la segunda importación de la red (que borra y recrea nodos de línea y tramos) no las pierde
    assert imported["counts"]["annotations"] == len(load_annotations(ANNOTATIONS))
    assert {LAV_CUT, WORKS_CUT} <= set(cuts1["ids"])


async def test_interruptions_that_do_not_fit_the_network_are_not_imported(
    dsn: str, imported: dict[str, Any], tmp_path: Path
) -> None:
    from oniel.db.pool import connect
    from oniel.network.annotations import import_annotations

    bad = tmp_path / "anotaciones.json"
    entry = {
        "id": "corte-imposible",
        "kind": "interrupcion",
        "status": "vigente",
        "line_id": "lav-madrid-sevilla",
        "from_node": "cordoba",
        "to_node": "ciudad-real",
        "start_date": "2026-03-01",
        "reason": "Obras en la vía.",
        "source_ids": ["adif-estado-de-la-red"],
        "checked_on": "2026-03-10",
    }
    bad.write_text(json.dumps({"annotations": [entry]}), encoding="utf-8")
    async with connect(dsn) as conn:
        with pytest.raises(ValueError, match="cordoba está después de ciudad-real"):
            await import_annotations(conn, bad, SOURCES, DATA_DIR)
        # la importación fallida no toca lo que había
        assert (
            await conn.fetchval("SELECT count(*) FROM annotations")
            == (imported["counts"]["annotations"])
        )


@pytest_asyncio.fixture(loop_scope="module", scope="module")
async def client(
    dsn: str, imported: dict[str, Any], monkeypatch_module: pytest.MonkeyPatch
) -> AsyncIterator[httpx.AsyncClient]:
    monkeypatch_module.setenv("ONIEL_DATABASE_URL", dsn)
    from oniel.settings import get_settings

    get_settings.cache_clear()
    from oniel.api.main import create_app

    app = create_app()
    async with (
        LifespanManager(app),
        httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as c,
    ):
        yield c
    get_settings.cache_clear()


@pytest.fixture(scope="module")
def monkeypatch_module() -> Iterator[pytest.MonkeyPatch]:
    mp = pytest.MonkeyPatch()
    yield mp
    mp.undo()


async def test_lines_carry_their_zone(client: httpx.AsyncClient) -> None:
    r = await client.get("/api/network")
    assert r.status_code == 200
    zones = {ln["id"]: ln["zone"] for ln in r.json()["lines"]}
    assert zones["lav-madrid-sevilla"]["id"] == "andalucia"
    assert zones["lav-madrid-sevilla"]["name"] == "Andalucía"
    assert "Sevilla" in zones["lav-madrid-sevilla"]["cities"]
    assert zones["lav-madrid-barcelona"]["id"] == "cataluna"
    assert zones["alcazar-albacete"]["id"] == "levante"
    # el orden de las zonas va de norte a sur
    assert zones["lav-madrid-barcelona"]["sort_order"] < zones["lav-madrid-sevilla"]["sort_order"]
    assert all(zone is not None for zone in zones.values())


async def test_network_endpoint(client: httpx.AsyncClient) -> None:
    r = await client.get("/api/network")
    assert r.status_code == 200
    data = r.json()
    assert [n["id"] for n in data["nodes"]][:3] == [
        "madrid-puerta-de-atocha",
        "bif-los-gavilanes",
        "bif-torrejon-de-velasco",
    ]
    # los 13, 13, 2 y 4 del final son los tramos de las cuatro líneas de Extremadura
    assert len(data["segment_features"]["features"]) == (
        13
        + 25
        + 3
        + 2
        + 6
        + 7
        + 8
        + 8
        + 20
        + 14
        + 2
        + 9
        + 8
        + 35
        + 5
        + 1
        + 13
        + 13
        + 2
        + 4
        + 8
        + 13
        + 4
        + 15  # la de León a Gijón con los desdoblamientos de El Padrún y Villallana
        + 8  # la de Burgos a Vitoria, incluido el acceso común
        + 3  # la de Ourense a Santiago
        + 17  # la de A Coruña a Vigo, con las agujas de Faxil, San Amaro y Arcade
        + 16  # la de Sevilla a Cádiz
        + 7  # la de Barcelona a Figueres
        + 1  # el ramal de Toledo
        + 2  # la línea de Huesca
        + 27  # la de Barcelona a Portbou, con la bifurcación de Aragó
        + 2  # de Aragó a Estació de França, sin duplicar el túnel de Sants
        + (6 + 1)  # la 240 y el enlace por la 276
        + 8  # la de Tarragona a Barcelona por la costa
        + 12  # la de València a Alicante por Xàtiva
        + 27  # la de Madrid a Valladolid por Ávila
        + 21  # la de Palencia a Santander
        + (18 + 5)  # las de Zaragoza a Logroño y de Castejón a Pamplona
        + 3  # la de Miranda de Ebro a Bilbao
        + 2  # los dos tramos propios de Haro
        + 13  # Sevilla a Huelva por San Jerónimo
        + (1 + 1 + 3 + 2)  # Soto de Cerrato, Aljucén y los túneles de Recoletos y Sol
        + 3  # Plasencia de Jalón, dos tramos de ancho estándar y uno ibérico
        + 4  # Dos cortes en la 400, uno en la 402 y la directa 404
        + 20  # Vitoria–Irún
        + 5  # ampliación a La Encina y enlace a Caudete
        + 8  # el acceso de Príncipe Pío
        + 16  # quince tramos propios y la división del acceso en Ávila
        + 14  # la 120, el enlace y el corte en la LAV
        + 1  # la 534
        + 1  # la 014
        + 2  # la 842 y la división de la 822
        + 6  # cinco tramos de Pamplona a Altsasu y el enlace hacia Vitoria
        + 2  # Llers, boca sur y frontera del Pertús
        + 3  # dos tramos de Tortosa y uno de Salou
        + 2  # los dos tramos de Portbou
        + 18  # de Lleida a La Pobla de Segur, incluido el acceso por la 206
        + 1  # Badajoz a la frontera portuguesa
        + 1  # enlace de Blancales a Yeles
        + 1  # la 068 desde Vallecas a Los Gavilanes
        + 3  # dos tramos de la 044 y la bifurcación Jesús en la 040
        + 18
        + 3
        + 1  # Valls, La Plana a Reus y el acceso por Vila-seca
        + 3
        + 23  # de Zaragoza a Reus por Caspe
        + 15  # de Miraflores a Lleida por Tardienta
        + 4  # dos tramos del cambiador y una división en cada acceso
        + 17  # dieciséis de Canfranc y la división de la vía mixta en Hoya de Huesca
        + 39  # el acceso hasta la aguja de la CIM es el de la 200
        + 3  # Príncipe Pío a Atocha por el Pasillo Verde
        + 14  # Villalba a Segovia por Cercedilla
        + 6  # Torralba a Soria
        + 17  # Valladolid a Burgos y las dos entradas de Palencia
        + 18  # Palencia a León por Sahagún
        + 6  # cuatro del cambiador y dos agujas en la 084
        + 5  # acceso al cambiador de Burgos y aguja en la 100
        + 10  # tres agujas y siete tramos de enlace en León
        + 4  # de Villabona a Avilés por Nubledo
        + 13  # de Quintana-Raneros a Ponferrada
        + 22  # por el Sil y el Miño hasta Ourense
        + 29  # de Monforte de Lemos a A Coruña
        + 10  # de la aguja de Betanzos a Ferrol
        + 20
        + 3
        + 1  # Ourense–Guixar, Guillarei–Tui y enlace
        + 1
        + 5
        + 2
        + 6  # aguja de Redondela, Padrón, Portela y Cesantes
        + 7  # de Coto da Torre a A Grandeira
        + 2
        + 15  # aguja de Zamora, Valorio y los tramos propios de la 820 y la 822
        + 4  # de Cáceres a Valencia de Alcántara
        + 17  # desde Mérida hasta la aguja de Los Rosales
        + 12  # entre las agujas de Zafra y Huelva
        + 12  # de Córdoba a Los Naranjos
        + 22  # de Ciudad Real a Mérida
        + 15  # de la bifurcación Utrera a Bobadilla
        + 6  # de Bobadilla a Málaga por El Chorro
        + 51  # de Ferrol a Ribadeo
        + 35
        + 9
        + 9  # de Ribadeo a Oviedo, con una sola entrada a Trubia
        + 53  # de Oviedo a Santander
        + 38  # de Santander a Bilbao La Concordia
        + 50  # de La Asunción Universidad a Aranguren
        + 11  # de Xàtiva a Alcoi
        + 15  # de Bobadilla a Algeciras
        + 9
        + 1  # de Moreda a Almería y el enlace con Granada
        + 4  # El Reguerón a Cartagena
        + 13  # Doce tramos propios de la 336 y la división del acceso de Murcia
        + 8  # Chinchilla a Murcia
        + 9  # Rampa de Pajares
        + 1  # Variante de Olloniego
        + 1  # Villallana – Ujo por el río Lena
        + 4
        + 2  # acceso a Antequera AV desde la aguja de Las Maravillas y cambiador
        + 35  # Guadalajara a Casetas por el valle del Jalón
        + 6  # Chamartín a Guadalajara por la vía de contorno
        + 7
        + 3  # La Isla – San Nicolás y sus tres enlaces con la 026
        + 3  # De la 010 a la 400 por el cambiador de Majarabique
        + 1  # El puesto de Íllora divide el tramo de Tocón a La Chana
        + 63  # La E1 entre Matiko y Pasaia
        + 15  # De Pasaia al límite del Bidasoa
        + 1  # De Grisén a Cabañas de Ebro
        + 1  # De Majarabique a San Jerónimo
    )
    assert data["connection_features"]["features"]
    # Desde Manzanares se llega ya por líneas cargadas a Ciudad Real y a Mérida.
    connections = {c["id"]: c["node_id"] for c in data["connections"]}
    assert "conv-manzanares-ciudad-real" not in connections
    assert "conv-villalba-segovia" not in connections
    assert "conv-casetas-calatayud" not in connections
    assert "conv-xativa-alcoi" not in connections
    assert "seccion-internacional-figueres-perpinan" not in connections
    assert connections["pertus-perpinan"] == "frontera-pertus"
    assert "conv-portbou-cerbere" not in connections
    assert connections["portbou-iberico-cerbere"] == "frontera-portbou-iberico"
    assert connections["portbou-estandar-cerbere"] == "frontera-portbou-estandar"
    assert "badajoz-elvas" not in connections
    assert connections["frontera-elvas"] == "frontera-badajoz-elvas"
    assert sum(f["id"] == "badajoz" for f in data["node_features"]["features"]) == 1
    assert {"ramal-de-tortosa", "tarragona-salou"}.isdisjoint(connections)
    assert (
        sum(f["id"] == "limite-seccion-internacional" for f in data["node_features"]["features"])
        == 1
    )
    assert "conv-ciudad-real-badajoz" not in connections
    assert "conv-bif-utrera-marchena" not in connections
    assert not any(
        f["id"] == "conv-ciudad-real-badajoz" for f in data["connection_features"]["features"]
    )
    # Desde Alicante por Elx se llega a la entrada compartida de Murcia por la 354.
    assert "conv-alicante-murcia" not in connections
    assert "conv-chinchilla-murcia-cartagena" not in connections
    assert "conv-rampa-de-pajares" not in connections
    assert "conv-murcia-albacete-por-cieza" not in connections
    dibujos = {
        f["id"]: f["geometry"]["coordinates"] for f in data["connection_features"]["features"]
    }
    assert "conv-alicante-murcia" not in dibujos
    assert "conv-chinchilla-murcia-cartagena" not in dibujos
    assert "conv-rampa-de-pajares" not in dibujos
    aguja = [n for n in data["nodes"] if n["id"] == "aguja-el-regueron"]
    assert sorted(n["line_id"] for n in aguja) == ["alicante-elx-murcia", "lav-monforte-murcia"]
    assert sum(f["id"] == "aguja-el-regueron" for f in data["node_features"]["features"]) == 1
    # Los enlaces pendientes entre puntos conocidos se pueden seguir en ambos sentidos.
    for enlace in data["connections"]:
        if enlace["to_node_id"] is None:
            continue
        assert enlace["towards"] and enlace["towards_back"]
        dibujo = dibujos[enlace["id"]]
        for extremo, punto in (("node_id", dibujo[0]), ("to_node_id", dibujo[-1])):
            nodo = next(n for n in data["nodes"] if n["id"] == enlace[extremo])
            assert punto == pytest.approx([nodo["lon"], nodo["lat"]], abs=1e-4)
    one_end = [c for c in data["connections"] if c["to_node_id"] is None]
    assert one_end and all(c["towards_back"] is None for c in one_end)
    # Las dos partes de la 400 y la 010 comparten un único punto en el mapa.
    cordoba = [n for n in data["nodes"] if n["id"] == "cordoba"]
    assert sorted(n["line_id"] for n in cordoba) == [
        "convencional-madrid-alcazar-cordoba",
        "cordoba-sevilla-convencional",
        "lav-madrid-sevilla",
    ]
    assert sum(1 for f in data["node_features"]["features"] if f["id"] == "cordoba") == 1
    single = [s for s in data["segments"] if s["tracks"] == 1]
    # Vía única en La Isla–San Nicolás, en los tres enlaces con la 026 y en el ramal de Mérida.
    assert {s["line_id"] for s in single} == {
        "enlace-jesus-joaquin-sorolla",
        "lleida-valls-sant-vicenc",
        "la-plana-reus",
        "zaragoza-delicias-miraflores",
        "miraflores-caspe-reus",
        "miraflores-tardienta-lleida",
        "enlace-cambiador-zaragoza",
        "enlace-cambiador-plasencia-de-jalon",
        "enlace-espeluy",
        "bilbao-pasaia",
        "pasaia-frontera-bidasoa",
        "canfranc-huesca",
        "zaragoza-teruel-sagunt",
        "villalba-segovia",
        "villallana-ujo",
        "torralba-soria",
        "valladolid-burgos",
        "venta-de-banos-palencia",
        "ramal-magaz",
        "palencia-leon",
        "enlace-cambiador-villamuriel",
        "enlace-cambiador-burgos",
        "enlace-cambiador-vilecha",
        "enlace-cambiador-clasificacion",
        "enlace-quintana-raneros",
        "villabona-aviles",
        "astorga-ponferrada",
        "ponferrada-monforte",
        "monforte-ourense",
        "monforte-lugo-coruna",
        "betanzos-ferrol",
        "ourense-vigo-guixar",
        "guillarei-tui",
        "enlace-guillarei",
        "angueira-vilagarcia",
        "faxil-san-amaro",
        "arcade-redondela",
        "conv-ourense-santiago",
        "medina-zamora-sanabria",
        "caceres-valencia-de-alcantara",
        "merida-zafra-los-rosales",
        "zafra-huelva",
        "cordoba-sevilla-convencional",
        "ciudad-real-puertollano-merida",
        "utrera-osuna-bobadilla",
        "bobadilla-el-chorro-malaga",
        "ferrol-ribadeo",
        "ribadeo-pravia",
        "pravia-trubia",
        "oviedo-trubia",
        "oviedo-llanes-santander",
        "santander-bilbao-concordia",
        "asuncion-aranguren",
        "xativa-alcoi",
        "bobadilla-ronda-algeciras",
        "antequera-av-las-maravillas",
        "enlace-cambiador-antequera",
        "moreda-guadix-almeria",
        "enlace-moreda",
        "murcia-cartagena",
        "alicante-elx-murcia",
        "chinchilla-murcia",
        "rampa-pajares",
        "la-isla-san-nicolas",
        "enlace-bif-la-isla",
        "enlace-montijo-este",
        "enlace-montijo-oeste",
        "enlace-cambiador-majarabique",
        LEON_GIJON,
        "guadalajara-casetas",
        "pamplona-altsasu",
        "enlace-altsasu-vitoria",
        "logrono-miranda",
        CONV,
        MZCR,
        JAEN,
        LBMG,
        LAV_GRANADA,
        LAV_MURCIA,
        LINK_MONFORTE,
        *EXTREMADURA,
        LAV_LEON,
        LAV_OURENSE,
        LAV_BURGOS,
        "enlace-conxo",
        # el kilómetro de la salida de Ourense, por la vía de la línea convencional
        LAV_SANTIAGO,
        "lav-zaragoza-huesca",
        # el enlace de La Feredat a la bifurcación Vila-seca
        TARRAGONA_BARCELONA,
        "tortosa-l-aldea",
        "salou-tarragona",
        "portbou-iberico",
        "portbou-estandar",
        "lleida-la-pobla",
        "badajoz-elvas",
        # de Xàtiva a Alicante
        "valencia-xativa-alicante",
        # la de Palencia a Santander, entera
        "palencia-santander",
        "zaragoza-castejon-logrono",
        "castejon-pamplona",
        # de Miranda de Ebro a Orduña
        "miranda-bilbao",
        # de la bifurcación de Cartuja a Huelva
        "sevilla-huelva",
        # los enlaces de Soto de Cerrato y de Aljucén a La Isla, de vía única
        "enlace-soto-de-cerrato",
        "enlace-aljucen-la-garrovilla",
        "variante-olloniego",
        "enlace-la-encina-caudete",
        "avila-salamanca",
        "medina-del-campo-salamanca",
        "enlace-medina-av-salamanca",
        "enlace-el-chaparral-arroyo-de-la-herrera",
        # el ramal de Majarabique a la línea de Huelva
        "enlace-san-jeronimo",
    }
    assert sum(1 for s in single if s["line_id"] == "lleida-la-pobla") == 18
    assert sum(1 for s in single if s["line_id"] == "bilbao-pasaia") == 20
    assert sum(1 for s in single if s["line_id"] == "pasaia-frontera-bidasoa") == 8
    assert sum(1 for s in single if s["line_id"] == "canfranc-huesca") == 16
    assert sum(1 for s in single if s["line_id"] == "zaragoza-teruel-sagunt") == 36
    assert sum(1 for s in single if s["line_id"] == "villalba-segovia") == 14
    assert sum(1 for s in single if s["line_id"] == "torralba-soria") == 6
    assert sum(1 for s in single if s["line_id"] == "valladolid-burgos") == 3
    assert sum(1 for s in single if s["line_id"] == "venta-de-banos-palencia") == 1
    assert sum(1 for s in single if s["line_id"] == "ramal-magaz") == 1
    assert sum(1 for s in single if s["line_id"] == "palencia-leon") == 4
    assert sum(1 for s in single if s["line_id"] == "enlace-cambiador-villamuriel") == 4
    assert sum(1 for s in single if s["line_id"] == "enlace-cambiador-burgos") == 4
    assert sum(1 for s in single if s["line_id"] == "enlace-cambiador-vilecha") == 2
    assert sum(1 for s in single if s["line_id"] == "enlace-cambiador-clasificacion") == 2
    assert sum(1 for s in single if s["line_id"] == "enlace-quintana-raneros") == 3
    assert sum(1 for s in single if s["line_id"] == "astorga-ponferrada") == 13
    assert sum(1 for s in single if s["line_id"] == "ponferrada-monforte") == 15
    assert sum(1 for s in single if s["line_id"] == "monforte-ourense") == 7
    assert sum(1 for s in single if s["line_id"] == "monforte-lugo-coruna") == 29
    assert sum(1 for s in single if s["line_id"] == "betanzos-ferrol") == 10
    assert sum(1 for s in single if s["line_id"] == "ferrol-ribadeo") == 51
    assert sum(1 for s in single if s["line_id"] == "ribadeo-pravia") == 35
    assert sum(1 for s in single if s["line_id"] == "pravia-trubia") == 9
    assert sum(1 for s in single if s["line_id"] == "oviedo-trubia") == 9
    assert sum(1 for s in single if s["line_id"] == "oviedo-llanes-santander") == 45
    assert sum(1 for s in single if s["line_id"] == "santander-bilbao-concordia") == 19
    assert sum(1 for s in single if s["line_id"] == "asuncion-aranguren") == 50
    assert sum(1 for s in single if s["line_id"] == "xativa-alcoi") == 11
    assert sum(1 for s in single if s["line_id"] == "bobadilla-ronda-algeciras") == 15
    assert sum(1 for s in single if s["line_id"] == "antequera-av-las-maravillas") == 4
    assert sum(1 for s in single if s["line_id"] == "enlace-cambiador-antequera") == 2
    assert sum(1 for s in single if s["line_id"] == "moreda-guadix-almeria") == 9
    assert sum(1 for s in single if s["line_id"] == "enlace-moreda") == 1
    assert sum(1 for s in single if s["line_id"] == "murcia-cartagena") == 4
    assert sum(1 for s in single if s["line_id"] == "alicante-elx-murcia") == 12
    assert sum(1 for s in single if s["line_id"] == "chinchilla-murcia") == 7
    assert sum(1 for s in single if s["line_id"] == "rampa-pajares") == 8
    assert sum(1 for s in single if s["line_id"] == "la-isla-san-nicolas") == 7
    assert sum(1 for s in single if s["line_id"] == LAV_BADAJOZ) == 9
    assert {
        s["id"]
        for s in single
        if s["line_id"] in {LEON_GIJON, "variante-olloniego", "villallana-ujo"}
    } == {
        f"{LEON_GIJON}:padrun-sur:padrun-norte",
        "variante-olloniego:padrun-sur:padrun-norte",
        f"{LEON_GIJON}:desvio-villallana:ujo-sur",
        "villallana-ujo:desvio-villallana:ujo-sur",
    }
    assert sum(1 for s in single if s["line_id"] == "ourense-vigo-guixar") == 20
    assert sum(1 for s in single if s["line_id"] == "guillarei-tui") == 3
    assert sum(1 for s in single if s["line_id"] == "enlace-guillarei") == 1
    assert sum(1 for s in single if s["line_id"] == "angueira-vilagarcia") == 5
    assert sum(1 for s in single if s["line_id"] == "faxil-san-amaro") == 2
    assert sum(1 for s in single if s["line_id"] == "arcade-redondela") == 6
    assert sum(1 for s in single if s["line_id"] == "conv-ourense-santiago") == 7
    assert sum(1 for s in single if s["line_id"] == "medina-zamora-sanabria") == 15
    assert sum(1 for s in single if s["line_id"] == "caceres-valencia-de-alcantara") == 4
    assert sum(1 for s in single if s["line_id"] == "merida-zafra-los-rosales") == 17
    assert sum(1 for s in single if s["line_id"] == "zafra-huelva") == 12
    assert sum(1 for s in single if s["line_id"] == "cordoba-sevilla-convencional") == 7
    assert sum(1 for s in single if s["line_id"] == "ciudad-real-puertollano-merida") == 22
    assert sum(1 for s in single if s["line_id"] == "utrera-osuna-bobadilla") == 15
    assert [
        s["tracks"] for s in data["segments"] if s["line_id"] == "bobadilla-el-chorro-malaga"
    ] == [1] * 4 + [2] * 2
    assert [s["tracks"] for s in data["segments"] if s["line_id"] == "villabona-aviles"] == [
        2,
        2,
        2,
        1,
    ]
    assert sum(1 for s in single if s["line_id"] == "guadalajara-casetas") == 7
    assert sum(1 for s in single if s["line_id"] == "enlace-cambiador-plasencia-de-jalon") == 2
    henares = [s for s in data["segments"] if s["line_id"] == "madrid-guadalajara"]
    assert [s["tracks"] for s in henares] == [2, 2, 2, 4, 4, 2]
    pasillo = [s for s in data["segments"] if s["line_id"] == "enlace-pasillo-verde"]
    assert [s["tracks"] for s in pasillo] == [2, 2, 2]
    sol = [s for s in data["segments"] if s["line_id"] == "enlace-tunel-sol"]
    assert [s["tracks"] for s in sol] == [2, 2]
    # en la de Venta de Baños a Burgos, de Soto de Cerrato a Burgos
    assert sum(1 for s in single if s["line_id"] == LAV_BURGOS) == 3
    # en la de Olmedo a Ourense, de Medina del Campo AV a Coreses, la salida de Zamora, de Pedralba
    # a Vilavella y la llegada a Ourense
    assert sum(1 for s in single if s["line_id"] == LAV_OURENSE) == 7
    # en la de Valladolid a León, la salida de Valladolid, de Cerrato a Las Barreras por Palencia
    # y de Las Arenas a Vilecha
    assert [s["id"].split(":")[1] for s in single if s["line_id"] == LAV_LEON] == [
        "valladolid-campo-grande",
        "bif-cerrato",
        "palencia",
        "bif-las-arenas",
    ]
    assert [sum(1 for s in single if s["line_id"] == line) for line in EXTREMADURA] == [
        10,
        9,
        2,
        4,
    ]
    # en la de Monforte del Cid a Murcia, los dos tramos entre Orihuela y El Reguerón
    assert [s["id"].split(":")[1] for s in single if s["line_id"] == LAV_MURCIA] == [
        "callosa-de-segura-cox",
        "orihuela-miguel-hernandez",
        "beniel",
    ]
    # de Antequera a Granada, vía única desde la bifurcación Archidona: 6 de sus 9 tramos
    assert [s["id"].split(":")[1] for s in single if s["line_id"] == LAV_GRANADA] == [
        "bif-archidona",
        "bif-riofrio",
        "loja",
        "bif-tocon",
        "pb-illora",
        "bif-la-chana",
    ]
    assert sum(1 for s in data["segments"] if s["line_id"] == JAEN and s["tracks"] == 1) == 3
    assert sum(1 for s in single if s["line_id"] == "enlace-espeluy") == 1
    assert sum(1 for s in data["segments"] if s["line_id"] == MZCR and s["tracks"] == 1) == 3
    assert sum(1 for s in data["segments"] if s["line_id"] == LBMG and s["tracks"] == 1) == 6
    assert [line["id"] for line in data["lines"]] == [
        LAV,
        CONV,
        MZCR,
        JAEN,
        LBMG,
        ALBACETE,
        LAV_MALAGA,
        LAV_GRANADA,
        BCN,
        LAV_VALENCIA,
        BYPASS_ZARAGOZA,
        BYPASS_LLEIDA,
        LAV_ALICANTE,
        LAV_MURCIA,
        MEDITERRANEO,
        LINK_MONFORTE,
        LAV_VALLADOLID,
        *EXTREMADURA,
        LAV_LEON,
        LAV_OURENSE,
        LAV_BURGOS,
        LEON_GIJON,
        BURGOS_VITORIA,
        LAV_SANTIAGO,
        EJE_ATLANTICO,
        SEVILLA_CADIZ,
        LAV_FIGUERES,
        "lav-la-sagra-toledo",
        "lav-zaragoza-huesca",
        "barcelona-girona-portbou",
        TARRAGONA_BARCELONA,
        "valencia-xativa-alicante",
        "madrid-avila-valladolid",
        "palencia-santander",
        "zaragoza-castejon-logrono",
        "castejon-pamplona",
        "miranda-bilbao",
        "sevilla-huelva",
        "enlace-soto-de-cerrato",
        "enlace-aljucen-la-garrovilla",
        "enlace-atocha-chamartin",
        "vitoria-irun",
        "variante-olloniego",
        "enlace-la-encina-caudete",
        "enlace-principe-pio-pinar",
        "avila-salamanca",
        "medina-del-campo-salamanca",
        "enlace-medina-av-salamanca",
        "logrono-miranda",
        "enlace-el-chaparral-arroyo-de-la-herrera",
        "enlace-gobantes-bobadilla",
        "enlace-conxo",
        "pamplona-altsasu",
        "enlace-altsasu-vitoria",
        "llers-frontera-pertus",
        "tortosa-l-aldea",
        "salou-tarragona",
        "portbou-iberico",
        "portbou-estandar",
        "lleida-la-pobla",
        "badajoz-elvas",
        "enlace-blancales-yeles",
        "barcelona-sants-franca",
        "sant-vicenc-vilafranca",
        "hospitalet-sants",
        "enlace-perales-del-rio",
        "enlace-jesus-joaquin-sorolla",
        "lleida-valls-sant-vicenc",
        "la-plana-reus",
        "reus-bif-vila-seca",
        "zaragoza-delicias-miraflores",
        "miraflores-caspe-reus",
        "miraflores-tardienta-lleida",
        "enlace-cambiador-zaragoza",
        "canfranc-huesca",
        "zaragoza-teruel-sagunt",
        "enlace-pasillo-verde",
        "villalba-segovia",
        "villallana-ujo",
        "guadalajara-casetas",
        "madrid-guadalajara",
        "torralba-soria",
        "valladolid-burgos",
        "venta-de-banos-palencia",
        "ramal-magaz",
        "palencia-leon",
        "enlace-cambiador-villamuriel",
        "enlace-cambiador-burgos",
        "enlace-cambiador-vilecha",
        "enlace-cambiador-clasificacion",
        "enlace-quintana-raneros",
        "villabona-aviles",
        "astorga-ponferrada",
        "ponferrada-monforte",
        "monforte-ourense",
        "monforte-lugo-coruna",
        "betanzos-ferrol",
        "ourense-vigo-guixar",
        "guillarei-tui",
        "enlace-guillarei",
        "angueira-vilagarcia",
        "faxil-san-amaro",
        "arcade-redondela",
        "conv-ourense-santiago",
        "medina-zamora-sanabria",
        "caceres-valencia-de-alcantara",
        "merida-zafra-los-rosales",
        "zafra-huelva",
        "cordoba-sevilla-convencional",
        "ciudad-real-puertollano-merida",
        "utrera-osuna-bobadilla",
        "bobadilla-el-chorro-malaga",
        "ferrol-ribadeo",
        "ribadeo-pravia",
        "pravia-trubia",
        "oviedo-trubia",
        "oviedo-llanes-santander",
        "santander-bilbao-concordia",
        "asuncion-aranguren",
        "xativa-alcoi",
        "bobadilla-ronda-algeciras",
        "antequera-av-las-maravillas",
        "enlace-cambiador-antequera",
        "moreda-guadix-almeria",
        "enlace-moreda",
        "murcia-cartagena",
        "alicante-elx-murcia",
        "chinchilla-murcia",
        "rampa-pajares",
        "la-isla-san-nicolas",
        "enlace-bif-la-isla",
        "enlace-montijo-este",
        "enlace-montijo-oeste",
        "enlace-cambiador-majarabique",
        "enlace-tunel-sol",
        "enlace-cambiador-plasencia-de-jalon",
        "enlace-espeluy",
        "bilbao-pasaia",
        "pasaia-frontera-bidasoa",
        "enlace-grisen",
        "enlace-san-jeronimo",
    ]
    # Los accesos de Planetario y El Chaparral ya tienen vía propia en el índice.
    assert "conv-madrid-extremadura" not in connections
    enlace = "enlace-el-chaparral-arroyo-de-la-herrera"
    assert enlace not in connections
    for nodo, vecina in (
        ("bif-el-chaparral", MADRID_PLASENCIA),
        ("arroyo-de-la-herrera", LAV_BADAJOZ),
    ):
        assert {n["line_id"] for n in data["nodes"] if n["id"] == nodo} == {enlace, vecina}
    planetario = sorted(n["line_id"] for n in data["nodes"] if n["id"] == "bif-planetario")
    assert planetario == [CONV, MADRID_PLASENCIA]
    # Los dos accesos a Guadix ya tienen trazado. Los trenes de Granada evitan Moreda.
    assert "conv-linares-almeria" not in connections
    assert "conv-moreda-almeria" not in connections
    assert "conv-murcia-cartagena" not in connections
    assert "conv-alicante-murcia" not in connections
    assert "conv-chinchilla-murcia-cartagena" not in connections
    assert "conv-rampa-de-pajares" not in connections
    assert "conv-murcia-albacete-por-cieza" not in connections
    assert {v["line_id"] for v in data["nodes"] if v["id"] == "aguja-el-regueron"} == {
        LAV_MURCIA,
        "alicante-elx-murcia",
    }
    assert {v["line_id"] for v in data["nodes"] if v["id"] == "bif-el-regueron"} == {
        LAV_MURCIA,
        "murcia-cartagena",
    }
    for n, ids in [
        ("moreda", {LBMG, "moreda-guadix-almeria"}),
        ("bif-almeria", {LBMG, "enlace-moreda"}),
        ("bif-granada", {"enlace-moreda", "moreda-guadix-almeria"}),
    ]:
        assert {v["line_id"] for v in data["nodes"] if v["id"] == n} == ids
    # Las líneas de Málaga y Granada y su enlace ya son navegables.
    assert "av-antequera-granada" not in connections and "lav-cordoba-malaga" not in connections
    assert "lav-antequera-malaga" not in connections
    assert "enlace-malaga-granada" not in connections
    for nodo, vecina in (("bif-gobantes", LAV_MALAGA), ("bif-bobadilla", LAV_GRANADA)):
        assert {n["line_id"] for n in data["nodes"] if n["id"] == nodo} == {
            "enlace-gobantes-bobadilla",
            vecina,
        }
    # En Ciudad Real la 522 enlaza con la 520. La 010 comparte el punto en el mapa.
    memberships = {
        node_id: sorted(n["line_id"] for n in data["nodes"] if n["id"] == node_id)
        for node_id in ("manzanares", "ciudad-real", "puertollano", "daimiel")
    }
    assert memberships == {
        "manzanares": [CONV, MZCR],
        "ciudad-real": ["ciudad-real-puertollano-merida", LAV, MZCR],
        "puertollano": ["ciudad-real-puertollano-merida", LAV],
        "daimiel": [MZCR],
    }
    for node_id in ("manzanares", "ciudad-real", "puertollano"):
        assert sum(1 for f in data["node_features"]["features"] if f["id"] == node_id) == 1
    # los nodos compartidos conservan la descripción de la línea que los define
    ciudad_real = next(
        n for n in data["nodes"] if n["id"] == "ciudad-real" and n["line_id"] == MZCR
    )
    assert (
        ciudad_real["km"] > 64
        and "Primera estación con parada comercial" in (ciudad_real["description"])
    )


async def test_la_longitud_publicada_usa_los_extremos_del_recorrido(
    client: httpx.AsyncClient,
) -> None:
    for line_id, expected in ((LAV, 470.386), (LAV_BURGOS, 86.272)):
        detail = (await client.get(f"/api/lines/{line_id}")).json()
        assert detail["line"]["length_km"] == expected
        assert abs(expected - sum(s["length_km"] for s in detail["segments"])) < 0.01


async def test_segments_carry_their_attributes_with_source_and_date(
    client: httpx.AsyncClient, dsn: str
) -> None:
    from oniel.db.pool import connect

    # una fila por tramo y atributo, también tras importar la red dos veces
    async with connect(dsn) as conn:
        rows = await conn.fetch("SELECT segment_id, attribute, value FROM segment_attributes")
        columns = await conn.fetch("SELECT id, tracks, max_speed_kmh, source_id FROM segments")
        ancho_sanabria = await conn.fetchval(
            "SELECT gauge_mm FROM lines WHERE id = 'medina-zamora-sanabria'"
        )
    # el número de vías y los tres de señalización, en los 94 tramos
    gauge = {r["segment_id"] for r in rows if r["attribute"] == "gauge"}
    speed = {r["segment_id"]: r["value"] for r in rows if r["attribute"] == "max_speed_kmh"}
    wire = {r["segment_id"]: r["value"] for r in rows if r["attribute"] == "electrification"}
    # los 35 son los tramos de la línea de Valencia a Camp de Tarragona; los 5, la de Madrid a
    # Valladolid; los 13, 13, 2 y 4 del
    # final, los de las cuatro líneas de Extremadura
    assert len(rows) - len(gauge) - len(speed) - len(wire) == 4 * (
        13
        + 25
        + 3
        + 2
        + 6
        + 7
        + 8
        + 8
        + 20
        + 14
        + 2
        + 9
        + 8
        + 35
        + 5
        + 1
        + 13
        + 13
        + 2
        + 4
        + 8
        + 13
        + 4
        + 15  # la de León a Gijón con los desdoblamientos de El Padrún y Villallana
        + 8  # la de Burgos a Vitoria, incluido el acceso común
        + 3  # la de Ourense a Santiago
        + 17  # la de A Coruña a Vigo, con las agujas de Faxil, San Amaro y Arcade
        + 16  # la de Sevilla a Cádiz
        + 7  # la de Barcelona a Figueres
        + 1  # el ramal de Toledo
        + 2  # la línea de Huesca
        + 27  # la de Barcelona a Portbou, con la bifurcación de Aragó
        + 2  # de Aragó a Estació de França, sin duplicar el túnel de Sants
        + (6 + 1)  # la 240 y el enlace por la 276
        + 8  # la de Tarragona a Barcelona por la costa
        + 12  # la de València a Alicante por Xàtiva
        + 27  # la de Madrid a Valladolid por Ávila
        + 21  # la de Palencia a Santander
        + (18 + 5)  # las de Zaragoza a Logroño y de Castejón a Pamplona
        + 3  # la de Miranda de Ebro a Bilbao
        + 2  # los dos tramos propios de Haro
        + 13  # Sevilla a Huelva por San Jerónimo
        + (1 + 1 + 3 + 2)  # Soto de Cerrato, Aljucén y los túneles de Recoletos y Sol
        + 3  # Plasencia de Jalón, dos tramos de ancho estándar y uno ibérico
        + 4  # Dos cortes en la 400, uno en la 402 y la directa 404
        + 20  # Vitoria–Irún
        + 5  # ampliación a La Encina y enlace a Caudete
        + 8  # el acceso de Príncipe Pío
        + 16  # quince tramos propios y la división del acceso en Ávila
        + 14  # la 120, el enlace y el corte en la LAV
        + 1  # la 534
        + 1  # la 014
        + 2  # la 842 y la división de la 822
        + 6  # cinco tramos de Pamplona a Altsasu y el enlace hacia Vitoria
        + 2  # Llers, boca sur y frontera del Pertús
        + 3  # dos tramos de Tortosa y uno de Salou
        + 2  # los dos tramos de Portbou
        + 18  # de Lleida a La Pobla de Segur, incluido el acceso por la 206
        + 1  # Badajoz a la frontera portuguesa
        + 1  # enlace de Blancales a Yeles
        + 1  # la 068 desde Vallecas a Los Gavilanes
        + 3  # dos tramos de la 044 y la bifurcación Jesús en la 040
        + 18
        + 3
        + 1  # Valls, La Plana a Reus y el acceso por Vila-seca
        + 3
        + 23  # de Zaragoza a Reus por Caspe
        + 15  # de Miraflores a Lleida por Tardienta
        + 4  # dos tramos del cambiador y una división en cada acceso
        + 17  # dieciséis de Canfranc y la división de la vía mixta en Hoya de Huesca
        + 39  # el acceso hasta la aguja de la CIM es el de la 200
        + 3  # Príncipe Pío a Atocha por el Pasillo Verde
        + 14  # Villalba a Segovia por Cercedilla
        + 6  # Torralba a Soria
        + 17  # Valladolid a Burgos y las dos entradas de Palencia
        + 18  # Palencia a León por Sahagún
        + 6  # cuatro del cambiador y dos agujas en la 084
        + 5  # acceso al cambiador de Burgos y aguja en la 100
        + 10  # tres agujas y siete tramos de enlace en León
        + 4  # de Villabona a Avilés por Nubledo
        + 13  # de Quintana-Raneros a Ponferrada
        + 22  # por el Sil y el Miño hasta Ourense
        + 29  # de Monforte de Lemos a A Coruña
        + 10  # de la aguja de Betanzos a Ferrol
        + 20
        + 3
        + 1  # Ourense–Guixar, Guillarei–Tui y enlace
        + 1
        + 5
        + 2
        + 6  # aguja de Redondela, Padrón, Portela y Cesantes
        + 7  # de Coto da Torre a A Grandeira
        + 2
        + 15  # aguja de Zamora, Valorio y los tramos propios de la 820 y la 822
        + 4  # de Cáceres a Valencia de Alcántara
        + 17  # desde Mérida hasta la aguja de Los Rosales
        + 12  # entre las agujas de Zafra y Huelva
        + 12  # de Córdoba a Los Naranjos
        + 22  # de Ciudad Real a Mérida
        + 15  # de la bifurcación Utrera a Bobadilla
        + 6  # de Bobadilla a Málaga por El Chorro
        + 51  # de Ferrol a Ribadeo
        + 35
        + 9
        + 9  # de Ribadeo a Oviedo, con una sola entrada a Trubia
        + 53  # de Oviedo a Santander
        + 38  # de Santander a Bilbao La Concordia
        + 50  # de La Asunción Universidad a Aranguren
        + 11  # de Xàtiva a Alcoi
        + 15  # de Bobadilla a Algeciras
        + 9
        + 1  # de Moreda a Almería y el enlace con Granada
        + 4  # El Reguerón a Cartagena
        + 13  # Doce tramos propios de la 336 y la división del acceso de Murcia
        + 8  # Chinchilla a Murcia
        + 9  # Rampa de Pajares
        + 1  # Variante de Olloniego
        + 1  # Villallana – Ujo por el río Lena
        + 4
        + 2  # acceso a Antequera AV desde la aguja de Las Maravillas y cambiador
        + 35  # Guadalajara a Casetas por el valle del Jalón
        + 6  # Chamartín a Guadalajara por la vía de contorno
        + 7
        + 3  # La Isla – San Nicolás y sus tres enlaces con la 026
        + 3  # De la 010 a la 400 por el cambiador de Majarabique
        + 1  # El puesto de Íllora divide el tramo de Tocón a La Chana
        + 63  # La E1 entre Matiko y Pasaia
        + 15  # De Pasaia al límite del Bidasoa
        + 1  # De Grisén a Cabañas de Ebro
        + 1  # De Majarabique a San Jerónimo
    )
    # la velocidad declarada, solo donde OpenStreetMap no la trae o la trae mal: tres tramos de
    # la alta velocidad de Barcelona, a la salida de Zaragoza y a la entrada y la salida de
    # Lleida, y el de la convencional de Extremadura que entra en Navalmoral de la Mata por la
    # plataforma de la línea nueva
    access_speed = {k: v for k, v in speed.items() if k.startswith("enlace-principe-pio-pinar:")}
    assert sorted(access_speed.values()) == [120] * 2 + [125] * 2 + [140] * 4
    teruel_speed = {k: v for k, v in speed.items() if k.startswith("zaragoza-teruel-sagunt:")}
    # La salida de Delicias ocupa el primer tramo de la 200 y conserva sus atributos.
    # El enlace a la 214 se recorre a 30. A partir de Cuarte cambia el límite de la 610.

    assert Counter(teruel_speed.values()) == {30: 1, 160: 4, 200: 21, 100: 4, 140: 3, 95: 6}
    assert teruel_speed["zaragoza-teruel-sagunt:aguja-cim-zaragoza:aguja-cim-teruel"] == 30
    assert teruel_speed["zaragoza-teruel-sagunt:teruel:puerto-escandon"] == 100
    assert teruel_speed["zaragoza-teruel-sagunt:masadas-blancas:caudiel"] == 95
    henares_speed = {k: v for k, v in speed.items() if k.startswith("madrid-guadalajara:")}
    assert Counter(henares_speed.values()) == {85: 1, 120: 1, 100: 1, 140: 1, 160: 2}
    jalon_speed = {k: v for k, v in speed.items() if k.startswith("guadalajara-casetas:")}
    assert Counter(jalon_speed.values()) == {160: 22, 155: 6, 140: 7}
    soria_speed = {k: v for k, v in speed.items() if k.startswith("torralba-soria:")}
    assert Counter(soria_speed.values()) == {155: 6}
    norte_speed = {
        k: v
        for k, v in speed.items()
        if k.startswith(("valladolid-burgos:", "venta-de-banos-palencia:", "ramal-magaz:"))
    }
    assert Counter(norte_speed.values()) == {160: 15, 140: 2}
    sahagun_speed = {k: v for k, v in speed.items() if k.startswith("palencia-leon:")}
    assert Counter(sahagun_speed.values()) == {160: 12, 120: 1, 90: 5}
    quintana = {k: v for k, v in speed.items() if k.startswith("enlace-quintana-raneros:")}
    assert Counter(quintana.values()) == {90: 2, 155: 1}
    aviles = {k: v for k, v in speed.items() if k.startswith("villabona-aviles:")}
    assert Counter(aviles.values()) == {85: 3, 80: 1}
    bierzo = {k: v for k, v in speed.items() if k.startswith("astorga-ponferrada:")}
    assert Counter(bierzo.values()) == {155: 5, 135: 8}
    sil = {
        k: v
        for k, v in speed.items()
        if k.startswith(("ponferrada-monforte:", "monforte-ourense:"))
    }
    assert Counter(sil.values()) == {160: 3, 120: 12, 155: 7}
    lugo = {k: v for k, v in speed.items() if k.startswith("monforte-lugo-coruna:")}
    assert Counter(lugo.values()) == {160: 19, 105: 10}
    ferrol = {k: v for k, v in speed.items() if k.startswith("betanzos-ferrol:")}
    assert Counter(ferrol.values()) == {90: 10}
    mino = {
        k: v
        for k, v in speed.items()
        if k.startswith(("ourense-vigo-guixar:", "guillarei-tui:", "enlace-guillarei:"))
    }
    assert Counter(mino.values()) == {160: 6, 155: 13, 105: 2, 90: 3, 85: 1}
    variantes = {
        k: v
        for k, v in speed.items()
        if k.startswith(("angueira-vilagarcia:", "faxil-san-amaro:", "arcade-redondela:"))
    }
    assert Counter(variantes.values()) == {135: 4, 105: 5, 85: 2, 80: 2}
    carballino = {k: v for k, v in speed.items() if k.startswith("conv-ourense-santiago:")}
    assert Counter(carballino.values()) == {125: 6, 45: 1}
    salida_medina = "medina-zamora-sanabria:medina-del-campo:fin-catenaria-medina-zamora"
    valorio = f"{LAV_OURENSE}:aguja-zamora:bif-valorio"
    sanabria = {
        s["segment_id"]
        for s in rows
        if s["attribute"] == "tracks" and s["segment_id"].startswith("medina-zamora-sanabria:")
    }
    assert len(sanabria) == 15 and salida_medina in sanabria
    salida_caceres = "caceres-valencia-de-alcantara:caceres:fin-catenaria-caceres"
    alcantara = {
        s["segment_id"]
        for s in rows
        if s["attribute"] == "tracks"
        and s["segment_id"].startswith("caceres-valencia-de-alcantara:")
    }
    assert len(alcantara) == 4 and salida_caceres in alcantara
    salida_merida = "merida-zafra-los-rosales:merida:fin-catenaria-merida"
    zafra = {
        s["segment_id"]
        for s in rows
        if s["attribute"] == "tracks" and s["segment_id"].startswith("merida-zafra-los-rosales:")
    }
    assert len(zafra) == 17 and salida_merida in zafra
    jabugo = {
        s["segment_id"]
        for s in rows
        if s["attribute"] == "tracks" and s["segment_id"].startswith("zafra-huelva:")
    }
    assert len(jabugo) == 12
    palma = {
        s["segment_id"]
        for s in rows
        if s["attribute"] == "tracks"
        and s["segment_id"].startswith("cordoba-sevilla-convencional:")
    }
    assert len(palma) == 12
    buey = {
        s["segment_id"]
        for s in rows
        if s["attribute"] == "tracks"
        and s["segment_id"].startswith("ciudad-real-puertollano-merida:")
    }
    assert len(buey) == 22
    osuna = {
        s["segment_id"]
        for s in rows
        if s["attribute"] == "tracks" and s["segment_id"].startswith("utrera-osuna-bobadilla:")
    }
    assert len(osuna) == 15
    chorro = {
        s["segment_id"]
        for s in rows
        if s["attribute"] == "tracks" and s["segment_id"].startswith("bobadilla-el-chorro-malaga:")
    }
    assert len(chorro) == 6
    cantabrico = {
        s["segment_id"]
        for s in rows
        if s["attribute"] == "tracks" and s["segment_id"].startswith("ferrol-ribadeo:")
    }
    assert len(cantabrico) == 51
    occidente = {
        s["segment_id"]
        for s in rows
        if s["attribute"] == "tracks" and s["segment_id"].startswith("ribadeo-pravia:")
    }
    nalon = {
        s["segment_id"]
        for s in rows
        if s["attribute"] == "tracks" and s["segment_id"].startswith("pravia-trubia:")
    }
    capital_astur = {
        s["segment_id"]
        for s in rows
        if s["attribute"] == "tracks" and s["segment_id"].startswith("oviedo-trubia:")
    }
    assert (len(occidente), len(nalon), len(capital_astur)) == (35, 9, 9)
    oriente = {
        s["segment_id"]
        for s in rows
        if s["attribute"] == "tracks" and s["segment_id"].startswith("oviedo-llanes-santander:")
    }
    assert len(oriente) == 53
    bilbao = {
        s["segment_id"]
        for s in rows
        if s["attribute"] == "tracks" and s["segment_id"].startswith("santander-bilbao-concordia:")
    }
    assert len(bilbao) == 38
    robla = {
        s["segment_id"]
        for s in rows
        if s["attribute"] == "tracks" and s["segment_id"].startswith("asuncion-aranguren:")
    }
    assert len(robla) == 50
    alcoi = {
        s["segment_id"]
        for s in rows
        if s["attribute"] == "tracks" and s["segment_id"].startswith("xativa-alcoi:")
    }
    assert len(alcoi) == 11
    ronda = {
        s["segment_id"]
        for s in rows
        if s["attribute"] == "tracks" and s["segment_id"].startswith("bobadilla-ronda-algeciras:")
    }
    assert len(ronda) == 15
    guadix = {
        s["segment_id"]
        for s in rows
        if s["attribute"] == "tracks" and s["segment_id"].startswith("moreda-guadix-almeria:")
    }
    enlace_moreda = {"enlace-moreda:bif-almeria:bif-granada"}
    assert len(guadix) == 9
    cartagena = {
        s["segment_id"]
        for s in rows
        if s["attribute"] == "tracks" and s["segment_id"].startswith("murcia-cartagena:")
    }
    assert len(cartagena) == 4
    elx = {
        s["segment_id"]
        for s in rows
        if s["attribute"] == "tracks" and s["segment_id"].startswith("alicante-elx-murcia:")
    }
    assert len(elx) == 12
    acceso_alacant = "alicante-elx-murcia:aguja-alicante-iberica:bif-alacant"
    assert acceso_alacant in elx
    # El límite de la catenaria y la máxima antes de la bifurcación no están documentados.
    elx_desde_bifurcacion = elx - {acceso_alacant}
    cieza = {
        s["segment_id"]
        for s in rows
        if s["attribute"] == "tracks" and s["segment_id"].startswith("chinchilla-murcia:")
    }
    assert len(cieza) == 8
    rampa = {
        s["segment_id"]
        for s in rows
        if s["attribute"] == "tracks" and s["segment_id"].startswith("rampa-pajares:")
    }
    assert len(rampa) == 9
    maravillas = {
        s["segment_id"]
        for s in rows
        if s["attribute"] == "tracks" and s["segment_id"].startswith("antequera-av-las-maravillas:")
    }
    cambiador_antequera = {
        s["segment_id"]
        for s in rows
        if s["attribute"] == "tracks" and s["segment_id"].startswith("enlace-cambiador-antequera:")
    }
    majarabique = {
        s["segment_id"]
        for s in rows
        if s["attribute"] == "tracks"
        and s["segment_id"].startswith("enlace-cambiador-majarabique:")
    }
    assert len(majarabique) == 3
    assert len(maravillas) == 4 and len(cambiador_antequera) == 2
    limites_790 = {
        40: ["la-espina", "guardo"],
        70: [
            "guardo-apeadero",
            "santibanez-de-la-pena",
            "villaverde-tarilonte",
            "castrejon-de-la-pena",
            "vado-cervera",
            "salinas-de-pisuerga",
            "montes-claros",
            "las-rozas-de-valdearroyo",
            "llano-valdearroyo",
            "arija",
            "colegio-zalla",
            "zalla",
        ],
        60: ["cillamayor", "mataporquera", "espinosa-de-los-monteros", "quintana-de-los-prados"],
        50: [
            "los-carabeos",
            "cabanas-de-virtus",
            "soncillo",
            "robredo-ahedo",
            "dosante-cidad",
            "pedrosa-merindad",
            "sotoscueva",
            "redondo",
            "bercedo-montija",
            "cadagua",
            "mercadillo-villasana",
            "ungo-nava",
            "arla-berron",
            "la-calzada-balmaseda",
        ],
        80: ["ibarra", "aranguren-apeadero"],
    }
    velocidad_790 = {p: v for v, origenes in limites_790.items() for p in origenes}
    hilo_790 = [
        "aranguren-apeadero",
        "balmaseda",
        "colegio-zalla",
        "ibarra",
        "la-calzada-balmaseda",
        "la-herrera-zalla",
        "zalla",
    ]
    limites_780 = {
        100: {"valdecilla-la-marga", "la-cantabrica"},
        70: {
            "astillero",
            "orejo",
            "puente-aguero",
            "beranga",
            "limpias",
            "marron",
            "udalla",
            "gibaja",
            "kastrexana",
            "santa-agueda",
        },
        60: {"karrantza", "villaverde-de-trucios", "mimetiz", "basurto-hospital", "ametzola"},
        50: {"arzentales", "traslavina"},
    }
    velocidad_780 = {p: v for v, origenes in limites_780.items() for p in origenes}
    sin_hilo_780 = {
        "orejo",
        "puente-aguero",
        "villaverde-de-pontones",
        "hoz-de-anero",
        "beranga",
        "gama",
        "cicero",
        "treto",
        "limpias",
        "marron",
        "udalla",
        "gibaja",
    }
    cien = {
        "oviedo",
        "la-corredoria",
        "parque-principado",
        "colloto",
        "meres",
        "fonciello",
        "cabezon-de-la-sal",
        "puente-san-miguel",
        "torrelavega-centro",
    }
    sesenta = {
        "sebares",
        "soto-de-duenas",
        "ozanes",
        "policlinico",
        "arriondas",
        "fuentes",
        "torano",
        "cuevas",
        "llovio",
        "ribadesella",
    }
    setenta = {
        "camango",
        "belmonte-de-pria",
        "nueva",
        "villahormes",
        "posada",
        "balmori",
        "celorio",
        "poo",
        "san-vicente-de-la-barquera",
        "el-barcenal",
        "roiz",
        "treceno",
    }
    sin_hilo = setenta | {
        "ribadesella",
        "llanes",
        "san-roque-del-acebal",
        "vidiago",
        "pendueles",
        "colombres",
        "unquera",
        "pesues",
    }
    costa_astur_60 = {
        "cadavedo",
        "tablizo",
        "ballota",
        "santa-marina",
        "novellana",
        "valdredo",
        "soto-de-luina",
        "san-cosme",
        "san-martin-de-luina",
        "la-magdalena",
        "villademar",
        "cudillero",
    }
    con_catenaria = {"cudillero", "el-pito-pinera", "muros-del-nalon", "los-cabos", "santianes"}
    costa_60 = {"cerdido", "a-cuqueira", "viveiro", "viveiro-apeadero"}
    costa_70 = {
        "moeche",
        "labacengos",
        "entrambarrias",
        "espasante",
        "loiba",
        "o-barqueiro",
        "o-vicedo",
        "mosende",
        "folgueiro",
        "covas-de-viveiro",
        "xuances",
        "xove-pobo",
        "xove",
        "lago",
        "bidueiros",
    }
    cabecera_malaga = "bobadilla-el-chorro-malaga:acceso-malaga-superficie:malaga-maria-zambrano"
    assert cabecera_malaga in chorro and cabecera_malaga not in speed
    interior_osuna = {"acceso-arahal", "arahal", "marchena", "osuna"}
    via_antequera = {"aguja-antequera-norte", "antequera-santa-ana"}
    # Al sur de la estación la velocidad se lee directamente en las vías de OSM.
    sur_antequera = {"aguja-antequera-sur", "aguja-las-maravillas"}
    assert {
        r["id"]: (r["max_speed_kmh"], r["source_id"])
        for r in columns
        if r["id"] in osuna and r["id"].split(":")[1] in sur_antequera
    } == {
        "utrera-osuna-bobadilla:aguja-antequera-sur:aguja-las-maravillas": (
            155,
            "osm-relation-20962536",
        ),
        "utrera-osuna-bobadilla:aguja-las-maravillas:bobadilla": (160, "osm-relation-11149219"),
    }
    assert not any(k in speed for k in osuna if k.split(":")[1] in via_antequera | sur_antequera)
    calatrava = {"ciudad-real", "bif-poblete", "canada-de-calatrava", "calatrava"}
    refineria = {"puertollano", "acceso-refineria-puertollano", "puertollano-mercancias"}
    alcudia = {
        "brazatortas-veredas",
        "caracollera",
        "almadenejos-almaden",
        "guadalmez-los-pedroches",
        "cabeza-del-buey",
    }

    leon_av = {
        "enlace-cambiador-vilecha:aguja-cambiador-vilecha:cambiador-vilecha",
        "enlace-cambiador-clasificacion:bif-estadio-municipal:cambiador-clasificacion",
    }
    leon_ib = {
        "enlace-cambiador-vilecha:cambiador-vilecha:aguja-iberica-vilecha",
        "enlace-cambiador-clasificacion:cambiador-clasificacion:bif-clasificacion",
    }
    assert not (leon_av | leon_ib).intersection(speed)
    anden = "palencia-leon:entrada-leon:leon"
    assert anden not in sahagun_speed
    aguja_av = {k for k in speed if k.startswith("enlace-cambiador-villamuriel:")}
    salida_villamuriel = (
        "enlace-cambiador-villamuriel:cambiador-villamuriel:bif-villamuriel-de-cerrato"
    )
    assert salida_villamuriel not in speed
    burgos_av = {
        "enlace-cambiador-burgos:burgos-rosa-manzano:salida-estandar-burgos",
        "enlace-cambiador-burgos:salida-estandar-burgos:cambiador-burgos",
    }
    burgos_ib = {
        "enlace-cambiador-burgos:cambiador-burgos:salida-iberica-burgos",
        "enlace-cambiador-burgos:salida-iberica-burgos:aguja-cambiador-burgos",
    }
    assert len(burgos_av.intersection(speed)) == len(burgos_ib.intersection(speed)) == 1
    segovia_speed = {k: v for k, v in speed.items() if k.startswith("villalba-segovia:")}
    assert Counter(segovia_speed.values()) == {90: 5, 100: 9}
    assert segovia_speed["villalba-segovia:los-molinos-guadarrama:cercedilla"] == 90
    assert segovia_speed["villalba-segovia:cercedilla:tablada"] == 100
    pasillo_speed = {k: v for k, v in speed.items() if k.startswith("enlace-pasillo-verde:")}
    sol_speed = {k: v for k, v in speed.items() if k.startswith("enlace-tunel-sol:")}
    assert sol_speed == {
        "enlace-tunel-sol:madrid-puerta-de-atocha:paso-nuevos-ministerios-sol": 80,
        "enlace-tunel-sol:paso-nuevos-ministerios-sol:madrid-chamartin": 85,
    }
    assert pasillo_speed == {
        "enlace-pasillo-verde:madrid-principe-pio:paso-piramides": 85,
        "enlace-pasillo-verde:paso-piramides:bif-santa-catalina-pasillo-verde": 115,
        "enlace-pasillo-verde:bif-santa-catalina-pasillo-verde:madrid-puerta-de-atocha": 70,
    }
    vegas = {k: v for k, v in speed.items() if k.startswith("la-isla-san-nicolas:")}
    assert len(vegas) == 7 and set(vegas.values()) == {200}
    assert {
        k: v
        for k, v in speed.items()
        if k not in vegas
        and k not in access_speed
        and k not in teruel_speed
        and k not in pasillo_speed
        and k not in sol_speed
        and k not in segovia_speed
        and k not in soria_speed
        and k not in norte_speed
        and k not in sahagun_speed
        and k not in quintana
        and k not in aviles
        and k not in bierzo
        and k not in sil
        and k not in lugo
        and k not in ferrol
        and k not in mino
        and k not in variantes
        and k not in carballino
        and k not in jalon_speed
        and k not in henares_speed
    } == {
        salida_medina: 50,
        "lleida-valls-sant-vicenc:lleida-pirineus:puigverd-de-lleida-artesa": 160,
        "lleida-valls-sant-vicenc:puigverd-de-lleida-artesa:juneda": 160,
        "lleida-valls-sant-vicenc:juneda:les-borges-blanques": 160,
        "lleida-valls-sant-vicenc:les-borges-blanques:la-floresta-les-garrigues": 160,
        "lleida-valls-sant-vicenc:la-floresta-les-garrigues:vinaixa": 160,
        "lleida-valls-sant-vicenc:vinaixa:vimbodi-i-poblet": 160,
        "lleida-valls-sant-vicenc:vimbodi-i-poblet:l-espluga-de-francoli-estacion": 160,
        "lleida-valls-sant-vicenc:l-espluga-de-francoli-estacion:montblanc": 160,
        "lleida-valls-sant-vicenc:montblanc:vilaverd": 160,
        "lleida-valls-sant-vicenc:vilaverd:la-riba": 160,
        "lleida-valls-sant-vicenc:la-riba:la-plana-picamoixons": 160,
        "lleida-valls-sant-vicenc:la-plana-picamoixons:valls": 160,
        "lleida-valls-sant-vicenc:valls:nulles-brafim": 160,
        "lleida-valls-sant-vicenc:nulles-brafim:vilabella": 160,
        "lleida-valls-sant-vicenc:vilabella:salomo": 160,
        "lleida-valls-sant-vicenc:salomo:roda-de-bera": 160,
        "lleida-valls-sant-vicenc:roda-de-bera:roda-de-mar": 160,
        "lleida-valls-sant-vicenc:roda-de-mar:sant-vicenc-de-calders": 160,
        "la-plana-reus:la-plana-picamoixons:alcover": 140,
        "la-plana-reus:alcover:la-selva-del-camp": 140,
        "la-plana-reus:la-selva-del-camp:reus": 140,
        "reus-bif-vila-seca:reus:bif-vila-seca": 135,
        "zaragoza-delicias-miraflores:zaragoza-delicias:zaragoza-portillo": 110,
        "zaragoza-delicias-miraflores:zaragoza-portillo:zaragoza-goya": 110,
        "zaragoza-delicias-miraflores:zaragoza-goya:zaragoza-miraflores": 110,
        "miraflores-caspe-reus:zaragoza-miraflores:la-cartuja-zaragoza": 110,
        "miraflores-caspe-reus:la-cartuja-zaragoza:fuentes-de-ebro": 140,
        "miraflores-caspe-reus:fuentes-de-ebro:quinto": 140,
        "miraflores-caspe-reus:quinto:la-zaida-sastago": 140,
        "miraflores-caspe-reus:la-zaida-sastago:la-puebla-de-hijar": 140,
        "miraflores-caspe-reus:la-puebla-de-hijar:samper": 140,
        "miraflores-caspe-reus:samper:escatron": 140,
        "miraflores-caspe-reus:escatron:caspe": 140,
        "miraflores-caspe-reus:caspe:val-de-pilas": 140,
        "miraflores-caspe-reus:val-de-pilas:fabara": 140,
        "miraflores-caspe-reus:fabara:nonaspe": 140,
        "miraflores-caspe-reus:nonaspe:faio-la-pobla-de-massaluca": 140,
        "miraflores-caspe-reus:faio-la-pobla-de-massaluca:riba-roja-d-ebre": 140,
        "miraflores-caspe-reus:riba-roja-d-ebre:flix": 140,
        "miraflores-caspe-reus:flix:asco": 140,
        "miraflores-caspe-reus:asco:mora-la-nova": 140,
        "miraflores-caspe-reus:mora-la-nova:capcanes": 130,
        "miraflores-caspe-reus:capcanes:marca-falset": 130,
        "miraflores-caspe-reus:marca-falset:pradell": 130,
        "miraflores-caspe-reus:pradell:duesaigues-l-argentera": 130,
        "miraflores-caspe-reus:duesaigues-l-argentera:riudecanyes-botarell": 130,
        "miraflores-caspe-reus:riudecanyes-botarell:les-borges-del-camp": 130,
        "miraflores-caspe-reus:les-borges-del-camp:reus": 130,
        "sant-vicenc-vilafranca:sant-vicenc-de-calders:vilafranca-del-penedes-convencional": 140,
        "sant-vicenc-vilafranca:vilafranca-del-penedes-convencional:martorell-central": 140,
        "sant-vicenc-vilafranca:martorell-central:castellbisbal": 140,
        "sant-vicenc-vilafranca:castellbisbal:castellbisbal-agujas-rubi": 140,
        "sant-vicenc-vilafranca:castellbisbal-agujas-rubi:castellbisbal-agujas-molins": 140,
        "sant-vicenc-vilafranca:castellbisbal-agujas-molins:l-hospitalet-de-llobregat": 140,
        "tortosa-l-aldea:tortosa:campredo": 155,
        "tortosa-l-aldea:campredo:l-aldea-amposta-tortosa": 155,
        "salou-tarragona:salou-port-aventura:tarragona": 140,
        "portbou-iberico:portbou:frontera-portbou-iberico": 40,
        "portbou-estandar:portbou:frontera-portbou-estandar": 40,
        "badajoz-elvas:badajoz:frontera-badajoz-elvas": 120,
        "enlace-blancales-yeles:bif-blancales:bif-yeles": 160,
        "enlace-perales-del-rio:bif-vallecas-av:bif-los-gavilanes": 160,
        "enlace-grisen:grisen:cabanas-de-ebro": 160,
        "enlace-jesus-joaquin-sorolla:bif-jesus:cambio-tension-jesus": 60,
        "enlace-jesus-joaquin-sorolla:cambio-tension-jesus:bif-joaquin-sorolla-uic": 60,
        # Límites de la E1. Sin velocidad comprobada en Zarautz y Kontxa-Zentroa.
        "bilbao-pasaia:bilbao-matiko:uribarri-bilbao": 55,
        "bilbao-pasaia:uribarri-bilbao:bilbao-zazpikaleak": 90,
        "bilbao-pasaia:bilbao-zazpikaleak:zurbaranbarri-bilbao": 85,
        "bilbao-pasaia:zurbaranbarri-bilbao:txurdinaga-bilbao": 85,
        "bilbao-pasaia:txurdinaga-bilbao:otxarkoaga-bilbao": 75,
        "bilbao-pasaia:otxarkoaga-bilbao:kukullaga-etxebarri": 75,
        "bilbao-pasaia:kukullaga-etxebarri:etxebarri": 65,
        "bilbao-pasaia:etxebarri:ariz-basauri": 65,
        "bilbao-pasaia:ariz-basauri:zuhatzu-galdakao": 80,
        "bilbao-pasaia:zuhatzu-galdakao:usansolo": 80,
        "bilbao-pasaia:usansolo:bedia": 80,
        "bilbao-pasaia:bedia:lemoa": 80,
        "bilbao-pasaia:lemoa:amorebieta-geltokia": 80,
        "bilbao-pasaia:amorebieta-geltokia:euba-amorebieta": 85,
        "bilbao-pasaia:euba-amorebieta:durango": 85,
        "bilbao-pasaia:durango:trana-abadino": 85,
        "bilbao-pasaia:trana-abadino:cambio-lebario": 85,
        "bilbao-pasaia:cambio-lebario:berriz": 80,
        "bilbao-pasaia:berriz:zaldibar": 80,
        "bilbao-pasaia:zaldibar:cambio-ermua-oeste": 80,
        "bilbao-pasaia:cambio-ermua-oeste:ermua": 65,
        "bilbao-pasaia:ermua:cambio-ermua-este": 40,
        "bilbao-pasaia:cambio-ermua-este:errotabarri-ermua": 80,
        "bilbao-pasaia:errotabarri-ermua:san-lorentzo-ermua": 65,
        "bilbao-pasaia:san-lorentzo-ermua:cambio-unibertsitatea-oeste": 40,
        "bilbao-pasaia:cambio-unibertsitatea-oeste:unibertsitatea-eibar": 40,
        "bilbao-pasaia:unibertsitatea-eibar:cambio-unibertsitatea-este": 40,
        "bilbao-pasaia:cambio-unibertsitatea-este:cambio-amana-oeste": 65,
        "bilbao-pasaia:cambio-amana-oeste:amana-eibar": 40,
        "bilbao-pasaia:amana-eibar:ardantza-eibar": 40,
        "bilbao-pasaia:ardantza-eibar:cambio-ardantza-este": 35,
        "bilbao-pasaia:cambio-ardantza-este:cambio-eibar-oeste": 80,
        "bilbao-pasaia:cambio-eibar-oeste:eibar": 30,
        "bilbao-pasaia:eibar:azitain-eibar": 80,
        "bilbao-pasaia:azitain-eibar:cambio-azitain-este": 40,
        "bilbao-pasaia:cambio-azitain-este:elgoibar": 80,
        "bilbao-pasaia:elgoibar:toletxegain-elgoibar": 50,
        "bilbao-pasaia:toletxegain-elgoibar:altzola-elgoibar": 80,
        "bilbao-pasaia:altzola-elgoibar:mendaro": 80,
        "bilbao-pasaia:mendaro:deba": 80,
        "bilbao-pasaia:deba:arroa-zestoa": 80,
        "bilbao-pasaia:arroa-zestoa:zumaia": 80,
        "bilbao-pasaia:zumaia:cambio-zarautz-oeste": 80,
        "bilbao-pasaia:cambio-zarautz-este:san-pelaio-zarautz": 80,
        "bilbao-pasaia:san-pelaio-zarautz:cambio-aia-orio-oeste": 80,
        "bilbao-pasaia:cambio-aia-orio-oeste:aia-orio": 80,
        "bilbao-pasaia:aia-orio:cambio-aia-orio-este": 80,
        "bilbao-pasaia:cambio-aia-orio-este:usurbil": 80,
        "bilbao-pasaia:usurbil:cambio-lasarte": 80,
        "bilbao-pasaia:cambio-lasarte:errekalde-donostia": 80,
        "bilbao-pasaia:errekalde-donostia:anorga-donostia": 90,
        "bilbao-pasaia:anorga-donostia:lugaritz-donostia": 90,
        "bilbao-pasaia:lugaritz-donostia:bentaberri-donostia": 60,
        "bilbao-pasaia:amara-donostia:anoeta-donostia": 80,
        "bilbao-pasaia:anoeta-donostia:loiola-donostia": 90,
        "bilbao-pasaia:loiola-donostia:intxaurrondo-donostia": 90,
        "bilbao-pasaia:intxaurrondo-donostia:herrera-donostia": 90,
        "bilbao-pasaia:herrera-donostia:altza-donostia": 65,
        "bilbao-pasaia:altza-donostia:pasaia-euskotren": 65,
        "pasaia-frontera-bidasoa:pasaia-euskotren:galtzaraborda": 90,
        "pasaia-frontera-bidasoa:galtzaraborda:cambio-galtzaraborda": 90,
        "pasaia-frontera-bidasoa:cambio-galtzaraborda:errenteria-euskotren": 90,
        "pasaia-frontera-bidasoa:errenteria-euskotren:cambio-fanderia": 65,
        "pasaia-frontera-bidasoa:cambio-fanderia:fanderia": 90,
        "pasaia-frontera-bidasoa:fanderia:oiartzun-euskotren": 90,
        "pasaia-frontera-bidasoa:oiartzun-euskotren:cambio-oiartzun": 90,
        "pasaia-frontera-bidasoa:cambio-oiartzun:gaintxurizketa-euskotren": 90,
        "pasaia-frontera-bidasoa:gaintxurizketa-euskotren:cambio-araso": 90,
        "pasaia-frontera-bidasoa:cambio-araso:bentak-irun": 90,
        "pasaia-frontera-bidasoa:bentak-irun:cambio-bentak": 30,
        "pasaia-frontera-bidasoa:cambio-bentak:belaskoenea-irun": 90,
        "pasaia-frontera-bidasoa:belaskoenea-irun:irun-colon": 90,
        "pasaia-frontera-bidasoa:irun-colon:irun-ficoba": 90,
        "pasaia-frontera-bidasoa:irun-ficoba:frontera-bidasoa-ets": 90,
        # El cuadro de FGC acaba en Santa Linya. Se conservan sin dato los siete tramos al norte.
        "lleida-la-pobla:lleida-pirineus:limite-adif-fgc": 60,
        "lleida-la-pobla:limite-adif-fgc:poligon-industrial-del-segre": 60,
        "lleida-la-pobla:poligon-industrial-del-segre:alcoletge": 100,
        "lleida-la-pobla:alcoletge:vilanova-de-la-barca": 70,
        "lleida-la-pobla:vilanova-de-la-barca:termens": 85,
        "lleida-la-pobla:termens:vallfogona-de-balaguer": 110,
        "lleida-la-pobla:vallfogona-de-balaguer:balaguer": 110,
        "lleida-la-pobla:balaguer:gerb": 70,
        "lleida-la-pobla:gerb:sant-llorenc-de-montgai": 100,
        "lleida-la-pobla:sant-llorenc-de-montgai:vilanova-de-la-sal": 60,
        "lleida-la-pobla:vilanova-de-la-sal:santa-linya": 60,
        "llers-frontera-pertus:limite-seccion-internacional:boca-sur-pertus": 300,
        "llers-frontera-pertus:boca-sur-pertus:frontera-pertus": 300,
        "logrono-miranda:logrono:haro": 110,
        "logrono-miranda:haro:aguja-haro-miranda": 110,
        f"{BCN}:guadalajara-yebes:las-inviernas": 300,
        "burgos-miranda-vitoria:burgos-rosa-manzano:aguja-cambiador-burgos": 160,
        "burgos-miranda-vitoria:aguja-cambiador-burgos:briviesca": 160,
        "enlace-cambiador-burgos:burgos-rosa-manzano:salida-estandar-burgos": 50,
        "enlace-cambiador-burgos:cambiador-burgos:salida-iberica-burgos": 15,
        f"{BCN}:bif-huesca:bif-canal-imperial": 220,
        f"{BCN}:bif-les-torres-de-sanui:lleida-pirineus": 140,
        f"{BCN}:lleida-pirineus:bif-artesa-de-lleida": 220,
        f"{MADRID_PLASENCIA}:oropesa-de-toledo:navalmoral-de-la-mata": 155,
        # de León a la bifurcación Pajares: el desvío de la variante trae 250 km/h
        f"{LEON_GIJON}:leon:bif-pajares": 160,
        # Las velocidades observadas en la relación de OSM se declaran sobre la geometría de Adif.
        f"{LEON_GIJON}:bif-pajares:la-robla-av": 160,
        f"{LEON_GIJON}:la-robla-av:campomanes-av": 200,
        f"{LEON_GIJON}:campomanes-av:pola-de-lena": 160,
        f"{LEON_GIJON}:padrun-sur:padrun-norte": 130,
        "variante-olloniego:padrun-sur:padrun-norte": 130,
        f"{LEON_GIJON}:desvio-villallana:ujo-sur": 130,
        "villallana-ujo:desvio-villallana:ujo-sur": 130,
        # de Sevilla a Utrera, del mapa 3 de la Declaración sobre la Red: OSM no trae velocidad
        # en el túnel de San Bernardo a Virgen del Rocío, y da 160 de la bifurcación a Utrera
        **{
            f"{SEVILLA_CADIZ}:{a}:{b}": 160
            for a, b in [
                ("sevilla-santa-justa", "san-bernardo"),
                ("san-bernardo", "virgen-del-rocio"),
                ("virgen-del-rocio", "bellavista"),
                ("bellavista", "dos-hermanas"),
                ("dos-hermanas", "bif-utrera"),
            ]
        },
        f"{SEVILLA_CADIZ}:bif-utrera:utrera": 140,
        "miraflores-tardienta-lleida:zaragoza-miraflores:aguja-miraflores": 160,
        "miraflores-tardienta-lleida:aguja-miraflores:cogullada": 160,
        "miraflores-tardienta-lleida:cogullada:zaragoza-corbera-alta": 160,
        "miraflores-tardienta-lleida:zaragoza-corbera-alta:san-juan-de-mozarrifar": 160,
        "miraflores-tardienta-lleida:san-juan-de-mozarrifar:villanueva-de-gallego": 160,
        "miraflores-tardienta-lleida:villanueva-de-gallego:zuera": 160,
        "miraflores-tardienta-lleida:zuera:almudevar": 160,
        "miraflores-tardienta-lleida:almudevar:tardienta": 160,
        "miraflores-tardienta-lleida:tardienta:granen": 160,
        "miraflores-tardienta-lleida:granen:sarinena": 160,
        "miraflores-tardienta-lleida:sarinena:selgua": 160,
        "miraflores-tardienta-lleida:selgua:monzon-rio-cinca": 160,
        "miraflores-tardienta-lleida:monzon-rio-cinca:binefar": 160,
        "miraflores-tardienta-lleida:binefar:almacelles": 160,
        "miraflores-tardienta-lleida:almacelles:lleida-pirineus": 160,
        # La 204 cambia de velocidad en Ayerbe. Tras la aguja A7400 se toma la 212.
        **{
            f"canfranc-huesca:{a}:{b}": 105
            for a, b in [
                ("canfranc", "villanua"),
                ("villanua", "castiello"),
                ("castiello", "castiello-pueblo"),
                ("castiello-pueblo", "jaca"),
                ("jaca", "sabinanigo"),
                ("sabinanigo", "orna-de-gallego"),
                ("orna-de-gallego", "caldearenas-aquilue"),
                ("caldearenas-aquilue", "anzanigo"),
                ("anzanigo", "santa-maria-y-la-pena"),
                ("santa-maria-y-la-pena", "riglos"),
                ("riglos", "riglos-concilio"),
                ("riglos-concilio", "ayerbe"),
            ]
        },
        "canfranc-huesca:ayerbe:plasencia-del-monte": 155,
        "canfranc-huesca:plasencia-del-monte:hoya-de-huesca": 155,
        "canfranc-huesca:hoya-de-huesca:aguja-hoya-de-huesca": 155,
        "canfranc-huesca:aguja-hoya-de-huesca:bif-hoya-de-huesca": 100,
        # Los tres tramos de la 070 se verifican en el mapa 3.
        "lav-zaragoza-huesca:bif-huesca:tardienta": 200,
        "lav-zaragoza-huesca:tardienta:bif-hoya-de-huesca": 160,
        "lav-zaragoza-huesca:bif-hoya-de-huesca:huesca": 160,
        # la de Sevilla a Huelva entera, del mapa 3: OSM da 160 en la línea 400 y de Benacazón a
        # Huelva-Mercancías, y 120 antes
        "sevilla-huelva:sevilla-santa-justa:bif-los-naranjos": 155,
        **{
            f"sevilla-huelva:{a}:{b}": 140
            for a, b in [
                ("bif-los-naranjos", "bif-san-jeronimo"),
                ("bif-san-jeronimo", "bif-cartuja"),
                ("bif-cartuja", "benacazon"),
                ("benacazon", "carrion-de-los-cespedes"),
                ("carrion-de-los-cespedes", "escacena"),
                ("escacena", "la-palma-del-condado"),
                ("la-palma-del-condado", "villarrasa"),
                ("villarrasa", "niebla-puerta-del-buey"),
                ("niebla-puerta-del-buey", "san-juan-del-puerto"),
                ("san-juan-del-puerto", "huelva-mercancias"),
            ]
        },
        "sevilla-huelva:huelva-mercancias:aguja-huelva": 90,
        "sevilla-huelva:aguja-huelva:huelva": 90,
        # El mapa 3 distingue Fregenal y Calañas como límites de velocidad.
        "zafra-huelva:bif-zafra:fregenal-de-la-sierra": 120,
        **{
            k: 155
            if k.split(":")[1]
            in {
                "lora-del-rio",
                "rosales-400",
                "aguja-los-rosales",
                "majarabique-estacion",
                "aguja-los-naranjos",
            }
            else 160
            for k in palma
        },
        **{
            k: 140
            if k.split(":")[1] in calatrava
            else 135
            if k.split(":")[1] in refineria | {"fin-catenaria-puertollano"}
            else 125
            if k.split(":")[1] in alcudia
            else 160
            for k in buey
        },
        **{
            k: 120
            if k.split(":")[1] in interior_osuna
            else 155
            if k.split(":")[1] == "fuente-de-piedra"
            else 160
            for k in osuna
            if k.split(":")[1] not in via_antequera | sur_antequera
        },
        **{
            k: 120 if k.split(":")[1] == "bif-las-maravillas" else 155
            for k in maravillas
            if k.split(":")[1] != "bif-la-veronica"
        },
        **{
            k: 140
            if k.split(":")[1] in {"bif-granada", "benalua-de-guadix", "guadix"}
            else 160
            if k.split(":")[1] in {"hueneja-dolar", "finana"}
            else 100
            for k in guadix
            if k.split(":")[1] != "moreda"
        },
        **dict.fromkeys(enlace_moreda, 90),
        **{k: 150 if k.split(":")[1] == "aguja-cartagena" else 160 for k in cartagena},
        **{
            k: {"elx-parc": 80, "el-regueron": 120}.get(k.split(":")[1], 160)
            for k in elx_desde_bifurcacion
        },
        **{k: 155 if k.split(":")[1] == "murcia-mercancias" else 160 for k in cieza},
        **{k: 160 if k.split(":")[1] == "bif-pajares" else 105 for k in rampa},
        **{
            k: 50 if k.split(":")[1] == "enlace-los-prados" else 160
            for k in chorro
            if k != cabecera_malaga
        },
        **{
            k: 60 if k.split(":")[1] in costa_60 else 70 if k.split(":")[1] in costa_70 else 80
            for k in cantabrico
        },
        **{
            k: 80
            if k.split(":")[1] == "ribadeo"
            else 60
            if k.split(":")[1] in costa_astur_60
            else 70
            for k in occidente
        },
        **dict.fromkeys(nalon, 70),
        **{k: velocidad_780.get(k.split(":")[1], 80) for k in bilbao},
        **{k: velocidad_790[k.split(":")[1]] for k in robla if k.split(":")[1] in velocidad_790},
        **{
            k: 100
            if k.split(":")[1] in cien
            else 60
            if k.split(":")[1] in sesenta
            else 70
            if k.split(":")[1] in setenta
            else 80
            for k in oriente
        },
        **{
            k: 70 if k.split(":")[1] in {"soto-udrion", "aguja-trubia"} else 80
            for k in capital_astur
            if not k.startswith("oviedo-trubia:oviedo:")
        },
        **{
            k: 100
            for k in jabugo
            if k.split(":")[1]
            in {
                "fregenal-de-la-sierra",
                "cumbres-mayores",
                "jabugo-galaroza",
                "almonaster-cortegana",
                "valdelamusa",
                "el-tamujoso",
            }
        },
        **{
            k: 115
            for k in jabugo
            if k.split(":")[1] in {"calanas", "los-milanos", "el-cobujon", "belmonte", "gibraleon"}
        },
        # los dos enlaces que acaban con unos metros de vía de la línea vecina, más rápida
        "enlace-soto-de-cerrato:bif-soto-de-cerrato:aguja-soto-cerrato": 160,
        "enlace-cambiador-villamuriel:bif-cambiador-villamuriel:curva-villamuriel": 150,
        "enlace-cambiador-villamuriel:curva-villamuriel:entrada-cambiador-villamuriel": 110,
        "enlace-cambiador-villamuriel:entrada-cambiador-villamuriel:cambiador-villamuriel": 10,
        "enlace-aljucen-la-garrovilla:aljucen:bif-la-isla": 120,
        "enlace-bif-la-isla:bif-la-isla:bif-la-isla-026": 200,
        "alcazar-albacete:almansa:la-encina": 140,
        "enlace-la-encina-caudete:la-encina:caudete": 130,
        f"{LAV_MURCIA}:orihuela-miguel-hernandez:beniel": 200,
    }
    # la electrificación, solo donde no es la de su línea: el último tramo de la línea de
    # Valencia a Camp de Tarragona, que va a 25 kV en una línea de 3 kV, y la salida de Madrid de
    # la convencional de Extremadura, con catenaria a 3 kV hasta Humanes
    # Vitoria–Irún documenta también la tensión común a sus veinte tramos.
    own_wire = {
        k: v
        for k, v in wire.items()
        if k.startswith(("vitoria-irun:", "enlace-principe-pio-pinar:"))
    }
    assert len(own_wire) == 20 + 8 and set(own_wire.values()) == {"3 kV CC"}
    tronco = {k: v for k, v in wire.items() if k.startswith("avila-salamanca:")}
    assert len(tronco) == 10 and set(tronco.values()) == {"Sin electrificar"}
    medina = {
        k: v
        for k, v in wire.items()
        if k.startswith(("medina-del-campo-salamanca:", "enlace-medina-av-salamanca:"))
    }
    assert Counter(medina.values()) == {"3 kV CC": 1, "25 kV 50 Hz": 12}
    teruel_wire = {k: v for k, v in wire.items() if k.startswith("zaragoza-teruel-sagunt:")}
    assert Counter(teruel_wire.values()) == {"3 kV CC": 4, "Sin electrificar": 35}
    assert teruel_wire["zaragoza-teruel-sagunt:bif-teruel:cuarte-de-huerva"] == "Sin electrificar"
    e1 = {k for k in wire if k.startswith("bilbao-pasaia:")}
    assert len(e1) == 63
    bidasoa = {k for k in wire if k.startswith("pasaia-frontera-bidasoa:")}
    assert len(bidasoa) == 15
    e1 |= bidasoa
    assert {wire[k] for k in e1} == {"1,5 kV CC"}
    assert {
        k: v
        for k, v in wire.items()
        if k not in e1
        if k not in own_wire and k not in tronco and k not in medina and k not in teruel_wire
    } == {
        **{
            k: "25 kV 50 Hz"
            if k.split(":")[1] in {"bif-montijo-este", "montijo", "montijo-el-molino"}
            else "Sin electrificar"
            for k in vegas
        },
        **dict.fromkeys(pasillo_speed, "3 kV CC"),
        **dict.fromkeys(sol_speed, "3 kV CC"),
        **dict.fromkeys(segovia_speed, "3 kV CC"),
        **dict.fromkeys(soria_speed, "Sin electrificar"),
        **dict.fromkeys(norte_speed, "3 kV CC"),
        **dict.fromkeys([*sahagun_speed, anden], "3 kV CC"),
        **dict.fromkeys(aguja_av, "25 kV 50 Hz"),
        salida_villamuriel: "3 kV CC",
        **dict.fromkeys(burgos_av, "25 kV 50 Hz"),
        **dict.fromkeys(burgos_ib, "3 kV CC"),
        **dict.fromkeys(leon_av, "25 kV 50 Hz"),
        **dict.fromkeys([*leon_ib, *quintana], "3 kV CC"),
        **dict.fromkeys(aviles, "3 kV CC"),
        **dict.fromkeys(bierzo, "3 kV CC"),
        **dict.fromkeys(sil, "3 kV CC"),
        **dict.fromkeys(lugo, "Sin electrificar"),
        **dict.fromkeys(ferrol, "Sin electrificar"),
        **dict.fromkeys(mino, "3 kV CC"),
        **dict.fromkeys(variantes, "Sin electrificar"),
        **dict.fromkeys(carballino, "Sin electrificar"),
        **dict.fromkeys(sanabria - {salida_medina}, "Sin electrificar"),
        salida_medina: "3 kV CC",
        valorio: "25 kV 50 Hz",
        salida_caceres: "25 kV 50 Hz",
        **dict.fromkeys(alcantara - {salida_caceres}, "Sin electrificar"),
        salida_merida: "25 kV 50 Hz",
        **dict.fromkeys(zafra - {salida_merida}, "Sin electrificar"),
        **dict.fromkeys(jabugo, "Sin electrificar"),
        **dict.fromkeys(palma, "3 kV CC"),
        **dict.fromkeys(chorro, "3 kV CC"),
        **dict.fromkeys(cantabrico, "Sin electrificar"),
        **{
            k: "1,5 kV CC" if k.split(":")[1] in con_catenaria else "Sin electrificar"
            for k in occidente
        },
        **dict.fromkeys(nalon | capital_astur, "1,5 kV CC"),
        **{k: "1,5 kV CC" if k.split(":")[1] in hilo_790 else "Sin electrificar" for k in robla},
        **dict.fromkeys(alcoi, "Sin electrificar"),
        **dict.fromkeys(ronda, "Sin electrificar"),
        **{
            k: "Sin electrificar"
            if k.split(":")[1] in {"moreda", "bif-granada", "benalua-de-guadix", "guadix"}
            else "3 kV CC"
            for k in guadix
        },
        **dict.fromkeys(enlace_moreda, "Sin electrificar"),
        **dict.fromkeys(cartagena, "Sin electrificar"),
        **dict.fromkeys(elx_desde_bifurcacion, "Sin electrificar"),
        **dict.fromkeys(rampa, "3 kV CC"),
        **{
            k: "3 kV CC" if k.split(":")[1] == "bif-chinchilla" else "Sin electrificar"
            for k in cieza
        },
        **{
            k: "3 kV CC" if k.split(":")[1] == "aguja-las-maravillas" else "Sin electrificar"
            for k in maravillas
        },
        **{
            k: "25 kV 50 Hz" if k.split(":")[1] == "antequera-santa-ana" else "3 kV CC"
            for k in cambiador_antequera
        },
        **{
            k: "25 kV 50 Hz" if k.split(":")[1] == "majarabique" else "3 kV CC" for k in majarabique
        },
        **{
            k: "Sin electrificar" if k.split(":")[1] in sin_hilo_780 else "1,5 kV CC"
            for k in bilbao
        },
        **{k: "Sin electrificar" if k.split(":")[1] in sin_hilo else "1,5 kV CC" for k in oriente},
        **{
            k: "3 kV CC"
            if k.split(":")[1]
            in via_antequera
            | {"inicio-catenaria-fuente-de-piedra", "aguja-antequera-sur", "aguja-las-maravillas"}
            else "Sin electrificar"
            for k in osuna
        },
        **{
            k: "3 kV CC"
            if k.split(":")[1] in calatrava | refineria
            else "25 kV 50 Hz"
            if k.split(":")[1] == "inicio-catenaria-merida"
            else "Sin electrificar"
            for k in buey
        },
        "angueira-vilagarcia:catenaria-vilagarcia:vilagarcia-de-arousa": "25 kV 50 Hz",
        "arcade-redondela:catenaria-cesantes:bif-redondela": "25 kV 50 Hz",
        "arcade-redondela:bif-redondela:seccion-neutra-redondela": "25 kV 50 Hz",
        "arcade-redondela:seccion-neutra-redondela:redondela-picota": "3 kV CC",
        "arcade-redondela:redondela-picota:aguja-redondela": "3 kV CC",
        "monforte-lugo-coruna:monforte-de-lemos:salida-monforte-lugo": "3 kV CC",
        "monforte-lugo-coruna:entrada-coruna-betanzos:a-coruna": "25 kV 50 Hz",
        **dict.fromkeys(jalon_speed, "3 kV CC"),
        **dict.fromkeys(henares_speed, "3 kV CC"),
        f"{MEDITERRANEO}:cambiador-la-boella:camp-de-tarragona": "25 kV 50 Hz",
        "enlace-jesus-joaquin-sorolla:cambio-tension-jesus:bif-joaquin-sorolla-uic": "3 kV CC",
        f"{MADRID_PLASENCIA}:bif-planetario:leganes": "3 kV CC",
        f"{MADRID_PLASENCIA}:leganes:fuenlabrada": "3 kV CC",
        f"{MADRID_PLASENCIA}:fuenlabrada:humanes": "3 kV CC",
        # la variante de Pajares, a 25 kV en una línea a 3 kV
        f"{LEON_GIJON}:bif-pajares:la-robla-av": "25 kV 50 Hz",
        f"{LEON_GIJON}:la-robla-av:campomanes-av": "25 kV 50 Hz",
        f"{LEON_GIJON}:campomanes-av:pola-de-lena": "25 kV 50 Hz",
        "enlace-cambiador-zaragoza:bif-cambiador-zaragoza:cambiador-zaragoza-delicias": "25 kV 50 Hz",
        "enlace-cambiador-zaragoza:cambiador-zaragoza-delicias:aguja-cim-zaragoza": "3 kV CC",
        "enlace-cambiador-plasencia-de-jalon:bif-plasencia-de-jalon:union-plasencia-de-jalon": "25 kV 50 Hz",
        "enlace-cambiador-plasencia-de-jalon:union-plasencia-de-jalon:cambiador-plasencia-de-jalon": "25 kV 50 Hz",
        "enlace-cambiador-plasencia-de-jalon:cambiador-plasencia-de-jalon:aguja-plasencia-de-jalon": "3 kV CC",
        "enlace-espeluy:bif-espeluy-linares:bif-espeluy-jaen": "3 kV CC",
        # la salida de Ourense, a 3 kV en una línea a 25 kV
        f"{LAV_SANTIAGO}:ourense:bif-coto-da-torre": "3 kV CC",
    }
    # el ancho, solo donde no es el de su línea: el mixto del paso por Loja, de la entrada a
    # Granada, de la de Murcia, de la llegada a Ourense y de la variante de Pajares, y en la línea de Valencia a Camp de Tarragona, el mixto de
    # València-Joaquín Sorolla a Castelló (18 tramos) y el estándar del cambiador de La Boella a
    # Camp de Tarragona
    values = {r["segment_id"]: r["value"] for r in rows if r["attribute"] == "gauge"}
    access = {k: v for k, v in values.items() if k.startswith("enlace-principe-pio-pinar:")}
    assert (
        values["enlace-cambiador-zaragoza:bif-cambiador-zaragoza:cambiador-zaragoza-delicias"]
        == "estandar"
    )
    assert (
        values["enlace-cambiador-zaragoza:cambiador-zaragoza-delicias:aguja-cim-zaragoza"]
        == "iberico"
    )
    assert len(access) == 8 and set(access.values()) == {"iberico"}
    assert {values[s] for s in aguja_av} == {"estandar"}
    assert values[salida_villamuriel] == "iberico"
    assert {values[s] for s in burgos_av} == {"estandar"}
    assert {values[s] for s in burgos_ib} == {"iberico"}
    assert {values[s] for s in leon_av} == {"estandar"}
    assert {values[s] for s in leon_ib | set(quintana)} == {"iberico"}
    assert {values[s] for s in aviles} == {"iberico"}
    assert {values[s] for s in bierzo} == {"iberico"}
    assert {values[s] for s in sil} == {"iberico"}
    assert {values[s] for s in lugo} == {"iberico"}
    assert {values[s] for s in ferrol} == {"iberico"}
    assert {values[s] for s in mino} == {"iberico"}
    assert {values[s] for s in variantes} == {"iberico"}
    assert {values[s] for s in carballino} == {"iberico"}
    assert ancho_sanabria == 1668 and sanabria.isdisjoint(values)
    assert values[valorio] == "mixto"
    assert {values[s] for s in alcantara} == {"iberico"}
    assert {values[s] for s in zafra} == {"iberico"}
    assert {values[s] for s in jabugo} == {"iberico"}
    assert {values[s] for s in palma} == {"iberico"}
    assert {values[s] for s in buey} == {"iberico"}
    assert {values[s] for s in osuna} == {"iberico"}
    assert {values[s] for s in chorro} == {"iberico"}
    assert {values[s] for s in cantabrico} == {"metrico"}
    assert {values[s] for s in occidente | nalon | capital_astur} == {"metrico"}
    assert {values[s] for s in oriente} == {"metrico"}
    assert {values[s] for s in bilbao} == {"metrico"}
    assert {values[s] for s in robla} == {"metrico"}
    assert {values[s] for s in alcoi} == {"iberico"}
    assert {values[s] for s in ronda} == {"iberico"}
    assert {values[s] for s in guadix | enlace_moreda} == {"iberico"}
    assert {values[s] for s in cartagena} == {"iberico"}
    assert {values[s] for s in elx} == {"iberico"}
    assert {values[s] for s in cieza} == {"iberico"}
    assert {values[s] for s in rampa} == {"iberico"}
    assert {values[s] for s in maravillas} == {"iberico"}
    assert {s.split(":")[1]: values[s] for s in majarabique} == {
        "majarabique": "estandar",
        "cambiador-majarabique": "iberico",
        "bif-san-jeronimo-cambiador": "iberico",
    }
    assert {s.split(":")[1]: values[s] for s in cambiador_antequera} == {
        "antequera-santa-ana": "estandar",
        "cambiador-antequera": "iberico",
    }
    for segment_id in (
        *pasillo_speed,
        *sol_speed,
        *segovia_speed,
        *jalon_speed,
        *henares_speed,
        *soria_speed,
        *norte_speed,
        *sahagun_speed,
        anden,
    ):
        assert values[segment_id] == "iberico"
    salamanca = {k: v for k, v in values.items() if k.startswith("avila-salamanca:")}
    assert len(salamanca) == 15 and set(salamanca.values()) == {"iberico"}
    medina_gauge = {
        k: v
        for k, v in values.items()
        if k.startswith(("medina-del-campo-salamanca:", "enlace-medina-av-salamanca:"))
    }
    assert Counter(medina_gauge.values()) == {"iberico": 12, "estandar": 1}
    assert {k for k in values if k.startswith(("bilbao-pasaia:", "pasaia-frontera-bidasoa:"))} == e1
    assert {values[s] for s in e1} == {"metrico"}
    assert {
        s
        for s in gauge
        if s not in e1
        if not s.startswith(MEDITERRANEO)
        and s not in access
        and s not in salamanca
        and s not in medina_gauge
        and s not in pasillo_speed
        and s not in sol_speed
        and s not in segovia_speed
        and s not in soria_speed
        and s not in norte_speed
        and s not in sahagun_speed
        and s != anden
        and s not in jalon_speed
        and s not in henares_speed
    } == {
        *aguja_av,
        salida_villamuriel,
        *burgos_av,
        *burgos_ib,
        *leon_av,
        *leon_ib,
        *quintana,
        *aviles,
        *bierzo,
        *sil,
        *lugo,
        *ferrol,
        *mino,
        *variantes,
        *carballino,
        *alcantara,
        *zafra,
        *jabugo,
        *palma,
        *buey,
        *osuna,
        *chorro,
        *cantabrico,
        *occidente,
        *nalon,
        *capital_astur,
        *oriente,
        *bilbao,
        *robla,
        *alcoi,
        *ronda,
        *guadix,
        *enlace_moreda,
        *cartagena,
        *elx,
        *cieza,
        *rampa,
        *maravillas,
        *cambiador_antequera,
        *majarabique,
        valorio,
        f"{LAV_GRANADA}:bif-riofrio:loja",
        f"{LAV_GRANADA}:loja:bif-tocon",
        f"{LAV_GRANADA}:bif-la-chana:granada",
        f"{LAV_MURCIA}:bif-el-regueron:aguja-el-regueron",
        f"{LAV_MURCIA}:aguja-el-regueron:murcia-del-carmen",
        f"{LAV_OURENSE}:taboadela:ourense",
        f"{LEON_GIJON}:bif-pajares:la-robla-av",
        f"{LEON_GIJON}:la-robla-av:campomanes-av",
        "enlace-cambiador-zaragoza:bif-cambiador-zaragoza:cambiador-zaragoza-delicias",
        "enlace-cambiador-zaragoza:cambiador-zaragoza-delicias:aguja-cim-zaragoza",
        "enlace-cambiador-plasencia-de-jalon:bif-plasencia-de-jalon:union-plasencia-de-jalon",
        "enlace-cambiador-plasencia-de-jalon:union-plasencia-de-jalon:cambiador-plasencia-de-jalon",
        "enlace-cambiador-plasencia-de-jalon:cambiador-plasencia-de-jalon:aguja-plasencia-de-jalon",
        "enlace-espeluy:bif-espeluy-linares:bif-espeluy-jaen",
        # la vía de tres carriles de Tardienta a Huesca
        "lav-zaragoza-huesca:tardienta:bif-hoya-de-huesca",
        "lav-zaragoza-huesca:bif-hoya-de-huesca:huesca",
        # la vía 1 de la línea de Barcelona a Portbou, con tercer carril de Girona a Vilamalla
        *(
            f"barcelona-girona-portbou:{a}:{b}"
            for a, b in [
                ("girona", "celra"),
                ("celra", "bordils-juia"),
                ("bordils-juia", "flaca"),
                ("flaca", "sant-jordi-desvalls"),
                ("sant-jordi-desvalls", "camallera"),
                ("camallera", "sant-miquel-de-fluvia"),
                ("sant-miquel-de-fluvia", "vilamalla"),
            ]
        ),
    }
    coast = {s: v for s, v in values.items() if s.startswith(MEDITERRANEO)}
    assert len(coast) == 19 and sorted(coast.values()) == ["estandar"] + ["mixto"] * 18
    assert coast[f"{MEDITERRANEO}:cambiador-la-boella:camp-de-tarragona"] == "estandar"
    assert f"{MEDITERRANEO}:valencia-estacio-del-nord:bif-joaquin-sorolla-uic" not in coast
    attributes = {
        "tracks",
        "proteccion_tren",
        "bloqueo",
        "mando",
        "gauge",
        "max_speed_kmh",
        "electrification",
    }
    assert {r["attribute"] for r in rows} == attributes
    # `segments.tracks` sigue escrito, con el mismo valor que el atributo
    tracks = {r["segment_id"]: r["value"] for r in rows if r["attribute"] == "tracks"}
    assert tracks == {r["id"]: r["tracks"] for r in columns}

    index = (await client.get("/api/lines")).json()
    by_id = {f["id"]: f["properties"] for f in index["segment_features"]["features"]}
    assert all(p["attributes"]["tracks"]["value"] == p["tracks"] for p in by_id.values())
    # la vía única de Despeñaperros viene de una sección, con su fuente y su fecha
    single = by_id[f"{CONV}:santa-cruz-de-mudela:almuradiel-viso-del-marques"]
    dr = {"source_id": "adif-declaracion-red-2026-mapas", "checked_on": "2026-11-12"}
    assert single["attributes"] == {
        "tracks": {
            "value": 1,
            "source_id": "wikipedia-lineas-300-400",
            "checked_on": "2026-11-08",
        },
        "proteccion_tren": {"value": "asfa", **dr},
        "bloqueo": {"value": "bau", **dr},
        "mando": {"value": "ctc", **dr},
    }
    # la vía doble de la alta velocidad también tiene su procedencia
    double = by_id[f"{LAV}:ciudad-real:puertollano"]
    assert double["attributes"] == {
        "tracks": {
            "value": 2,
            "source_id": "adif-declaracion-red-2026-mapas",
            "checked_on": "2026-11-25",
        },
        "proteccion_tren": {"value": "lzb_asfa", **dr},
        "bloqueo": {"value": "bca", **dr},
        # la fuente no dice el mando de la alta velocidad: el hueco viaja como valor
        "mando": {"value": "sin_dato_publicado", **dr},
    }
    # la catenaria de la salida de Madrid hacia Extremadura viaja como un atributo más, con su
    # fuente; el tramo siguiente no lo lleva y vale la electrificación de la línea
    wired = by_id[f"{MADRID_PLASENCIA}:fuenlabrada:humanes"]["attributes"]
    assert wired["electrification"] == {
        "value": "3 kV CC",
        "source_id": "wikipedia-linea-500",
        "checked_on": "2026-11-13",
    }
    assert wired["tracks"]["value"] == 2
    bare = by_id[f"{MADRID_PLASENCIA}:humanes:illescas"]["attributes"]
    assert "electrification" not in bare and bare["tracks"]["value"] == 1
    # lo mismo en el detalle de la línea y en la ficha del tramo
    detail = (await client.get(f"/api/lines/{MZCR}")).json()
    assert [s["attributes"]["tracks"]["value"] for s in detail["segments"]] == [1, 1, 1]
    assert {s["attributes"]["tracks"]["source_id"] for s in detail["segments"]} == {
        "wikipedia-linea-522"
    }
    services = (await client.get(f"/api/segments/{MZCR}:manzanares:daimiel/services")).json()
    assert services["segment"]["attributes"]["tracks"]["checked_on"] == "2026-11-10"


async def test_interruptions_endpoint(client: httpx.AsyncClient) -> None:
    r = await client.get("/api/interruptions")
    assert r.status_code == 200
    by_id = {i["id"]: i for i in r.json()}
    works = by_id[WORKS_CUT]
    assert works["from_name"] == "Almuradiel-Viso del Marqués"
    assert works["to_name"] == "Alcolea de Córdoba"
    # los tramos afectados salen del orden de los dos nodos en la línea
    prefix = "convencional-madrid-alcazar-cordoba:"
    assert works["segment_ids"] == [
        prefix + "almuradiel-viso-del-marques:venta-de-cardenas",
        prefix + "venta-de-cardenas:vilches",
        prefix + "vilches:vadollano",
        prefix + "vadollano:linares-baeza",
        prefix + "linares-baeza:bif-espeluy-linares",
        prefix + "bif-espeluy-linares:bif-espeluy-estacion",
        prefix + "bif-espeluy-estacion:espeluy",
        prefix + "espeluy:andujar",
        prefix + "andujar:villa-del-rio",
        prefix + "villa-del-rio:montoro",
        prefix + "montoro:alcolea-de-cordoba",
    ]
    assert works["start_date"] == "2026-09-06" and works["expected_end_text"] == "otoño de 2027"
    assert works["checked_on"] >= CHECKED
    # la fuente principal va primera, con quién la publica y dónde
    assert works["sources"][0]["publisher"] == "Adif"
    assert works["sources"][0]["url"].startswith("https://www.adif.es/")
    assert len(works["sources"]) >= 2
    assert works["schedule_note"].startswith(
        "Horario publicado; sin circulación real desde el 6 de septiembre de 2026"
    )
    lav = by_id[LAV_CUT]
    assert lav["segment_ids"][0] == "lav-madrid-sevilla:bif-la-sagra:urda"
    assert lav["segment_ids"][-1] == "lav-madrid-sevilla:adamuz:cordoba"
    assert len(lav["segment_ids"]) == 6 and lav["km_from"] < lav["km_to"]


async def test_annotations_endpoint_filters_by_kind_and_day(client: httpx.AsyncClient) -> None:
    r = await client.get("/api/annotations")
    assert r.status_code == 200
    everything = r.json()
    by_id = {a["id"]: a for a in everything}
    works = by_id[WORKS_CUT]
    assert (works["kind"], works["status"]) == ("interrupcion", "vigente")
    # el alcance es de nodo a nodo: ni nodo suelto ni geometría propia
    assert works["line_id"] == CONV and works["node_id"] is None and works["geometry"] is None
    assert len(works["segment_ids"]) == 11
    ramal = by_id["espeluy-jaen-sin-trenes-2026-09-06"]
    directo = by_id["enlace-espeluy-sin-trenes-2026-09-06"]
    assert ramal["segment_ids"] == [
        f"{JAEN}:bif-espeluy-estacion:bif-espeluy-jaen",
        f"{JAEN}:bif-espeluy-jaen:mengibar-artichuela",
        f"{JAEN}:mengibar-artichuela:jaen",
    ]
    assert directo["segment_ids"] == ["enlace-espeluy:bif-espeluy-linares:bif-espeluy-jaen"]
    for incidencia in (works, ramal, directo):
        assert incidencia["start_date"] == "2026-09-06"
        assert incidencia["checked_on"] >= "2026-12-20"
        assert incidencia["status"] == "vigente"
        assert incidencia["expected_end_date"] is None
        assert incidencia["sources"]
    # las interrupciones son el alias filtrado por tipo: las mismas entradas, campo por campo
    cuts = (await client.get("/api/annotations", params={"kind": "interrupcion"})).json()
    assert cuts == (await client.get("/api/interruptions")).json()
    assert cuts == [a for a in everything if a["kind"] == "interrupcion"]
    on = (await client.get("/api/annotations", params={"on": "2026-09-06"})).json()
    assert {a["id"] for a in on} & {LAV_CUT, WORKS_CUT} == {WORKS_CUT}
    assert [a for a in on if a["kind"] == "interrupcion"] == (
        await client.get("/api/interruptions", params={"date": "2026-09-06"})
    ).json()
    unknown = await client.get("/api/annotations", params={"kind": "no-declarado"})
    assert unknown.status_code == 422 and "interrupcion" in unknown.json()["detail"]


async def test_index_and_lines_carry_annotations_with_interruptions_as_an_alias(
    client: httpx.AsyncClient,
) -> None:
    index = (await client.get("/api/lines")).json()
    assert {LAV_CUT, WORKS_CUT} <= {a["id"] for a in index["annotations"]}
    assert index["interruptions"] == [
        a for a in index["annotations"] if a["kind"] == "interrupcion"
    ]
    line = (await client.get(f"/api/lines/{CONV}")).json()
    # la línea lleva sus anotaciones de cualquier tipo; el alias, solo las interrupciones
    assert {a["id"] for a in line["annotations"]} == {WORKS_CUT, TUNNELS_PROJECT}
    assert [a["id"] for a in line["interruptions"]] == [WORKS_CUT]
    assert (await client.get(f"/api/lines/{MZCR}")).json()["annotations"] == []


async def test_projects_are_served_with_their_status_milestones_and_sketch(
    client: httpx.AsyncClient,
) -> None:
    projects = (await client.get("/api/annotations", params={"kind": "proyecto"})).json()
    by_id = {p["id"]: p for p in projects}
    # cinco, los dos de la línea de Valencia a Camp de Tarragona y los dos de la alta velocidad
    # de Madrid a Extremadura: de Madrid a Oropesa, en estudio, y de Talayuela a Plasencia, en
    # obras; la alta velocidad de Burgos a Vitoria, licitada, y la «Y» vasca, en obras
    # y los dos de la línea de València a Alicante por Xàtiva, y la alta velocidad de Palencia a
    # Aguilar de Campoo, en obras
    # La adjudicación de la 036 se representa en sus dos tramos, separados por Loja.
    assert len(by_id) == 5 + 2 + 2 + 1 + 1 + 2 + 1 + 1
    burgos_vitoria = by_id["proyecto-lav-burgos-vitoria"]
    assert burgos_vitoria["status"] == "licitado"
    duplicacion = by_id["proyecto-duplicacion-antequera-granada"]
    assert duplicacion["status"] == "adjudicado"
    assert duplicacion["segment_ids"] == [f"{LAV_GRANADA}:bif-archidona:bif-riofrio"]
    oriental = by_id["proyecto-duplicacion-illora-la-chana"]
    assert oriental["status"] == "adjudicado"
    assert oriental["segment_ids"] == [f"{LAV_GRANADA}:pb-illora:bif-la-chana"]
    assert duplicacion["milestones"][-1]["date"] == "2026-08-05"
    assert duplicacion["milestones"][-1]["source_id"] == "adif-av-duplicacion-antequera-granada"
    assert burgos_vitoria["geometry"]["coordinates"][0] == [-3.6663219, 42.3711651]
    assert len(burgos_vitoria["milestones"]) == 9
    y_vasca = by_id["proyecto-y-vasca"]
    assert y_vasca["status"] == "en_obras" and y_vasca["geometry"]["type"] == "MultiLineString"
    assert y_vasca["segment_ids"] == [] and y_vasca["start_date"] is None
    study, works = by_id["proyecto-lav-madrid-oropesa"], by_id["proyecto-lav-talayuela-plasencia"]
    assert (study["status"], works["status"]) == ("en_estudio", "en_obras")
    for project in (study, works):
        # esbozos propios, sin tramos de la red ni fecha de inicio
        assert project["geometry"]["type"] == "LineString" and project["segment_ids"] == []
        assert project["line_id"] is None and project["start_date"] is None
        assert project["checked_on"] == "2026-11-13"
    # el tramo en obras acaba en la bifurcación San Esteban, donde empieza la línea en servicio
    assert works["geometry"]["coordinates"][-1] == [-6.14904, 39.97464]
    assert len(study["milestones"]) == 8 and len(works["milestones"]) == 10
    mora = by_id["proyecto-lav-mora-alcazar"]
    assert mora["status"] == "sin_ejecutar" and mora["start_date"] is None
    # un esbozo propio, sin tramos de la red, que arranca en la alta velocidad y acaba en Alcázar
    assert mora["geometry"]["type"] == "LineString" and mora["segment_ids"] == []
    assert mora["geometry"]["coordinates"][-1] == [-3.205285, 39.395729]
    assert [m["date"] for m in mora["milestones"]] == sorted(m["date"] for m in mora["milestones"])
    for p in projects:
        assert p["title"] and p["reason"] and p["milestones"], p["id"]
        # cada hito cita una de las fuentes del proyecto, y un proyecto no corta la circulación
        assert {m["source_id"] for m in p["milestones"]} <= {s["id"] for s in p["sources"]}
        assert p["schedule_note"] is None
    tunnels = by_id[TUNNELS_PROJECT]
    assert (tunnels["status"], tunnels["line_id"]) == ("en_obras", CONV)
    assert (tunnels["from_name"], tunnels["to_name"]) == ("Venta de Cárdenas", "Alcolea de Córdoba")
    assert len(tunnels["segment_ids"]) == 10 and tunnels["geometry"] is None
    assert (
        "convencional-madrid-alcazar-cordoba:bif-espeluy-linares:bif-espeluy-estacion"
        in tunnels["segment_ids"]
    )
    assert not any(key.startswith("enlace-espeluy:") for key in tunnels["segment_ids"])
    # los proyectos no son interrupciones: ni en el alias ni en los pasos ni en los recorridos
    cuts = {a["id"] for a in (await client.get("/api/interruptions")).json()}
    assert not cuts & set(by_id)
    segment = tunnels["segment_ids"][0]
    services = (
        await client.get(f"/api/segments/{segment}/services", params={"date": CHECKED})
    ).json()
    assert [i["id"] for i in services["interruptions"]] == [WORKS_CUT]
    # un proyecto sin fecha de inicio consta desde siempre; el de las obras, desde que empezaron
    before = (await client.get("/api/annotations", params={"on": "2026-09-05"})).json()
    assert {a["id"] for a in before} == (set(by_id) - {TUNNELS_PROJECT}) | {
        "guillarei-redondela-2026-04-07",
        "celta-guillarei-2026-04-06",
        "celta-tui-2026-04-06",
        "teruel-obras-2025-02-17",
        "jalon-servicio-2025-04-01",
        "grisen-casetas-servicio-2025-04-01",
        "henares-servicio-2025-04-01",
        "soria-servicio-2025-04-01",
        "les-borges-la-plana-2026-07-28",
        "xativa-alcoi-2025-03-24",
        "bobadilla-algeciras-2026-03-16",
        "antequera-av-maravillas-2026-03-16",
        "cambiador-antequera-2026-04-30",
        "huercal-almeria-2024-03-05",
        "chinchilla-murcia-2022-09-01",
    }


async def test_annotations_of_every_scope_are_stored_and_read_back(
    dsn: str, imported: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Un tipo recién declarado se guarda y se lee por el mismo camino, con sus tres alcances."""
    from oniel.db.pool import connect
    from oniel.domain.annotations import ANNOTATION_KINDS, AnnotationKind
    from oniel.repo.network_repo import fetch_annotations, fetch_interruptions

    monkeypatch.setitem(
        ANNOTATION_KINDS,
        "juguete",
        AnnotationKind(
            id="juguete",
            label="el juguete",
            statuses=("en estudio",),
            ended_statuses=frozenset(),
            scopes=("tramo", "nodo", "geometria"),
        ),
    )
    line = {"type": "LineString", "coordinates": [[-3.7, 40.4], [-4.0, 39.9]]}
    common: dict[str, Any] = {
        "kind": "juguete",
        "status": "en estudio",
        "source_ids": ["adif-estado-de-la-red"],
        "checked_on": "2026-03-10",
    }
    entries: list[dict[str, Any]] = [
        {**common, "id": "j-geometria", "title": "Variante de prueba", "geometry": line},
        {**common, "id": "j-nodo", "title": "Estación de prueba", "node_id": "manzanares"},
        {
            **common,
            "id": "j-tramo",
            "reason": "Tramo de prueba.",
            "line_id": MZCR,
            "from_node": "manzanares",
            "to_node": "daimiel",
            "start_date": "2026-03-01",
        },
    ]
    async with connect(dsn) as conn:
        tr = conn.transaction()
        await tr.start()
        try:
            for e in entries:
                await conn.execute(
                    """
                    INSERT INTO annotations (id, kind, status, line_id, from_node_id, to_node_id,
                        node_id, geometry, start_date, title, reason, source_ids, checked_on)
                    VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11,$12,$13)
                    """,
                    e["id"],
                    e["kind"],
                    e["status"],
                    e.get("line_id"),
                    e.get("from_node"),
                    e.get("to_node"),
                    e.get("node_id"),
                    e.get("geometry"),
                    dt.date.fromisoformat(e["start_date"]) if "start_date" in e else None,
                    e.get("title"),
                    e.get("reason"),
                    e["source_ids"],
                    dt.date.fromisoformat(e["checked_on"]),
                )
            toys = {a.id: a for a in await fetch_annotations(conn, kind="juguete")}
            assert toys["j-geometria"].geometry == line and toys["j-geometria"].segment_ids == []
            assert toys["j-nodo"].node_name == "Manzanares"
            assert toys["j-tramo"].segment_ids and toys["j-tramo"].from_name == "Manzanares"
            # un tipo que no corta la circulación no lleva nota de horario ni cuenta como interrupción
            assert all(a.schedule_note is None for a in toys.values())
            assert not {a.id for a in await fetch_interruptions(conn)} & set(toys)
            # por línea salen las de sus tramos y las de sus nodos; las de geometría propia, no
            in_line = {a.id for a in await fetch_annotations(conn, line_id=MZCR)}
            assert in_line == {"j-nodo", "j-tramo"}
            # el alcance es uno solo: la base rechaza una entrada con dos
            with pytest.raises(asyncpg.CheckViolationError):
                async with conn.transaction():
                    await conn.execute(
                        "UPDATE annotations SET node_id = 'daimiel' WHERE id = 'j-geometria'"
                    )
        finally:
            await tr.rollback()


async def test_interruptions_endpoint_filters_by_date(client: httpx.AsyncClient) -> None:
    async def active(day: str) -> set[str]:
        r = await client.get("/api/interruptions", params={"date": day})
        assert r.status_code == 200
        return {i["id"] for i in r.json()} & {LAV_CUT, WORKS_CUT}

    assert await active("2026-09-05") == set()
    assert await active("2026-09-06") == {WORKS_CUT}
    assert await active("2026-10-27") == {WORKS_CUT}
    assert await active(CHECKED) == {LAV_CUT, WORKS_CUT}
    assert await active("2026-12-16") == {LAV_CUT, WORKS_CUT}
    assert await active("2026-12-17") == {WORKS_CUT}
    assert await active("2027-01-15") == {WORKS_CUT}


async def test_network_carries_the_interruptions(client: httpx.AsyncClient) -> None:
    data = (await client.get("/api/network")).json()
    assert {LAV_CUT, WORKS_CUT} <= {i["id"] for i in data["interruptions"]}
    segment_ids = {s["id"] for s in data["segments"]}
    for i in data["interruptions"]:
        assert i["segment_ids"] and set(i["segment_ids"]) <= segment_ids


async def test_segment_services_carry_a_note_when_the_segment_is_interrupted(
    client: httpx.AsyncClient,
) -> None:
    cut = "convencional-madrid-alcazar-cordoba:venta-de-cardenas:vilches"
    body = (await client.get(f"/api/segments/{cut}/services", params={"date": CHECKED})).json()
    # El aviso sigue vigente y se ha retirado el autobús de la oferta ferroviaria.
    assert body["passes"] == []
    assert [i["id"] for i in body["interruptions"]] == [WORKS_CUT]
    assert body["interruptions"][0]["schedule_note"] == (
        "Horario publicado; sin circulación real desde el 6 de septiembre de 2026 (Adif)."
    )
    # antes de las obras, el mismo tramo no lleva nota
    earlier = await client.get(f"/api/segments/{cut}/services", params={"date": "2026-09-05"})
    assert earlier.json()["interruptions"] == []
    # un tramo de la misma línea fuera del corte tampoco
    open_segment = "convencional-madrid-alcazar-cordoba:valdepenas:santa-cruz-de-mudela"
    r = await client.get(f"/api/segments/{open_segment}/services", params={"date": CHECKED})
    assert r.json()["passes"] and r.json()["interruptions"] == []


async def test_closure_of_an_interrupted_segment_says_so(client: httpx.AsyncClient) -> None:
    """Cerrar Villanueva–Adamuz el día de la comprobación: ya estaba interrumpido, y la alternativa también."""
    r = await client.post(
        "/api/simulations/closure",
        json={
            "segment_id": "lav-madrid-sevilla:villanueva-de-cordoba:adamuz",
            "date": CHECKED,
            "start": "08:00",
            "end": "09:00",
        },
    )
    assert r.status_code == 200
    res = r.json()
    assert [i["id"] for i in res["interruptions"]] == [LAV_CUT]
    assert any("interrupción real" in c for c in res["caveats"])
    # la simulación sigue calculándose sobre el horario publicado
    assert res["items"] and sum(res["counts"].values()) == len(res["items"])
    # la alternativa por Despeñaperros cruza el corte por obras, y el rodeo por Manzanares también
    (
        by_manzanares,
        alt,
        por_520,
        por_520_directa,
        por_520_huelva,
        rosales,
        plasencia,
        montijo,
        sin_sevilla,
        sin_sevilla_monfrague,
        via_huelva,
        via_monfrague,
    ) = res["alternatives"]
    assert [por_520["length_km"], por_520_huelva["length_km"]] == [478.3, 607.0]
    # Al volver de Huelva también se puede seguir hacia Córdoba por San Jerónimo.
    por_san_jeronimo = (por_520_directa, sin_sevilla, sin_sevilla_monfrague)
    assert [a["length_km"] for a in por_san_jeronimo] == [601.6, 761.5, 762.2]
    for a in res["alternatives"]:
        assert (SAN_JERONIMO in a["segment_ids"]) == (a in por_san_jeronimo)
    assert montijo["length_km"] == 688.3
    assert "la-isla-san-nicolas" in montijo["line_ids"]
    assert all("ciudad-real-puertollano-merida" in x["line_ids"] for x in (por_520, por_520_huelva))
    assert [rosales["length_km"], plasencia["length_km"]] == [638.1, 638.8]
    assert all("cordoba-sevilla-convencional" in x["line_ids"] for x in (rosales, plasencia))
    assert [via_huelva["length_km"], via_monfrague["length_km"]] == [766.9, 767.6]
    assert all("zafra-huelva" in x["line_ids"] for x in (via_huelva, via_monfrague))
    # Incluye los rodeos por Barcelona, por Valls y Reus, por Xàtiva o por Perales del Río.
    assert res["omitted_alternatives"] == 189158
    assert alt["line_ids"] == ["convencional-madrid-alcazar-cordoba"]
    assert by_manzanares["line_ids"] == [MZCR, CONV]
    assert [i["id"] for i in by_manzanares["interruptions"]] == [WORKS_CUT]
    assert [i["id"] for i in alt["interruptions"]] == [WORKS_CUT]
    assert (
        "no hay circulación entre Almuradiel-Viso del Marqués y Alcolea de Córdoba desde el"
        " 6 de septiembre de 2026 (Adif)" in alt["note"]
    )


async def test_closure_before_the_interruptions_has_no_notes(client: httpx.AsyncClient) -> None:
    r = await client.post(
        "/api/simulations/closure",
        json={
            "segment_id": "lav-madrid-sevilla:villanueva-de-cordoba:adamuz",
            "date": "2026-09-05",
            "start": "08:00",
            "end": "09:00",
        },
    )
    res = r.json()
    assert res["interruptions"] == []
    assert not any("interrupción real" in c for c in res["caveats"])
    assert (len(res["alternatives"]), res["omitted_alternatives"]) == (12, 189158)
    for alt in res["alternatives"]:
        assert alt["interruptions"] == [] and "no está disponible" not in alt["note"]


async def test_closure_of_an_open_segment_warns_when_the_alternative_is_interrupted(
    client: httpx.AsyncClient,
) -> None:
    r = await client.post(
        "/api/simulations/closure",
        json={
            "segment_id": "convencional-madrid-alcazar-cordoba:aranjuez:castillejo-anover",
            "date": CHECKED,
            "start": "07:00",
            "end": "10:00",
        },
    )
    res = r.json()
    assert res["interruptions"] == []
    # La alternativa compatible llega por la 010 hasta Córdoba. También tiene un corte.
    [alt] = res["alternatives"]
    assert alt["line_ids"] == [LAV]
    assert (alt["from_node_id"], alt["to_node_id"]) == ("madrid-puerta-de-atocha", "cordoba")
    assert [i["id"] for i in alt["interruptions"]] == [LAV_CUT]


async def test_la_cobertura_excluye_estaciones_retiradas_y_cuenta_una_vez_las_compartidas(
    dsn: str,
) -> None:
    from oniel.db.pool import connect
    from oniel.repo import cache, network_repo

    async with connect(dsn) as conn:
        tr = conn.transaction()
        await tr.start()
        try:
            await conn.execute(
                """INSERT INTO nodes (id, name, kind, lon, lat)
                   VALUES ('retirada', 'Estación retirada', 'estacion', -1, 40)"""
            )
            with cache.isolated_reads():
                stations = [
                    n.id for n in await network_repo.fetch_nodes(conn) if n.kind == "estacion"
                ]
                assert stations.count("xativa") == 2
                assert "silla" in stations
                assert "retirada" not in stations
                assert await network_repo.fetch_node(conn, "retirada") is None
                assert (await network_repo.fetch_coverage(conn)).station_count == len(set(stations))
        finally:
            await tr.rollback()


async def test_coverage_and_sources(client: httpx.AsyncClient) -> None:
    r = await client.get("/api/coverage")
    assert r.status_code == 200
    cov = r.json()
    # Daimiel y Almagro son las dos estaciones de la tercera línea, y Mengíbar-Artichuela y Jaén,
    # las de la cuarta; con esta hay 9 servicios más el día de referencia, los trenes de Jaén
    # que no entraban en la convencional. La de Linares-Baeza a Granada trae cinco estaciones
    # más y los ocho regionales de ese día que no pasan por ninguna otra línea. La de Alcázar
    # de San Juan a Albacete trae 7 estaciones, de Campo de Criptana a Albacete, y un servicio
    # más: de sus 17 trenes de ese día, 16 ya estaban en la convencional y el otro, un Regional
    # Exprés de Alcázar de San Juan a Valencia, solo para en ella una vez.
    # Las de alta velocidad de Córdoba a Granada añaden Puente Genil-Herrera, Antequera-Santa Ana,
    # Antequera AV y Loja (Granada ya estaba) y 30 números de tren: los Avant de Sevilla y de
    # Málaga y los AVE de Barcelona que no paran en Madrid
    # La alta velocidad de Barcelona añade 6: Guadalajara-Yebes, Calatayud, Zaragoza-Delicias,
    # Lleida-Pirineus, Camp de Tarragona y Barcelona-Sants
    # y Málaga-María Zambrano, al prolongar la línea de Córdoba a Málaga
    # y la de Madrid a Valencia, 3: Cuenca-Fernando Zóbel, Requena-Utiel y València-Joaquín Sorolla
    # y la de Albacete a Alicante, 2: Villena Alta Velocidad y Alicante-Terminal
    # y las cuatro de Extremadura, 22: las 11 de Leganés a Monfragüe; 7 en la línea nueva
    # (Plasencia, Cáceres, Garrovilla-Las Vegas, Montijo, Montijo-El Molino, Guadiana y Badajoz);
    # Mérida, y Mirabel, Casas de Millán y Cañaveral en el trazado antiguo
    # y Madrid-Chamartín, la cabecera de la línea de Valencia desde que se cargó su túnel
    # y la de Monforte del Cid a Murcia, 5: Elche Alta Velocidad, Callosa de Segura-Cox,
    # Orihuela-Miguel Hernández, Beniel y Murcia del Carmen
    # y la de Valencia a Camp de Tarragona, 32, de València-Estació del Nord a Cambrils
    # y la de Madrid a Valladolid, 2: Segovia-Guiomar y Valladolid-Campo Grande
    # y la de Valladolid a León, 2: Palencia y León
    # y la de Olmedo a Ourense, 5: Medina del Campo AV, Zamora, Sanabria AV, A Gudiña-Porta de
    # Galicia y Ourense
    # y la de Venta de Baños a Burgos, 1: Burgos-Rosa Manzano
    # y la de León a Gijón, 8: Pola de Lena, Ujo, Mieres-Puente, Llamaquique, Oviedo, Villabona
    # de Asturias, Calzada de Asturias y Gijón-Sanz Crespo
    # y la de Burgos a Vitoria, 7: Briviesca, Pancorbo, Miranda de Ebro, Manzanos, La Puebla de
    # Arganzón, Nanclares-Langraiz y Vitoria-Gasteiz
    # y las dos de Galicia, 14: Santiago de Compostela y las trece que quedan de A Coruña a
    # Vigo-Urzáiz
    # y la de Sevilla a Cádiz, 15: de San Bernardo a Cádiz
    # y la de Barcelona a Figueres, 2: Girona y Figueres-Vilafant
    # y los dos ramales, 3: Toledo, Tardienta y Huesca
    # y la de Barcelona a Portbou, 25: de Passeig de Gràcia a Portbou, salvo Girona
    # y la de Tarragona a Barcelona, 6: Vila-seca, Tarragona, Altafulla-Tamarit, Torredembarra,
    # Sant Vicenç de Calders y Vilanova i la Geltrú
    assert cov["station_count"] == (
        6
        + 22
        + 2
        + 2
        + 5
        + 7
        + 4
        + 6
        + 1
        + 3
        + 2
        + 11
        + 7
        + 1
        + 3
        + 1
        + 5
        + 32
        + 2
        + 2
        + 5
        + 1
        + 8
        + 7
        + 14
        + 15
        + 2
        + 3
        + 25
        + 6  # la de Tarragona a Barcelona: de Vila-seca a Vilanova i la Geltrú
        + 9  # la de València a Alicante por Xàtiva: de Silla a Universidad de Alicante
        + 26  # la de Madrid a Valladolid por Ávila: de Madrid-Ramón y Cajal a Viana
        + 21  # la de Palencia a Santander: de Monzón de Campos a Santander
        + (18 + 5)  # las de Zaragoza a Logroño y de Castejón a Pamplona
        + 2  # Llodio y Bilbao-Abando. Orduña solo delimita tramos.
        + 8  # la de Sevilla a Huelva: de Benacazón a Huelva
        + 2  # el túnel de Atocha a Chamartín: Recoletos y Nuevos Ministerios
        + 19  # Vitoria–Irún reutiliza Vitoria
        + 2  # Almansa y La Encina
        + 4  # Príncipe Pío, Aravaca, Pozuelo y Las Rozas. Pinar ya estaba en la red
        + 11  # nueve paradas interiores, Salamanca y La Alamedilla
        + 8  # de Campillo a Moriscos
        + 1  # Haro
        + 3  # Uharte-Arakil, Etxarri-Aranatz y Altsasu-Pueblo
        + 3  # Tortosa, Campredó y Salou-Port Aventura
        + 17  # la RL2 ya comparte Lleida-Pirineus
        + 1  # Estació de França, Sants y Passeig ya estaban en la 270
        + 19  # entre Lleida y Sant Vicenç y hacia Reus
        + 23  # de Zaragoza a Reus por Caspe
        + 5  # Villanueva, Grañén, Sariñena, Monzón y Binéfar
        + 10  # de Canfranc a Ayerbe
        + 30  # de María de Huerva a Segorbe-Ciudad
        + 14  # de Los Negrales a Segovia
        + 5  # de Torralba a Soria
        + 9  # de Valladolid Universidad a Villaquirán
        + 10  # de Grijota a Palanquinos
        + 1  # Quintana-Raneros
        + 1  # Avilés
        + 13  # estaciones de la 800 desde Villavante a Ponferrada
        + 18  # de Villadepalos a Barra de Miño, sin repetir Monforte
        + 17  # de Sarria a Elviña, sin repetir Monforte ni A Coruña
        + 9  # de Betanzos-Cidade a Ferrol, sin repetir Infesta
        + 17  # el Miño y Tui, sin repetir Ourense ni contar las agujas
        + 5  # Padrón, Pontecesures, Catoira, Cesantes y Redondela-Picota. Portela cambia de vía.
        + 4  # A Friela-Maside, O Carballiño, O Irixo y Lalín
        + 12  # de Nava del Rey a Puebla, sin repetir Medina del Campo ni Zamora
        + 3  # Arroyo de Malpartida, San Vicente y Valencia de Alcántara
        + 14  # de Calamonte a Los Rosales, sin repetir Mérida
        + 11  # de Fregenal a Gibraleón, sin repetir Zafra ni Huelva
        + 6  # de El Higuerón a Lora del Río, seis estaciones de viajeros
        + 11  # de Brazatortas-Veredas a Guareña
        + 6  # Arahal, Marchena, Osuna, Pedrera, Fuente de Piedra y Bobadilla
        + 3  # El Chorro-Caminito del Rey, Las Mellizas y Álora
        + 51  # de San Xoán a Ribadeo, sin duplicar Ferrol
        + 51  # de Vegadeo a Trubia, sin la aguja ni las tres estaciones compartidas
        + 52  # La Corredoria a Torrelavega Centro
        + 37  # la referencia de La Cantábrica no es una estación
        + 48  # La Calzada marca el comienzo de la catenaria
        + 11  # El Genovés a Alcoi
        + 15  # Campillos a Algeciras
        + 7  # Benalúa de Guadix a Almería
        + 3  # Balsicas, Torre-Pacheco y Cartagena
        + 7  # Los siete apeaderos y estaciones de Sant Gabriel a Callosa de Segura
        + 3  # Hellín, Cieza y Archena-Fortuna
        + 8  # De La Robla a Campomanes por Busdongo
        + 32  # de Guadalajara a Grisén, sin repetir Calatayud ni Casetas
        + 1  # Alcalá de Henares
        + 50  # Euskotren, Bilbao-Matiko a Pasaia
        + 9  # De Galtzaraborda a Ficoba sin repetir Pasaia
    )
    # La cifra anterior de referencia incluye veintidós servicios del plan alternativo
    # que eran autobuses o compartían el tramo en tren con otro número el viernes 13.
    # y 117 más con la línea de Madrid a Valladolid: los suyos de ese día, menos los que siguen a
    # Levante, que ya contaban
    # y 61 más ese mismo viernes con las cuatro líneas de Extremadura: los trenes de Madrid a
    # Illescas, Talavera de la Reina, Cáceres y Badajoz y los regionales de Extremadura
    # y 18 más con la línea de Valladolid a León: los Media Distancia de ese día que empiezan o
    # acaban en Valladolid y van por la alta velocidad
    # y 5 más con la de León a Gijón: los regionales y los Media Distancia de ese día que no
    # pasan por ninguna otra línea cargada
    # y 30 más con la de Burgos a Vitoria: los regionales de Miranda de Ebro y de Vitoria, los de
    # Madrid-Príncipe Pío por la línea convencional y los Intercity de Salamanca a Zaragoza
    # y 72 más con las dos de Galicia: los Avant de Ourense a A Coruña y los regionales de
    # A Coruña a Vigo
    # Los servicios de Cádiz en tren se cuentan una sola vez, también si enlazan
    # en Córdoba con un autobús a Jaén.
    # y 33 más con la de Barcelona a Figueres: los Avant de Barcelona a Figueres y los AVE de
    # Barcelona a Lyon
    # y 26 más con el ramal de Toledo: los Avant de Madrid a Toledo de ese día
    # y 62 más con la de Barcelona a Portbou: sus regionales de ese día
    # y 56 más con la de Tarragona a Barcelona: los regionales de Reus, Caspe, Zaragoza, Lleida y
    # Salou-Port Aventura de ese día
    # y 33 más con la línea de València a Alicante por Xàtiva: los que no estaban en otra línea
    # y 107 más con la de Madrid a Valladolid por Ávila: los que no estaban en otra línea
    # y 5 más con la de Palencia a Santander: los regionales de Valladolid a Santander de ese día
    # y 26 más con las de Zaragoza a Logroño y de Castejón a Pamplona, excluidos los
    # trece números por carretera de Calatayud
    # y 2 más con la de Miranda de Ebro a Bilbao: los Intercity de Miranda de Ebro a Bilbao de ese día
    # y 12 más con la de Sevilla a Huelva: los regionales de Sevilla a Huelva, los de Huelva a Zafra
    # y a Jabugo y los Media Distancia de Córdoba a Sevilla de ese día que no estaban en otra línea
    # se excluyen las tres combinaciones por Cercanías a Guadalajara del plan de Sigüenza
    assert (
        cov["service_count"]
        == 619
        - 2  # los números 37087 y 37366 son plazas en los trenes de Madrid
        - 6  # los seis números de autobús de Zaragoza a València y vuelta
        - 22
        + 117
        + 61
        + 18
        + 5
        + 30
        + 72
        + 37
        + 33
        + 26
        + 62
        + 56
        + 33  # los de Xàtiva, sin los 24 números del enlace de la C2 y el autobús
        - 2  # los billetes 09331 y 09366 a Algeciras no son trenes adicionales
        + 107
        + 5
        + 26
        + 2
        + 12
        + 2  # los Intercity de Vitoria a San Sebastián de ese día
        + 15  # trenes con cabecera en Murcia o Cartagena, sin el autobús de Albacete
        + 3  # 37460, 37463 y 38604 solo el 7 de noviembre, antes de la fecha de la descarga
        + 10  # los diez números de regreso de Cerbère en la edición de noviembre
        + 27  # números nuevos de Zaragoza y Caspe
        + 2  # 17121 y 17136 entre Cercedilla y Segovia
        + 12  # regionales de Valladolid y Palencia
        + 2  # los 18214 y 18215
        + 6  # cinco regionales por Quintana y el 37188 en el conjunto activo
        + 12  # números nuevos del valle del Sil y de los trenes de Lugo
        + 12  # regionales de A Coruña por Betanzos
        + 1  # Ourense a Guillarei
        + 6  # cuatro regionales de O Carballiño y dos por Lalín
        + 2  # regionales de Cáceres a Valencia de Alcántara
        + 3  # los que solo recorren la 516
        + 3  # nuevos números con la 400 al oeste de Córdoba
        + 8  # los regionales de vía métrica de Ferrol, incluidos los que llegan a Oviedo
        + 8  # de Oviedo a Llanes y Santander en ambos sentidos
        + 8  # regionales por Aranguren hasta Bilbao La Concordia
        # El 13 de noviembre queda fuera del calendario de la E1, que empieza el 19 de diciembre.
    )
    assert {s["id"] for s in cov["sources"]} >= {
        "adif-obras-louredo-2026",
        "adif-apartadero-as-gandaras-2021",
        "renfe-gtfs-av-ld-md",
        "renfe-regionales-2026-12-17",
        "renfe-regionales-2026-12-18",
        "renfe-md-antequera-algeciras-2026-03",
        "renfe-madrid-algeciras-2026-04",
        "osm-relation-1254828",
        "osm-atocha-via-7",
        "osm-way-1227678077",
        "adif-dependencias-adamuz",
        "osm-relation-18368327",
        "osm-relation-11351144",
        "osm-relation-6759901",
        "wikipedia-linea-522",
        "fcmaf-linea-522",
        "osm-relation-11351146",
        "wikipedia-linea-402",
        "wikipedia-linea-300-alcazar-albacete",
        "osm-relation-6641023",
        "osm-relation-11350675",
        "wikipedia-lineas-410-416",
        "adif-mapa-red",
        "adif-estado-de-la-red",
        "adif-aviso-obras-autopista-ferroviaria",
        # las de Extremadura: geometría, verificación y las de sus dos proyectos
        "osm-relation-18369030",
        "osm-relation-11717892",
        "osm-relation-8117446",
        "osm-relation-6759679",
        "osm-relation-6759731",
        "osm-vias-enlace-aljucen",
        "wikipedia-linea-500",
        "wikipedia-lav-madrid-extremadura",
        "boe-a-2007-21008",
        "mitma-nota-talavera-oropesa-2024-12",
    }
    # 72 fuentes antes de Extremadura (con la relación de OSM de la línea de Albacete a
    # Alicante, la del trazado de Madrid-Chamartín a Torrejón de Velasco y la de la línea de
    # Monforte del Cid a Murcia), 10 de la línea de Valencia a Camp de Tarragona y de sus
    # proyectos y 31 de Extremadura: 6 de geometría, 2 artículos de Wikipedia y 23 notas y
    # anuncios oficiales de la línea nueva y de sus proyectos. Y 3 de la línea de Madrid a
    # Valladolid: su relación de OSM y los artículos de Wikipedia de la línea y de la de Galicia.
    # Y 2 de la de Valladolid a León: la relación de OSM de Venta de Baños a León y su artículo
    # Y 2 de la de Olmedo a Ourense: la relación de OSM de la línea y la de la línea convencional
    # de Zamora a A Coruña, de la que salen la salida de Zamora y la llegada a Ourense
    # Y 9 de la de Venta de Baños a Burgos: el artículo de Wikipedia de la línea, las vías del ramal
    # de Soto de Cerrato en OSM y los 7 anuncios del BOE del proyecto de Burgos a Vitoria
    # Y 5 de la de León a Gijón: las dos relaciones de OSM, el fichero de sus instalaciones y los
    # artículos de Wikipedia de la variante de Pajares y de la línea 130
    # Y 4 de la de Burgos a Vitoria: la relación de OSM de la línea 100, el fichero de sus
    # estaciones, el artículo de Wikipedia de la línea 100 y la nota del Ministerio sobre la «Y»
    # vasca
    # Y 6 de las dos de Galicia: la relación de OSM del Eje Atlántico, los tres ficheros de
    # estaciones y vías de OSM y las dos revisiones de Wikipedia
    # Y 2 de la de Sevilla a Cádiz: el fichero de sus estaciones y los artículos de Wikipedia de la
    # línea 400 y de su esquema
    # Y 2 de la de Barcelona a Figueres: el fichero de sus estaciones en OSM y los horarios
    # abiertos de SNCF, que solo dicen qué trenes faltan
    # y una más: la compilación no oficial de los horarios de Iryo
    # Y 5 de los ramales de Toledo y de Huesca: sus dos relaciones de OSM, sus dos artículos de
    # Wikipedia y el fichero de sus estaciones
    # Y 4 de la de Barcelona a Portbou: las relaciones de OSM de la línea 270 y del R11, el fichero
    # de sus estaciones y los artículos de Wikipedia de la línea
    # Y 3 de la de Tarragona a Barcelona: la relación de OSM del R16, el fichero de sus estaciones y
    # los artículos de Wikipedia de las líneas 210 y 200
    # Y 9 de la de València a Alicante por Xàtiva: tres relaciones de OSM, tres artículos de
    # Wikipedia y tres notas de Adif
    # La de Madrid a Valladolid por Ávila añade dos relaciones y el escape de Las Matas
    # de OSM, el fichero de sus estaciones y el esquema de la línea de Wikipedia
    # Y 7 de la de Palencia a Santander: su relación de OSM, el fichero de sus estaciones, el
    # artículo de Wikipedia de la línea y las cuatro fuentes del proyecto de Palencia a Aguilar
    # Y 6 de las de Zaragoza a Logroño y de Castejón a Pamplona: tres relaciones de OSM, el fichero
    # de sus estaciones y los artículos de Wikipedia de las líneas 700 y 710
    # Y 1 de la de Miranda de Ebro a Bilbao: el fichero de sus estaciones; su relación de OSM y el
    # artículo de la línea 700 ya estaban
    # Y 4 de la de Sevilla a Huelva: sus dos relaciones de OSM, el fichero de sus estaciones y el
    # artículo de la línea 440
    # Y 2 del 24 de diciembre: el cuadro ordinario de la R11 y el de la E1 hacia Bilbao
    assert (
        len(cov["sources"])
        == (
            72
            + 2
            + 10
            + 6
            + 2
            + 23
            + 3
            + 2
            + 2
            + 9
            + 5
            + 4
            + 6
            + 2
            + 2
            + 1
            + 5
            + 4
            + 3
            + 9
            + 4
            + 7
            + 6
            + 1
            + 4
            + 1  # la relación de OSM del túnel de Atocha a Chamartín; los otros dos enlaces usan ficheros ya registrados
            + 1  # la noticia que explica el cambio de rótulos del fichero de Renfe (#263)
            + 2  # plan de Renfe desde el 14/11 y previsión oficial de Adif para las obras (#259)
            + 13  # geometría, verificación y obras de Vitoria–Irún (#220)
            + 10  # ampliación a La Encina
            + 9  # nuevas fuentes del acceso de Príncipe Pío
            + 5  # tres relaciones de Salamanca, catálogo de la RFIG y esquema de mantenimiento
            + 6  # dos relaciones AV, andén de Cantalapiedra y tres fuentes documentales
            + 4  # ficha y DR de la 842, dos observaciones de Renfe
            + 3  # inventario, señalización y pliego de la 014
            + 2  # IDEAdif y puesta en servicio de la 534
            + 5  # dos capas de Adif, dos calendarios de Renfe y el aviso de Adif para Haro
            + 2  # tramos y dependencias de Adif para Pamplona–Altsasu
            + 7  # I001, LFP, Adif, catálogo, ICGC, IGN y recorte del túnel
            + 1  # dependencias de las líneas 620 y 630
            + 3  # cuadro de la R17, correspondencias en Tarragona y ficha de la RT2
            + 4  # OSM, IGN y dos recortes de los accesos de Portbou
            + 5  # E1 de Euskotren, cuadro, dos sentidos del trazado y red de ETS
            + 3  # Los dos sentidos de Pasaia a Hendaia y la frontera del IGN
            + 5  # GTFS de FGC, cuadro, trazado, consigna y velocidades
            + 2  # cánones de Adif AV y atributos de la 024 en OpenStreetMap
            + 1  # comprobación de referencias de paso de Orduña y el acceso por Pozuelo
            + 3  # selección del Raiano, cuadro y directorio de red portugués
            + 8  # siete tablas de SNCF Réseau y su declaración sobre la red
            + 1  # cuadro regional de la R11
            + 2  # cuadro ordinario de la R16 y extracto del GTFS de los regionales
            + 6  # avisos y horarios de Renfe para Puertollano, Murcia, el Miño y Zafra (#342)
            + 5  # horarios y avisos para Castelldefels, Caspe y Les Borges Blanques
            + 3  # planes de transporte de Soria, el Jalón y Teruel
            + 1  # tramos V68 de Adif y Adif AV, para el túnel de Girona
            + 13  # dependencias de la 240 y doce posiciones de Renfe en la 276
            + 4  # eje de la 068, cánones de Adif AV, recorrido de Fomento y oferta de Renfe
            + 4  # eje y vías de la 044, desvíos del canal de acceso
            + 4  # dos avisos de Renfe y dos posiciones del 08061 junto a Urda
            + 3  # transbordos en Almuradiel, Córdoba y el Valle del Guadalquivir
            + 4  # dependencias, aviso y cuadros de la R13 y la R14
            + 4  # dependencias de Zaragoza y Caspe, aviso de Móra y dos cuadros de la R15
            + 2  # dependencias de Tardienta y recuperación del horario de Huesca
            + 1  # el calendario regional del 17 de diciembre, con lanzaderas en enero
            + 1  # la edición del día 18 alcanza el 16 de enero
            + 5  # dependencias y cuatro vías del enlace del cambiador de Delicias
            + 3  # dependencias de Canfranc y vías de la 204 y la 212
            + 6  # dependencias de Teruel, horario anterior al corte y vías del acceso
            + 5  # dependencias, reapertura y tres fuentes de la línea 110
            + 2  # paradas de Soria y trazado
            + 2  # dependencias del Pisuerga y configuración de Palencia
            + 1  # vía hasta el punto de parada de Santander
            + 2  # estaciones y límites de la línea 130 entre Palencia y León
            + 9  # dependencias y vías en Villamuriel y Soto de Cerrato
            + 6  # dependencias de Burgos y sus cinco vías de acceso
            + 22  # León: dependencias, dos declaraciones de red y diecinueve vías
            + 4  # dependencias, trazado y dos estudios del acceso a Avilés
            + 3  # dependencias de Adif y dos relaciones hasta Ponferrada
            + 3  # dependencias de Adif y dos relaciones del Sil
            + 11  # dependencias, dos relaciones y ocho consultas de Lugo y Betanzos
            + 3  # dependencias de Adif y dos relaciones de la 804
            + 11  # avisos, mapas, dependencias y trazados del Miño
            + 3  # dependencias atlánticas, protección de la 828 y memoria de Redondela
            + 1  # dependencias de la vía de O Carballiño
            + 2  # dependencias y relación de la línea a Puebla de Sanabria
            + 2  # dependencias de Adif y trazado de los regionales de la 502
            + 2  # dependencias y relación de la 516
            + 3  # dependencias, relación de la 512 y vía de acceso a Huelva
            + 3  # dependencias, vía de la 400 y horarios de Proximidad por Palma del Río
            + 2  # dependencias y vía por Cabeza del Buey
            + 5  # dependencias, tres relaciones y el paso a la línea de Bobadilla
            + 5  # dependencias, la 436 y tres vías de la cabecera de Málaga
            + 6  # dependencias de la 740, una relación y cuatro referencias de Adif
            + 4  # dependencias, relación, anuncio de bloqueo y mapa 7 de Adif
            + 8  # dependencias, relación, vía activa de Toraño y cinco consultas
            + 2  # servicios por carretera y billetes de enlace de Algeciras
            + 6  # dependencias y fuentes de la 780 y la lanzadera de León
            + 4  # dependencias, vía y dos declaraciones de Adif para la 790
            + 6  # dependencias, bloqueo y transporte alternativo de la 342
            + 4  # dependencias, bloqueos y restricción de capacidad de la 420
            + 4  # 468 y cambiador de Antequera
            + 2  # el plan de Huércal-Viator y el cuadro de los trenes de Madrid
            + 5  # dependencias, trazado, equipamiento y corte antes de Almería
            + 7  # Cartagena, dependencias, dos cuadros de billetes y tres avisos del plan
            + 5  # Dependencias de la 336, relación de OSM, informe de Adif AV, Renfe y BOE
            + 5  # Dependencias de la 320, relación de OSM, Camarillas y dos boletines
            + 1  # Estaciones de la rampa de Pajares en la 130
            + 3  # La 132 en OSM y las dos circulaciones observadas por Olloniego
            + 9  # Pasos por el trazado exterior de Villallana
            + 2  # el apartadero de As Gándaras y los andenes de Louredo-Valos
            + 3  # La 520 y los enlaces de La Isla y Montijo en OpenStreetMap
            + 1  # El mapa de Majarabique y Los Naranjos
            + 1  # Los trenes de Media Distancia que circulan por Sol según Adif
            + 2  # La vía de Atocha y la dependencia de Adamuz
            + 1  # Los cuatro PAET situados con las dependencias de la 050
            + 1  # Los puestos de Pozorrubielos, Chinchilla y Bonete en la 042
            + 1  # Seis puestos de la 040 por sus coordenadas en las dependencias de Adif
            + 1  # Los cuatro puestos de la 030 en el catálogo de dependencias de Adif
            + 3  # Quejigares, los puestos de la 036 y la adjudicación de la segunda vía
            + 1  # El túnel de Zumarraga en la 100 (IGN)
            + 3  # Callosa, Orihuela y Beniel, líneas 046 y 336 (IGN)
            + 4  # Cinco túneles del Eje Atlántico en las líneas 822 y 824 (IGN)
            + 6  # Diez túneles de Ourense a Santiago por la 082 y la 822 (IGN)
            + 1  # Os Casares entre Meamán y Taboadela, línea 982 (IGN)
            + 5  # Pasillo Verde y Recoletos (tres del IGN y dos vías de OSM)
            + 1  # Archivo de posiciones de Renfe en Conxo (Valfiguer)
            + 1  # Escape de Las Matas en la línea 100 (OSM)
            + 1  # Ficha de Adif AV de la variante de Pajares, con los anchos de cada tubo
            + 4  # paradas del Jalón, dos relaciones y estudio de Transportes
            + 7  # seis vías del enlace de Plasencia de Jalón y la norma de Adif
            + 4  # Espelúy, vía de OSM, esquema de FCMAF y dos documentos de Adif
            + 5  # Pravia, las cinco vías que enlazan la 740 y la 762
            + 1  # Túnel de El Cortijo, IGR-RT del IGN
            + 1  # Túnel de Santa Marina, IGR-RT del IGN
            + 7  # Cinco pasos por Villallana y dos por Olloniego los días 19 y 20
            + 1  # Cuadro de Navidad de la R16 entre Barcelona y Tortosa
            + 1  # Horarios de Navidad de la R11 y dos supresiones expresas
            + 6  # pasos de la 276 del 19 y 20 de diciembre
            + 4  # archivo de Valfiguer en la entrada a Sants del 16 y el 19
            + 5  # cuatro llegadas y una salida de Sants con fecha comercial del 21
            + 2  # supresión y vuelta de la parada de Haro
            + 1  # supresión del TER de Portbou el 23 de diciembre
            + 1  # vuelta de los regionales por Castelldefels el 22 de diciembre
            + 5  # cinco días más de posiciones en Villallana y Olloniego
            + 2  # observaciones del 21 y el 22 de diciembre en Asturias
            + 1  # posiciones de Valfiguer en Conxo del 20 y el 21 de diciembre
            + 2  # pasos del 04515 y el 04384 por la 842 el día 22
            + 1  # Billetes de Salamanca a Valladolid y Miranda de Ebro
            + 1  # Plazas Avant de Galicia
            + 2  # Salida de la vía ibérica de Valladolid hacia Universidad
            + 9  # Acceso desde B6405 a la vía 5 de Alacant
            + 3  # dependencias y dos anejos del estudio de Hortaleza
            + 1  # los regionales de Catalunya del 23 de diciembre
            + 3  # vía de los trenes en Asturias, Montijo y Conxo hasta el 22 de diciembre
        )
    )
    assert {
        "rodalies-r11-navidad-2026",
        "renfe-asturias-2026-12-21",
        "renfe-asturias-2026-12-22",
        "sncf-ter-portbou-2026-12-23",
        "renfe-regionales-2026-12-23",
        "renfe-salamanca-zaragoza-2026-11",
        "renfe-plazas-avant-galicia-2026-11",
        "osm-way-1284411034",
        "osm-way-1284411035",
        "osm-way-1174628807",
        "osm-way-403284469",
        "osm-way-403284468",
        "osm-way-502918470",
        "osm-way-403309135",
        "osm-way-822573749",
        "osm-way-396455661",
        "osm-way-561208038",
        "osm-way-396455659",
        "renfe-276-16-15032",
        "renfe-276-19-17050",
        "renfe-276-19-17056",
        "renfe-276-19-18096",
        "renfe-276-19-15032",
        "renfe-276-20-15032",
        "renfe-276-20-17050",
        "renfe-276-20-17056",
        "renfe-276-20-18096",
        "renfe-276-20-18093",
        "renfe-276-21-15032",
        "renfe-276-21-17050",
        "renfe-276-21-17056",
        "renfe-276-21-18093",
        "renfe-276-21-18096",
        "renfe-130-19-04280",
        "renfe-130-19-04110",
        "renfe-130-19-04140",
        "renfe-130-20-04110",
        "renfe-130-20-04140",
        "renfe-132-19-04110",
        "renfe-132-20-04140",
        "renfe-asturias-2026-12-15",
        "renfe-asturias-2026-12-16",
        "renfe-asturias-2026-12-17",
        "renfe-asturias-2026-12-19",
        "renfe-asturias-2026-12-20",
    } <= {s["id"] for s in cov["sources"]}
    assert sum(s["id"] == "adif-tramos-v68" for s in cov["sources"]) == 1
    assert sum(s["id"] == "adif-dependencias-puestos-030" for s in cov["sources"]) == 1
    assert sum(s["id"] == "ign-quejigares-036" for s in cov["sources"]) == 1
    for fuente in (
        "ign-pasillo-verde-910",
        "ign-atocha-recoletos-900",
        "ign-chamartin-recoletos-900",
        "osm-way-741727700",
        "osm-way-1132590446",
    ):
        assert sum(s["id"] == fuente for s in cov["sources"]) == 1
    assert sum(s["id"] == "ign-zumarraga-100" for s in cov["sources"]) == 1
    for source in (
        "ign-a-burata-082",
        "ign-outeiro-082",
        "ign-maside-822",
        "ign-carballino-822",
        "ign-irixo-822",
        "ign-vedra-822",
        "ign-uceira-822",
        "ign-viris-peneda-822",
        "ign-vilagarcia-norte-824",
        "ign-vilagarcia-sur-824",
    ):
        assert sum(s["id"] == source for s in cov["sources"]) == 1
    for source in ("ign-callosa-046", "ign-orihuela-046-336", "ign-beniel-046-336"):
        assert sum(s["id"] == source for s in cov["sources"]) == 1
    assert sum(s["id"] == "adif-dependencias-puestos-036" for s in cov["sources"]) == 1
    assert sum(s["id"] == "adif-av-duplicacion-antequera-granada" for s in cov["sources"]) == 1
    assert sum(s["id"] == "adif-av-variante-pajares" for s in cov["sources"]) == 1
    assert sum(s["id"] == "osm-anden-santander-1453569321" for s in cov["sources"]) == 1
    assert "línea convencional" in cov["notice"]
    assert "la línea convencional Manzanares – Ciudad Real" in cov["notice"]
    assert "la línea convencional Espelúy – Jaén" in cov["notice"]
    assert "la línea convencional Alcázar de San Juan – Albacete" in cov["notice"]
    assert "la línea de alta velocidad Antequera – Granada" in cov["notice"]
    assert "la línea de alta velocidad Madrid – Zaragoza – Barcelona" in cov["notice"]
    assert "la línea de alta velocidad Madrid – Cuenca – Valencia" in cov["notice"]
    assert "la línea de alta velocidad Albacete – Alicante" in cov["notice"]
    assert "la línea de alta velocidad Monforte del Cid – Murcia" in cov["notice"]
    assert "la línea convencional Valencia – Castellón – Camp de Tarragona" in cov["notice"]
    assert "la línea de alta velocidad Madrid – Segovia – Valladolid" in cov["notice"]
    assert "la línea convencional Madrid – Talavera de la Reina – Plasencia" in cov["notice"]
    assert "la línea de alta velocidad Plasencia – Cáceres – Badajoz" in cov["notice"]
    assert "la línea convencional Aljucén – Mérida" in cov["notice"]
    assert "la línea convencional Monfragüe – Cañaveral – Cáceres" in cov["notice"]
    assert "la línea de alta velocidad Valladolid – Palencia – León" in cov["notice"]
    assert "la línea de alta velocidad Olmedo – Zamora – Ourense" in cov["notice"]
    assert "la línea de alta velocidad Venta de Baños – Burgos" in cov["notice"]
    assert "la línea convencional Barcelona – Girona – Portbou" in cov["notice"]
    assert "la línea convencional Valencia – Xàtiva – Alicante" in cov["notice"]
    assert "la línea convencional Palencia – Santander" in cov["notice"]
    assert "la línea convencional Zaragoza – Castejón – Logroño" in cov["notice"]
    assert "la línea convencional Castejón – Pamplona" in cov["notice"]
    assert "la línea convencional Miranda de Ebro – Orduña – Bilbao" in cov["notice"]
    assert "la línea convencional Sevilla – Huelva" in cov["notice"]
    assert (
        "la línea convencional Vitoria – Altsasu – San Sebastián – Irún, la variante de Olloniego"
        in cov["notice"]
    )
    for nombre in (
        "Ávila – Salamanca",
        "Medina del Campo – Salamanca",
        "Logroño – Haro – Miranda de Ebro",
    ):
        assert f"la línea convencional {nombre}" in cov["notice"]
    assert "la línea convencional León – Oviedo – Gijón" in cov["notice"]
    assert "la línea convencional Burgos – Miranda de Ebro – Vitoria" in cov["notice"]
    assert "la línea de alta velocidad Ourense – Santiago de Compostela" in cov["notice"]
    assert "la línea de alta velocidad A Coruña – Santiago – Vigo" in cov["notice"]
    assert "la línea convencional Sevilla – Cádiz" in cov["notice"]
    assert "la línea de alta velocidad Barcelona – Girona – Figueres" in cov["notice"]
    assert "la línea de alta velocidad La Sagra – Toledo" in cov["notice"]
    assert "la línea de alta velocidad Zaragoza – Huesca" in cov["notice"]
    assert "la línea convencional Tarragona – Vilanova i la Geltrú – Barcelona" in cov["notice"]
    assert "el ramal de Tortosa a L'Aldea-Amposta-Tortosa" in cov["notice"]
    assert "el ramal de Salou-Port Aventura a Tarragona" in cov["notice"]
    assert "la línea de Portbou a la frontera en ancho ibérico" in cov["notice"]
    assert "la línea de Portbou a la frontera en ancho estándar" in cov["notice"]
    assert "la línea de Lleida a La Pobla de Segur" in cov["notice"]
    assert "la línea convencional Badajoz – Frontera de Elvas" in cov["notice"]
    assert "la línea convencional Barcelona-Sants – Barcelona-Estació de França" in cov["notice"]
    assert (
        "la línea convencional Sant Vicenç de Calders – Vilafranca del Penedès – L’Hospitalet"
        in cov["notice"]
    )
    assert "la línea convencional Lleida – Valls – Sant Vicenç de Calders" in cov["notice"]
    assert "la línea convencional La Plana-Picamoixons – Reus" in cov["notice"]
    assert "la línea convencional Reus – bifurcación Vila-seca" in cov["notice"]
    assert "la línea convencional Zaragoza-Delicias – Zaragoza-Miraflores" in cov["notice"]
    assert "la línea convencional Zaragoza-Miraflores – Caspe – Reus" in cov["notice"]
    assert "la línea convencional Zaragoza-Miraflores – Tardienta – Lleida" in cov["notice"]
    assert "la línea convencional Canfranc – Huesca" in cov["notice"]
    assert "la línea convencional Zaragoza – Teruel – Sagunt" in cov["notice"]
    assert "la línea convencional Villalba – Segovia" in cov["notice"]
    assert "la línea convencional Guadalajara – Casetas" in cov["notice"]
    assert "la línea convencional Madrid – Guadalajara" in cov["notice"]
    assert "la línea convencional Torralba – Soria" in cov["notice"]
    assert (
        "la línea convencional Valladolid – Burgos, la línea convencional Venta de Baños – Palencia, la línea convencional Palencia – León, la línea convencional Villabona de Asturias – Avilés, la línea convencional Quintana-Raneros – Ponferrada, la línea convencional Ponferrada – Monforte de Lemos, la línea convencional Monforte de Lemos – Ourense, la línea convencional Monforte de Lemos – Lugo – A Coruña, la línea convencional Betanzos-Infesta – Ferrol, la línea convencional Ourense – Vigo-Guixar, la línea convencional Guillarei – Tui – Frontera portuguesa, la línea convencional Angueira – Padrón – Vilagarcía de Arousa, la línea convencional Faxil – Portela – San Amaro, la línea convencional Arcade – Cesantes – Redondela, la línea convencional Ourense – O Carballiño – Santiago de Compostela, la línea convencional Medina del Campo – Zamora – Puebla de Sanabria, la línea convencional Cáceres – Valencia de Alcántara, la línea convencional Mérida – Zafra – Los Rosales, la línea convencional Zafra – Huelva, la línea convencional Córdoba – Sevilla por Palma del Río, la línea convencional Ciudad Real – Mérida por Puertollano, la línea convencional Bifurcación Utrera – Bobadilla por Osuna, la línea convencional Bobadilla – Málaga por El Chorro, la línea de ancho métrico Ferrol – Ribadeo, la línea de ancho métrico Ribadeo – Pravia, la línea de ancho métrico Pravia – Trubia, la línea de ancho métrico Oviedo – Trubia, la línea de ancho métrico Oviedo – Llanes – Santander, la línea de ancho métrico Santander – Bilbao La Concordia, la línea de ancho métrico La Asunción Universidad – Aranguren, la línea convencional Xàtiva – Alcoi, la línea convencional Bobadilla – Ronda – Algeciras, la línea convencional Antequera-Santa Ana – Las Maravillas – Antequera AV, la línea convencional Moreda – Guadix – Almería, la línea convencional El Reguerón – Cartagena, la línea convencional Alicante – El Reguerón por Elx, la línea convencional Chinchilla – Murcia, la rampa de Pajares, la línea de La Isla a San Nicolás por Montijo y Guadiana, la línea de ancho métrico Bilbao-Matiko – Donostia – Pasaia y la línea de ancho métrico Pasaia – Irun – Frontera del Bidasoa"
        in cov["notice"]
    )
    assert [line["id"] for line in cov["lines"]] == [
        LAV,
        CONV,
        MZCR,
        JAEN,
        LBMG,
        ALBACETE,
        LAV_MALAGA,
        LAV_GRANADA,
        BCN,
        LAV_VALENCIA,
        BYPASS_ZARAGOZA,
        BYPASS_LLEIDA,
        LAV_ALICANTE,
        LAV_MURCIA,
        MEDITERRANEO,
        LINK_MONFORTE,
        LAV_VALLADOLID,
        *EXTREMADURA,
        LAV_LEON,
        LAV_OURENSE,
        LAV_BURGOS,
        LEON_GIJON,
        BURGOS_VITORIA,
        LAV_SANTIAGO,
        EJE_ATLANTICO,
        SEVILLA_CADIZ,
        LAV_FIGUERES,
        "lav-la-sagra-toledo",
        "lav-zaragoza-huesca",
        "barcelona-girona-portbou",
        TARRAGONA_BARCELONA,
        "valencia-xativa-alicante",
        "madrid-avila-valladolid",
        "palencia-santander",
        "zaragoza-castejon-logrono",
        "castejon-pamplona",
        "miranda-bilbao",
        "sevilla-huelva",
        "enlace-soto-de-cerrato",
        "enlace-aljucen-la-garrovilla",
        "enlace-atocha-chamartin",
        "vitoria-irun",
        "variante-olloniego",
        "enlace-la-encina-caudete",
        "enlace-principe-pio-pinar",
        "avila-salamanca",
        "medina-del-campo-salamanca",
        "enlace-medina-av-salamanca",
        "logrono-miranda",
        "enlace-el-chaparral-arroyo-de-la-herrera",
        "enlace-gobantes-bobadilla",
        "enlace-conxo",
        "pamplona-altsasu",
        "enlace-altsasu-vitoria",
        "llers-frontera-pertus",
        "tortosa-l-aldea",
        "salou-tarragona",
        "portbou-iberico",
        "portbou-estandar",
        "lleida-la-pobla",
        "badajoz-elvas",
        "enlace-blancales-yeles",
        "barcelona-sants-franca",
        "sant-vicenc-vilafranca",
        "hospitalet-sants",
        "enlace-perales-del-rio",
        "enlace-jesus-joaquin-sorolla",
        "lleida-valls-sant-vicenc",
        "la-plana-reus",
        "reus-bif-vila-seca",
        "zaragoza-delicias-miraflores",
        "miraflores-caspe-reus",
        "miraflores-tardienta-lleida",
        "enlace-cambiador-zaragoza",
        "canfranc-huesca",
        "zaragoza-teruel-sagunt",
        "enlace-pasillo-verde",
        "villalba-segovia",
        "villallana-ujo",
        "guadalajara-casetas",
        "madrid-guadalajara",
        "torralba-soria",
        "valladolid-burgos",
        "venta-de-banos-palencia",
        "ramal-magaz",
        "palencia-leon",
        "enlace-cambiador-villamuriel",
        "enlace-cambiador-burgos",
        "enlace-cambiador-vilecha",
        "enlace-cambiador-clasificacion",
        "enlace-quintana-raneros",
        "villabona-aviles",
        "astorga-ponferrada",
        "ponferrada-monforte",
        "monforte-ourense",
        "monforte-lugo-coruna",
        "betanzos-ferrol",
        "ourense-vigo-guixar",
        "guillarei-tui",
        "enlace-guillarei",
        "angueira-vilagarcia",
        "faxil-san-amaro",
        "arcade-redondela",
        "conv-ourense-santiago",
        "medina-zamora-sanabria",
        "caceres-valencia-de-alcantara",
        "merida-zafra-los-rosales",
        "zafra-huelva",
        "cordoba-sevilla-convencional",
        "ciudad-real-puertollano-merida",
        "utrera-osuna-bobadilla",
        "bobadilla-el-chorro-malaga",
        "ferrol-ribadeo",
        "ribadeo-pravia",
        "pravia-trubia",
        "oviedo-trubia",
        "oviedo-llanes-santander",
        "santander-bilbao-concordia",
        "asuncion-aranguren",
        "xativa-alcoi",
        "bobadilla-ronda-algeciras",
        "antequera-av-las-maravillas",
        "enlace-cambiador-antequera",
        "moreda-guadix-almeria",
        "enlace-moreda",
        "murcia-cartagena",
        "alicante-elx-murcia",
        "chinchilla-murcia",
        "rampa-pajares",
        "la-isla-san-nicolas",
        "enlace-bif-la-isla",
        "enlace-montijo-este",
        "enlace-montijo-oeste",
        "enlace-cambiador-majarabique",
        "enlace-tunel-sol",
        "enlace-cambiador-plasencia-de-jalon",
        "enlace-espeluy",
        "bilbao-pasaia",
        "pasaia-frontera-bidasoa",
        "enlace-grisen",
        "enlace-san-jeronimo",
    ]
    # la cobertura dice de qué conjunto de datos salen las cifras y el día de referencia
    # un conjunto por fuente de horarios: el de Ouigo y el de Renfe
    ouigo, dataset = cov["datasets"]
    assert dataset["id"] == "renfe-gtfs-av-ld-md-2026-11-08"
    assert dataset["source_id"] == "renfe-gtfs-av-ld-md" and dataset["operator_id"] == "renfe"
    assert dataset["file"] == "raw/renfe/google_transit_av_ld_md_2026-11-08.zip"
    assert dataset["retrieved_on"] == "2026-11-08"
    assert (ouigo["id"], ouigo["operator_id"]) == (OUIGO_DATASET_ID, OUIGO_OPERATOR_ID)
    assert (ouigo["valid_from"], ouigo["valid_to"]) == ("2026-06-26", "2026-12-12")
    # los horarios «válidos» son los días que cubren los dos ficheros a la vez: empiezan con el
    # de Renfe y terminan con el de Ouigo, y el día de referencia cae dentro de los dos
    assert (cov["feed_start"], cov["feed_end"]) == (dataset["valid_from"], ouigo["valid_to"])
    # el laborable con más servicios: con la línea de Barcelona es el jueves 12, no el viernes 13
    # con la línea de Valencia el día de referencia vuelve a ser el viernes 13
    assert cov["reference_date"] == "2026-11-13"
    for d in cov["datasets"]:
        assert d["valid_from"] <= cov["reference_date"] <= d["valid_to"]
    # los operadores de trenes, con su fuente y si sus horarios están cargados
    operators = {o["id"]: o for o in cov["operators"] if o["role"] == "operador"}
    assert {k: (o["timetable"], o["source_id"]) for k, o in operators.items()} == {
        "renfe": ("cargado", "renfe-gtfs-av-ld-md"),
        "ouigo": ("cargado", OUIGO_SOURCE_ID),
        # los trenes de Iryo se cargan de una compilación no oficial, con su propia fuente
        "iryo": ("no_oficial", "iryo-gtfs-no-oficial"),
        "sncf": ("cargado", "sncf-horarios-abiertos"),
        "fgc": ("cargado", "fgc-rl2"),
        "euskotren": ("cargado", "euskotren-e1-gtfs"),
        "cp": ("cargado", "cp-raiano"),
    }
    assert {line["id"]: line["operator_ids"] for line in cov["lines"]} == {
        LAV: ["iryo", "ouigo", "renfe"],
        CONV: ["renfe"],
        MZCR: ["renfe"],
        JAEN: ["renfe"],
        LBMG: ["renfe"],
        ALBACETE: ["renfe"],
        LAV_MALAGA: ["iryo", "ouigo", "renfe"],
        LAV_GRANADA: ["renfe"],
        BCN: ["iryo", "ouigo", "renfe"],
        LAV_VALENCIA: ["iryo", "ouigo", "renfe"],
        # los baipases declaran los operadores de su línea
        BYPASS_ZARAGOZA: ["iryo", "ouigo", "renfe"],
        BYPASS_LLEIDA: ["iryo", "ouigo", "renfe"],
        LAV_ALICANTE: ["iryo", "ouigo", "renfe"],
        # Iryo no llega a Murcia
        LAV_MURCIA: ["ouigo", "renfe"],
        LINK_MONFORTE: ["ouigo", "renfe"],
        # por la línea de la costa solo circula Renfe
        MEDITERRANEO: ["renfe"],
        LAV_VALLADOLID: ["ouigo", "renfe"],
        # en Extremadura solo circula Renfe
        **dict.fromkeys(EXTREMADURA, ["renfe"]),
        # los trenes de Ouigo acaban en Valladolid
        LAV_LEON: ["renfe"],
        LAV_OURENSE: ["renfe"],
        LAV_BURGOS: ["renfe"],
        LEON_GIJON: ["renfe"],
        BURGOS_VITORIA: ["renfe"],
        LAV_SANTIAGO: ["renfe"],
        EJE_ATLANTICO: ["renfe"],
        SEVILLA_CADIZ: ["renfe"],
        # Ouigo e Iryo acaban en Barcelona; SNCF recorre la de Figueres
        LAV_FIGUERES: ["renfe", "sncf"],
        "lav-la-sagra-toledo": ["renfe"],
        "lav-zaragoza-huesca": ["renfe"],
        "barcelona-girona-portbou": ["renfe"],
        TARRAGONA_BARCELONA: ["renfe"],
        "valencia-xativa-alicante": ["renfe"],
        "madrid-avila-valladolid": ["renfe"],
        "palencia-santander": ["renfe"],
        "zaragoza-castejon-logrono": ["renfe"],
        "castejon-pamplona": ["renfe"],
        "miranda-bilbao": ["renfe"],
        "sevilla-huelva": ["renfe"],
        "enlace-soto-de-cerrato": ["renfe"],
        "enlace-aljucen-la-garrovilla": ["renfe"],
        "enlace-atocha-chamartin": ["renfe"],
        "vitoria-irun": ["renfe"],
        "enlace-la-encina-caudete": ["renfe"],
        "enlace-principe-pio-pinar": ["renfe"],
        "avila-salamanca": ["renfe"],
        "medina-del-campo-salamanca": ["renfe"],
        "enlace-medina-av-salamanca": ["renfe"],
        "enlace-el-chaparral-arroyo-de-la-herrera": ["renfe"],
        "enlace-gobantes-bobadilla": ["renfe"],
        "enlace-conxo": ["renfe"],
        "pamplona-altsasu": ["renfe"],
        "enlace-altsasu-vitoria": ["renfe"],
        "llers-frontera-pertus": ["renfe", "sncf"],
        "tortosa-l-aldea": ["renfe"],
        "salou-tarragona": ["renfe"],
        "portbou-iberico": ["renfe"],
        "portbou-estandar": ["sncf"],
        "lleida-la-pobla": ["fgc"],
        "bilbao-pasaia": ["euskotren"],
        "pasaia-frontera-bidasoa": ["euskotren"],
        "badajoz-elvas": ["cp"],
        "enlace-blancales-yeles": ["renfe"],
        "barcelona-sants-franca": ["renfe"],
        "sant-vicenc-vilafranca": ["renfe"],
        "hospitalet-sants": ["renfe"],
        "enlace-perales-del-rio": ["renfe"],
        "enlace-jesus-joaquin-sorolla": ["renfe"],
        "lleida-valls-sant-vicenc": ["renfe"],
        "la-plana-reus": ["renfe"],
        "reus-bif-vila-seca": ["renfe"],
        "zaragoza-delicias-miraflores": ["renfe"],
        "miraflores-caspe-reus": ["renfe"],
        "miraflores-tardienta-lleida": ["renfe"],
        "enlace-cambiador-zaragoza": ["renfe"],
        "canfranc-huesca": ["renfe"],
        "zaragoza-teruel-sagunt": ["renfe"],
        "enlace-pasillo-verde": ["renfe"],
        "villalba-segovia": ["renfe"],
        "torralba-soria": ["renfe"],
        "valladolid-burgos": ["renfe"],
        "venta-de-banos-palencia": ["renfe"],
        "ramal-magaz": ["renfe"],
        "palencia-leon": ["renfe"],
        "enlace-cambiador-villamuriel": ["renfe"],
        "enlace-cambiador-burgos": ["renfe"],
        "enlace-cambiador-vilecha": ["renfe"],
        "enlace-cambiador-clasificacion": ["renfe"],
        "enlace-quintana-raneros": ["renfe"],
        "villabona-aviles": ["renfe"],
        "astorga-ponferrada": ["renfe"],
        "ponferrada-monforte": ["renfe"],
        "monforte-ourense": ["renfe"],
        "monforte-lugo-coruna": ["renfe"],
        "betanzos-ferrol": ["renfe"],
        "ourense-vigo-guixar": ["renfe"],
        "guillarei-tui": ["renfe"],
        "enlace-guillarei": ["renfe"],
        "angueira-vilagarcia": ["renfe"],
        "faxil-san-amaro": ["renfe"],
        "arcade-redondela": ["renfe"],
        "conv-ourense-santiago": ["renfe"],
        "medina-zamora-sanabria": ["renfe"],
        "caceres-valencia-de-alcantara": ["renfe"],
        "merida-zafra-los-rosales": ["renfe"],
        "zafra-huelva": ["renfe"],
        "cordoba-sevilla-convencional": ["renfe"],
        "ciudad-real-puertollano-merida": ["renfe"],
        "utrera-osuna-bobadilla": ["renfe"],
        "bobadilla-el-chorro-malaga": ["renfe"],
        "ferrol-ribadeo": ["renfe"],
        "ribadeo-pravia": ["renfe"],
        "pravia-trubia": ["renfe"],
        "oviedo-trubia": ["renfe"],
        "oviedo-llanes-santander": ["renfe"],
        "santander-bilbao-concordia": ["renfe"],
        "asuncion-aranguren": ["renfe"],
        "xativa-alcoi": ["renfe"],
        "bobadilla-ronda-algeciras": ["renfe"],
        "antequera-av-las-maravillas": ["renfe"],
        "enlace-cambiador-antequera": ["renfe"],
        "moreda-guadix-almeria": ["renfe"],
        "enlace-moreda": ["renfe"],
        "murcia-cartagena": ["renfe"],
        "alicante-elx-murcia": ["renfe"],
        "chinchilla-murcia": ["renfe"],
        "rampa-pajares": ["renfe"],
        "la-isla-san-nicolas": ["renfe"],
        "enlace-bif-la-isla": ["renfe"],
        "enlace-montijo-este": ["renfe"],
        "enlace-montijo-oeste": ["renfe"],
        "enlace-cambiador-majarabique": ["renfe"],
        "enlace-tunel-sol": ["renfe"],
        "enlace-cambiador-plasencia-de-jalon": ["renfe"],
        "enlace-espeluy": ["renfe"],
        "enlace-grisen": ["renfe"],
        "enlace-san-jeronimo": ["renfe"],
        "variante-olloniego": ["renfe"],
        "villallana-ujo": ["renfe"],
        "guadalajara-casetas": ["renfe"],
        "madrid-guadalajara": ["renfe"],
        "logrono-miranda": ["renfe"],
    }
    assert (
        "con los servicios de Comboios de Portugal, Euskotren, FGC, Iryo, Ouigo España, Renfe Viajeros y SNCF"
        " Voyageurs que circulan por esta red" in cov["notice"]
    )
    assert (
        "Los horarios de Iryo salen de una compilación no oficial, que no publica el operador"
        in cov["notice"]
    )
    assert (
        "Los horarios de Euskotren salen de una compilación no oficial, que no publica el operador"
        not in cov["notice"]
    )
    assert "No están los trenes" not in cov["notice"]
    assert "interrupciones" in cov["notice"]
    assert cov["reference_date"] is not None


async def test_cobertura_por_fecha_y_por_linea_sin_confundir_la_caducidad_con_un_cierre(
    client: httpx.AsyncClient,
) -> None:
    tramo = "lav-madrid-sevilla:ciudad-real:puertollano"
    ruta = f"/api/segments/{tramo}/services"
    historico = (await client.get(ruta, params={"date": "2026-11-13"})).json()
    assert not historico.get("missing_operator_ids")
    assert sum(p["service"]["operator_id"] == "ouigo" for p in historico["passes"]) == 12
    dia = "2026-12-13"
    for endpoint in (
        ruta,
        "/api/nodes/ciudad-real/services",
        "/api/lines/lav-madrid-sevilla",
        "/api/segment-counts",
    ):
        respuesta = await client.get(endpoint, params={"date": dia})
        assert respuesta.status_code == 200
        assert respuesta.json()["missing_operator_ids"] == ["ouigo"]
    otra = (await client.get(f"/api/lines/{JAEN}", params={"date": dia})).json()
    assert not otra.get("missing_operator_ids")
    vacio = (await client.get(ruta, params={"date": "2028-01-01"})).json()
    assert vacio["passes"] == [] and vacio["missing_operator_ids"] == ["ouigo", "renfe"]
    for fecha, inicio, fin in [(dia, "08:00", "09:00"), ("2026-12-12", "23:00", "01:00")]:
        simulacion = await client.post(
            "/api/simulations/closure",
            json={
                "segment_id": tramo,
                "date": fecha,
                "start": inicio,
                "end": fin,
            },
        )
        assert simulacion.status_code == 200
        resultado = simulacion.json()
        assert resultado["missing_operator_ids"] == ["ouigo"]
        assert any("Horario no disponible para Ouigo España" in c for c in resultado["caveats"])


async def test_lagunas_de_la_edicion_de_noviembre_por_dia_y_al_cruzar_medianoche(
    client: httpx.AsyncClient,
) -> None:
    cobertura = (await client.get("/api/coverage")).json()
    dataset = next(d for d in cobertura["datasets"] if d["operator_id"] == "renfe")
    assert dataset["valid_to"] == "2027-09-29"
    assert dataset["calendar_limits"] == [
        {
            "start": "2027-01-25",
            "end": "2027-09-28",
            "kind": "unavailable",
            "min_numbers": 0,
            "max_numbers": 0,
        },
        {
            "start": "2027-09-29",
            "end": "2027-09-29",
            "kind": "partial",
            "min_numbers": 4,
            "max_numbers": 4,
        },
    ]
    tramo = "lav-madrid-sevilla:ciudad-real:puertollano"
    for fecha, faltan, parciales in [
        ("2027-01-24", ["ouigo"], []),
        ("2027-01-25", ["ouigo", "renfe"], []),
        ("2027-09-29", ["ouigo"], ["renfe"]),
        ("2027-09-30", ["ouigo", "renfe"], []),
    ]:
        for endpoint in (
            f"/api/segments/{tramo}/services",
            "/api/nodes/ciudad-real/services",
            "/api/lines/lav-madrid-sevilla",
            "/api/segment-counts",
        ):
            respuesta = await client.get(endpoint, params={"date": fecha})
            assert respuesta.status_code == 200
            assert respuesta.json()["missing_operator_ids"] == faltan
            assert respuesta.json().get("partial_operator_ids", []) == parciales
    for fin, aviso in [("00:00", False), ("00:01", True)]:
        out = await client.post(
            "/api/simulations/closure",
            json={"segment_id": tramo, "date": "2027-09-28", "start": "23:30", "end": fin},
        )
        assert out.status_code == 200
        cierre = out.json()
        assert cierre["missing_operator_ids"] == ["ouigo", "renfe"]
        assert cierre.get("partial_operator_ids", []) == (["renfe"] if aviso else [])
        assert any("Horario parcial para Renfe Viajeros" in c for c in cierre["caveats"]) is aviso


async def test_segment_counts_are_split_by_operator(client: httpx.AsyncClient) -> None:
    """El 13/11/2026: 12 trenes de Ouigo entre Madrid y la bifurcación de Málaga y 6 hasta Sevilla;
    en las líneas convencionales, solo Renfe."""
    body = (await client.get("/api/segment-counts", params={"date": "2026-11-13"})).json()
    split, totals = body["by_operator"], body["counts"]
    assert {s: sum(by.values()) for s, by in split.items()} == totals
    # Salen o llegan también por aquí los ocho de Cuenca que usan Atocha.
    # En Torrejón de Velasco dejan la 010 para tomar la 040 o viceversa.
    assert split[f"{LAV}:madrid-puerta-de-atocha:bif-los-gavilanes"] == {
        "renfe": 118,
        "ouigo": 12,
    }
    # en Los Gavilanes se incorporan los 8 AVE de Barcelona que no paran en Madrid, y en Yeles,
    # los 2 de Valencia; hasta La Sagra van además los 30 Avant de Toledo
    assert split[f"{LAV}:bif-los-gavilanes:bif-torrejon-de-velasco"] == {"renfe": 126, "ouigo": 12}
    assert split[f"{LAV}:bif-yeles:bif-la-sagra"] == {"renfe": 120, "ouigo": 12}
    assert split[f"{LAV}:ciudad-real:puertollano"] == {"renfe": 110, "ouigo": 12}
    # entre Córdoba y la bifurcación de Málaga pasan además los Avant de Sevilla a Málaga y a
    # Granada, que van y vuelven por el tramo y cuentan una vez
    assert split[f"{LAV}:cordoba:bif-malaga"] == {"renfe": 132, "ouigo": 12}
    assert split[f"{LAV}:bif-malaga:majarabique"] == {"renfe": 83, "ouigo": 6}
    # Ocho trenes de Cádiz y los dos de Huelva con parada en Santa Justa entran por la 400. Otros
    # dos de Huelva no paran en Sevilla y salen por San Jerónimo.
    assert split["enlace-cambiador-majarabique:majarabique:cambiador-majarabique"] == {"renfe": 12}
    assert split["enlace-san-jeronimo:bif-san-jeronimo-cambiador:bif-san-jeronimo"] == {"renfe": 2}
    assert split[f"{LAV}:majarabique:sevilla-santa-justa"] == {"renfe": 71, "ouigo": 6}
    lav = [by for s, by in split.items() if s.startswith(f"{LAV}:")]
    assert len(lav) == 13 and all(set(by) == {"renfe", "ouigo"} for by in lav)
    # los 6 Ouigo de Málaga siguen por la línea de Córdoba a Málaga; a Granada solo va Renfe
    malaga = [by for s, by in split.items() if s.startswith(f"{LAV_MALAGA}:")]
    # hasta Antequera-Santa Ana, 69 de Renfe. Allí se van los de Granada y en la
    # bifurcación Gobantes entran los Avant de Málaga a Granada
    assert len(malaga) == 8 and all(by["ouigo"] == 6 for by in malaga)
    assert sorted(by["renfe"] for by in malaga) == [51, 57, 57, 57, 69, 69, 69, 69]
    assert split[f"{LAV_MALAGA}:antequera-santa-ana:bif-gobantes"] == {"renfe": 51, "ouigo": 6}
    assert split[f"{LAV_GRANADA}:antequera-santa-ana:bif-bobadilla"] == {"renfe": 18}
    assert split[f"{LAV_GRANADA}:loja:bif-tocon"] == {"renfe": 24}
    assert split[f"{LAV_GRANADA}:bif-tocon:pb-illora"] == {"renfe": 24}
    assert split[f"{LAV_GRANADA}:pb-illora:bif-la-chana"] == {"renfe": 24}
    with_ouigo = (
        f"{LAV}:",
        f"{LAV_MALAGA}:",
        f"{BCN}:",
        f"{LAV_VALENCIA}:",
        f"{BYPASS_ZARAGOZA}:",
        f"{BYPASS_LLEIDA}:",
        f"{LAV_ALICANTE}:",
        f"{LAV_MURCIA}:",
        f"{LAV_VALLADOLID}:",
        f"{LINK_MONFORTE}:",
    )
    # en la alta velocidad de Barcelona, 11 de Ouigo en cada tramo que no sea de una estación con
    # baipás. De Madrid salen 63 de Renfe; por Vallecas entran los de Andalucía que no pasan por
    # Atocha; en Plasencia de Jalón salen los de Pamplona y Logroño, y de Camp de Tarragona a
    # Barcelona se suman los Euromed y los demás trenes del Corredor Mediterráneo
    bcn = {s.removeprefix(f"{BCN}:"): by for s, by in split.items() if s.startswith(f"{BCN}:")}
    through = {
        "bif-moncasi:bif-cambiador-zaragoza": {"renfe": 49, "ouigo": 7},
        "bif-cambiador-zaragoza:zaragoza-delicias": {"renfe": 56, "ouigo": 7},
        "zaragoza-delicias:bif-huesca": {"renfe": 48, "ouigo": 7},
        "bif-huesca:bif-canal-imperial": {"renfe": 44, "ouigo": 7},
        "bif-les-torres-de-sanui:lleida-pirineus": {"renfe": 31},
        "lleida-pirineus:bif-artesa-de-lleida": {"renfe": 47},
    }
    assert len(bcn) == 21
    assert all(by["ouigo"] == 11 for s, by in bcn.items() if s not in through)
    assert bcn["madrid-puerta-de-atocha:bif-vallecas-av"]["renfe"] == 63
    assert bcn["bif-vallecas-av:guadalajara-yebes"]["renfe"] == 71
    assert bcn["calatayud:bif-plasencia-de-jalon"]["renfe"] == 79
    assert bcn["bif-plasencia-de-jalon:bif-moncasi"]["renfe"] == 67
    # Los doce trenes que dejan la 050 recorren los tres tramos del enlace y llegan a Cabañas.
    for k in (
        "enlace-cambiador-plasencia-de-jalon:bif-plasencia-de-jalon:union-plasencia-de-jalon",
        "enlace-cambiador-plasencia-de-jalon:union-plasencia-de-jalon:cambiador-plasencia-de-jalon",
        "enlace-cambiador-plasencia-de-jalon:cambiador-plasencia-de-jalon:aguja-plasencia-de-jalon",
        "guadalajara-casetas:aguja-plasencia-de-jalon:grisen",
        "enlace-grisen:grisen:cabanas-de-ebro",
    ):
        assert split[k] == {"renfe": 12}
    # los tramos de las dos estaciones solo llevan los trenes que paran en ellas o salen de la
    # línea por ellas: ningún Ouigo para en Lleida, y cuatro tampoco en Zaragoza. Los demás van
    # por el baipás, y lo que llega a cada bifurcación sale por un camino o por el otro
    assert {s: bcn[s] for s in through} == through
    around_zaragoza = split[f"{BYPASS_ZARAGOZA}:bif-moncasi:bif-canal-imperial"]
    around_lleida = split[f"{BYPASS_LLEIDA}:bif-les-torres-de-sanui:bif-artesa-de-lleida"]
    assert around_zaragoza == {"renfe": 18, "ouigo": 4}
    assert around_lleida == {"renfe": 31, "ouigo": 11}
    assert bcn["bif-plasencia-de-jalon:bif-moncasi"]["renfe"] == 49 + 18
    assert bcn["bif-canal-imperial:bujaraloz"]["renfe"] == 44 + 18
    assert bcn["bif-artesa-de-lleida:l-espluga-de-francoli"]["renfe"] == 47 + 31
    assert bcn["l-espluga-de-francoli:camp-de-tarragona"]["renfe"] == 78
    assert bcn["vilafranca-del-penedes:barcelona-sants"]["renfe"] == 97
    # en la de Monforte del Cid a Murcia, 36 trenes en cada tramo salvo el primero: de la
    # bifurcación de Murcia a la de Vinalopó solo pasan los 6 que no entran en Alicante
    murcia = {
        s.removeprefix(f"{LAV_MURCIA}:"): by
        for s, by in split.items()
        if s.startswith(f"{LAV_MURCIA}:")
    }
    assert len(murcia) == 9
    assert murcia.pop("bif-murcia:bif-vinalopo") == {"renfe": 4, "ouigo": 2}
    por_cartagena = [by for s, by in split.items() if s.startswith("murcia-cartagena:")]
    assert len(por_cartagena) == 4
    assert all(by == {"renfe": 20} for by in por_cartagena)
    assert murcia.pop("bif-el-regueron:aguja-el-regueron") == {"renfe": 30 + 20, "ouigo": 6}
    # De los seis trenes por Elx, cinco también van a Cartagena. El 14123 acaba en Murcia.
    assert murcia.pop("aguja-el-regueron:murcia-del-carmen") == {"renfe": 30 + 20 + 1, "ouigo": 6}
    elx = [by for s, by in split.items() if s.startswith("alicante-elx-murcia:")]
    assert len(elx) == 12 and all(by == {"renfe": 6} for by in elx)
    assert not any(by for s, by in split.items() if s.startswith("chinchilla-murcia:"))
    assert all(by == {"renfe": 30, "ouigo": 6} for by in murcia.values())
    # y por el enlace de Monforte del Cid, los 30 que pasan por Alicante
    link = f"{LINK_MONFORTE}:monforte-del-cid-av:bif-vinalopo"
    assert split[link] == {"renfe": 26, "ouigo": 4}
    assert all(set(by) == {"renfe"} for s, by in split.items() if not s.startswith(with_ouigo))
    # las listas de trenes del tramo y de la estación llevan el operador de cada servicio
    r = await client.get(
        f"/api/segments/{LAV}:ciudad-real:puertollano/services", params={"date": "2026-11-13"}
    )
    passes = r.json()["passes"]
    ouigo = [p for p in passes if p["service"]["operator_id"] == "ouigo"]
    assert len(passes) == 122 and len(ouigo) == 12
    assert {p["service"]["product"] for p in ouigo} == {"Ouigo"}
    assert {p["kind"] for p in ouigo} == {"estimado"}
    first = ouigo[0]["service"]
    assert (first["train_number"], first["origin_name"], first["destination_name"]) == (
        "6476",
        "Madrid-Puerta de Atocha",
        "Sevilla-Santa Justa",
    )
    calls = (await client.get("/api/nodes/cordoba/services", params={"date": "2026-11-13"})).json()[
        "calls"
    ]
    assert len([c for c in calls if c["operator_id"] == "ouigo"]) == 12
    assert {c["operator_id"] for c in calls} == {"renfe", "ouigo"}
    conv = (
        await client.get("/api/nodes/alcazar-de-san-juan/services", params={"date": "2026-11-13"})
    ).json()["calls"]
    assert {c["operator_id"] for c in conv} == {"renfe"}


def _direct_trains(origin: list[dict[str, Any]], dest: list[dict[str, Any]]) -> int:
    """Trenes directos como los cuenta el comparador del visor (``trenesDirectos``)."""
    arrivals = {c["service_id"]: c for c in dest}
    n = 0
    for c in origin:
        to = arrivals.get(c["service_id"])
        if to is None or not c["boards"] or not to["alights"]:
            continue
        departure: str | None = c["departure"] or c["arrival"]
        arrival: str | None = to["arrival"] or to["departure"]
        if not departure or not arrival:
            continue
        n += _minutes(arrival) > _minutes(departure)
    return n


def _minutes(hhmm: str) -> int:
    return int(hhmm[:2]) * 60 + int(hhmm[3:5]) + (1440 if hhmm.endswith("(+1)") else 0)


async def test_direct_destinations_from_ciudad_real(client: httpx.AsyncClient) -> None:
    """El 13/11/2026, con el GTFS real: a dónde se llega desde Ciudad Real sin cambiar de tren."""
    body = (
        await client.get("/api/nodes/ciudad-real/services", params={"date": "2026-11-13"})
    ).json()
    dest = body["destinations"]
    by_node = {d["node_id"]: d for d in dest if d["node_id"]}
    assert {
        "madrid-puerta-de-atocha",
        "sevilla-santa-justa",
        "cordoba",
        "puertollano",
        "alcazar-de-san-juan",
    } <= set(by_node)
    assert "ciudad-real" not in by_node
    # del más frecuente al menos
    assert [d["trains"] for d in dest] == sorted((d["trains"] for d in dest), reverse=True)
    assert (dest[0]["node_id"], dest[0]["name"], dest[0]["trains"]) == ("cordoba", "Córdoba", 25)
    # cuatro de ellos, los AVE de Barcelona a Sevilla, a Málaga y a Granada, que no pasan por
    # Madrid
    assert dest[0]["products"] == ["Intercity", "AVE", "AVLO", "Alvia"]
    assert dest[0]["operators"] == [{"operator_id": "renfe", "trains": 25}]
    assert (dest[0]["first_departure"], dest[0]["last_departure"]) == ("07:55", "22:01")
    # Por Ciudad Real pasan 23 trenes hacia Madrid, pero 11 solo dejan viajeros allí (los
    # Intercity y un Alvia que vienen de Andalucía): a Madrid se puede ir en 12
    assert by_node["madrid-puerta-de-atocha"]["trains"] == 12
    assert by_node["alcazar-de-san-juan"]["products"] == ["Media Distancia"]
    # Málaga es ya una estación de la red; fuera de ella, el destino lleva el nombre de la parada
    assert by_node["malaga-maria-zambrano"]["trains"] == 9
    outside = {d["name"]: d["trains"] for d in dest if d["node_id"] is None}
    assert "Málaga María Zambrano" not in outside
    # Badajoz también lo es, con las líneas de Extremadura. Y son 2 trenes, no 1: al Media
    # Distancia que viene de Alcázar de San Juan se suma el Regional Exprés que sale de Ciudad
    # Real, que no recorría ninguna línea cargada y ahora entra por la de Plasencia a Badajoz
    assert "Badajoz" not in outside and by_node["badajoz"]["trains"] == 2
    assert "Villanueva de la Serena" not in outside
    assert by_node["villanueva-de-la-serena"]["trains"] == 2
    # 4 de los destinos que antes quedaban fuera de la red son ahora estaciones cargadas: Puente
    # Genil-Herrera, Antequera-Santa Ana, Antequera AV y Granada
    # y otros 4 por los AVE de Barcelona a Sevilla, que paran en Ciudad Real: Zaragoza-Delicias,
    # Lleida-Pirineus, Camp de Tarragona y Barcelona-Sants
    # y 2 más con la línea de Madrid a Valencia: Cuenca-Fernando Zóbel y València-Joaquín Sorolla
    # y 1 más con la de Albacete a Alicante: Alicante-Terminal, adonde llegan dos Media Distancia;
    # y 5 más con las de Extremadura, del camino de Ciudad Real a Badajoz: Mérida,
    # Garrovilla-Las Vegas, Montijo, Montijo-El Molino y Badajoz
    # y 1 más: Madrid-Chamartín, que ya era un destino y ahora es una estación de la red
    # y 4 más con la de Sevilla a Cádiz, adonde llegan los Alvia que paran en Ciudad Real: Jerez de
    # la Frontera, El Puerto de Santa María, San Fernando-Bahía Sur y Cádiz
    # y 4 más con la de València a Alicante por Xàtiva, por los regionales de Ciudad Real a
    # Alicante: Caudete, Villena, Elda-Petrer y Universidad de Alicante
    # Los once destinos restantes están en la 520 entre Brazatortas y Guareña.
    assert len(dest) == len(by_node) == 57 and not outside
    assert "almansa" in by_node
    assert by_node["alicante-terminal"]["trains"] == 2
    assert {"merida", "garrovilla-las-vegas", "montijo", "montijo-el-molino"} <= set(by_node)
    assert by_node["valencia-joaquin-sorolla"]["trains"] == 1
    assert {"zaragoza-delicias", "barcelona-sants"} <= set(by_node)
    assert {"antequera-santa-ana", "granada"} <= set(by_node)


async def test_direct_destinations_carry_each_operator(client: httpx.AsyncClient) -> None:
    body = (
        await client.get(
            "/api/nodes/madrid-puerta-de-atocha/services", params={"date": "2026-11-13"}
        )
    ).json()
    cordoba = body["destinations"][0]
    assert (cordoba["node_id"], cordoba["trains"]) == ("cordoba", 52)
    assert cordoba["operators"] == [
        {"operator_id": "renfe", "trains": 46},
        {"operator_id": "ouigo", "trains": 6},
    ]
    assert all(
        sum(o["trains"] for o in d["operators"]) == d["trains"] for d in body["destinations"]
    )
    # un nodo que no es estación no tiene paradas ni destinos
    urda = (await client.get("/api/nodes/urda/services", params={"date": "2026-11-13"})).json()
    assert urda["calls"] == [] and urda["destinations"] == []


async def test_direct_destinations_match_the_route_comparator(client: httpx.AsyncClient) -> None:
    """El comparador cuenta los trenes directos con las paradas de los dos nodos; la ficha de la
    estación, con una consulta. Tienen que dar el mismo número para cada par de la red."""
    nodes = {n["id"] for n in (await client.get("/api/network")).json()["nodes"]}
    services = {
        n: (await client.get(f"/api/nodes/{n}/services", params={"date": "2026-11-13"})).json()
        for n in sorted(nodes)
    }
    pairs = 0
    for origin, body in services.items():
        expected = {d["node_id"]: d["trains"] for d in body["destinations"] if d["node_id"]}
        counted = {
            to: _direct_trains(body["calls"], services[to]["calls"]) for to in nodes - {origin}
        }
        assert {to: n for to, n in counted.items() if n} == expected, origin
        pairs += len(expected)
    assert pairs > 300


async def test_el_grupo_respeta_el_dia_el_orden_y_las_ausencias(client: httpx.AsyncClient) -> None:
    tramo = "enlace-conxo:bif-conxo:bif-rio-sar"
    known = "0438412026-11-07"
    day = "2026-11-17"
    runs = (await client.get(f"/api/segments/{tramo}/services", params={"date": day})).json()
    other = next(p["service"]["id"] for p in runs["passes"] if p["service"]["id"] != known)
    ids = [other, "sin-coincidencia", known, other]
    for date in (day, "2026-12-10", "2026-12-11"):
        res = await client.get("/api/services", params={"date": date, "ids": ids})
        assert res.status_code == 200
        details = res.json()
        assert len(details) == 4 and details[1] is None and details[0] == details[3]
        assert "itinerary" not in details[2]
        if date == day:
            assert details[0]["id"] == other and details[0]["stops"]
            assert details[2]["id"] == known and details[2]["stops"]
        for key, batch in zip(ids, details, strict=True):
            item = await client.get(f"/api/services/{key}", params={"date": date})
            if batch is None:
                assert item.status_code == 404
            else:
                assert item.status_code == 200 and item.json() == batch
    outside = await client.get("/api/services", params={"date": "2000-01-01", "ids": ids})
    assert outside.status_code == 200 and outside.json() == [None] * 4


async def test_la_consulta_de_varios_trenes_es_acotada(client: httpx.AsyncClient) -> None:
    day = "2026-11-17"
    for params in (
        {"ids": "tren"},
        {"date": day},
        {"date": day, "ids": ""},
        {"date": day, "ids": "a" * 257},
        {"date": "2026-02-29", "ids": "tren"},
        {"date": day, "ids": ["tren"] * 21},
    ):
        assert (await client.get("/api/services", params=params)).status_code == 422
    res = await client.get("/api/services", params={"date": day, "ids": ["tren"] * 20})
    assert res.status_code == 200 and res.json() == [None] * 20


async def test_los_ave_sin_parada_en_santiago_pasan_siempre_por_la_842(
    client: httpx.AsyncClient,
) -> None:
    tramo = "enlace-conxo:bif-conxo:bif-rio-sar"
    comun = "lav-ourense-santiago:bif-a-grandeira:bif-conxo"
    service_id = "0438412026-11-07"
    for dia in ("2026-11-17", "2026-12-10", "2026-12-11"):
        params = {"date": dia}
        link = (await client.get(f"/api/segments/{tramo}/services", params=params)).json()
        esos = {p["service"]["train_number"]: p for p in link["passes"]}
        assert len(link["passes"]) == 2 and set(esos) == {"04384", "04515"}
        assert esos["04384"]["service"]["id"] == service_id
        assert "18:00" < esos["04384"]["enter"] <= esos["04384"]["exit"] < "18:52"
        assert "13:42" < esos["04515"]["enter"] <= esos["04515"]["exit"] < "14:39"
        assert all(p["kind"] == "estimado" for p in link["passes"])
        pasos = (await client.get(f"/api/segments/{comun}/services", params=params)).json()[
            "passes"
        ]
        paso = next(p for p in pasos if p["service"]["id"] == service_id)
        assert "itinerary" not in paso["service"]
        assert paso["enter"] == esos["04384"]["exit"]
        assert "por el enlace de Conxo" not in paso["basis"]


async def test_la_via_habitual_vale_en_un_sentido_y_las_excepciones_en_su_dia(
    client: httpx.AsyncClient,
) -> None:
    """Hacia León por Olloniego; hacia Oviedo, solo el 04121 el día en que Renfe lo situó allí."""
    arco = "variante-olloniego:padrun-sur:padrun-norte"
    recta = "leon-oviedo-gijon:padrun-sur:padrun-norte"

    async def pasos(tramo: str, dia: str) -> dict[str, dict[str, Any]]:
        r = await client.get(f"/api/segments/{tramo}/services", params={"date": dia})
        assert r.status_code == 200
        return {p["service"]["train_number"]: p for p in r.json()["passes"]}

    for dia, excepcion in (("2026-11-12", False), ("2026-11-14", True)):
        por_arco, por_recta = await pasos(arco, dia), await pasos(recta, dia)
        assert not set(por_arco) & set(por_recta)
        hacia_leon = {n for n, p in por_arco.items() if not p["km_increasing"]}
        assert {"04110", "04140"} <= hacia_leon
        assert all("itinerary" not in por_arco[n]["service"] for n in hacia_leon)
        assert all("Vía habitual" in por_arco[n]["basis"] for n in hacia_leon)
        assert set(por_arco) - hacia_leon == ({"04121"} if excepcion else set())
        assert ("04121" in por_recta) != excepcion
        if excepcion:
            assert por_arco["04121"]["service"]["itinerary"] == {
                "line_id": "variante-olloniego",
                "source_id": "renfe-asturias-valfiguer-20261223",
            }
    red = (await client.get("/api/network")).json()
    assert not any(line.get("observed_passes_only") for line in red["lines"])


async def test_la_exportacion_conserva_los_pasos_y_su_orden_al_leer_varios_tramos(
    imported: dict[str, Any], dsn: str
) -> None:
    from oniel.db.pool import connect
    from oniel.repo import services_repo as repo

    plasencia = "lav-plasencia-badajoz:plasencia:bif-san-esteban"
    madrid = "lav-madrid-sevilla:madrid-puerta-de-atocha:bif-los-gavilanes"
    ids = [plasencia, madrid, "sin-tramo", plasencia]
    async with connect(dsn) as conn:
        assert await repo.passes_on_segments(conn, [], dt.date(2026, 11, 20)) == {}
        for day in (dt.date(2026, 11, 20), dt.date(2026, 11, 8), dt.date(2025, 5, 8)):
            batch = await repo.passes_on_segments(conn, ids, day)
            assert list(batch) == ids[:3]
            assert batch["sin-tramo"] == []
            for key, passes in batch.items():
                assert passes == await repo.passes_on_segment(conn, key, day)
            if day == dt.date(2026, 11, 20):
                assert {p.service.operator_id for p in batch[madrid]} == {"ouigo", "renfe"}
                assert any(p.segment_pass.later_passes for p in batch[plasencia])
            if day.year == 2025:
                assert not any(batch.values())


async def test_la_inversion_en_alacant_comparte_los_dos_pasos(client: httpx.AsyncClient) -> None:
    segmento = "valencia-xativa-alicante:aguja-alicante-iberica:alicante-terminal"
    dia = "2026-11-13"
    r = await client.get(f"/api/segments/{segmento}/services", params={"date": dia})
    assert r.status_code == 200
    previstos = {
        "01460": ("14:30", "14:40"),
        "01463": ("17:39", "17:51"),
        "14123": ("09:13", "09:20"),
        "14202": ("18:41", "18:53"),
        "35604": ("09:09", "09:17"),
        "35623": ("18:45", "18:51"),
    }
    entradas = r.json()["passes"]
    con_regreso = [p for p in entradas if p.get("later_passes")]
    assert sorted(p["service"]["train_number"] for p in con_regreso) == sorted(previstos)
    assert sum(p["service"]["train_number"] in previstos for p in entradas) == 6
    for paso in con_regreso:
        (salida,) = paso["later_passes"]
        numero = paso["service"]["train_number"]
        assert (paso["km_increasing"], salida["km_increasing"]) == (True, False)
        assert (paso["exit"], salida["enter"]) == previstos[numero]
        assert paso["direction_label"] != salida["direction_label"]
    for inicio, fin, esperado in [
        ("14:28", "14:30", "afectado_estimado"),
        ("14:30", "14:40", "no_afectado"),
        ("14:40", "14:42", "afectado_estimado"),
        ("00:00", "23:59", "afectado_estimado"),
    ]:
        cierre = await client.post(
            "/api/simulations/closure",
            json={"segment_id": segmento, "date": dia, "start": inicio, "end": fin},
        )
        assert cierre.status_code == 200
        (tren,) = [t for t in cierre.json()["items"] if t["service"]["train_number"] == "01460"]
        assert tren["status"] == esperado


async def test_inversion_entre_dos_lineas_en_miranda(client: httpx.AsyncClient) -> None:
    segment = "burgos-miranda-vitoria:aguja-haro-miranda:miranda-de-ebro"
    day = "2026-11-20"
    r = await client.get(f"/api/segments/{segment}/services", params={"date": day})
    assert r.status_code == 200
    data = r.json()
    passes = {p["service"]["train_number"]: p for p in data["passes"]}
    assert len(passes) == len(data["passes"]) == sum(data["counts"].values())
    assert {k for k, p in passes.items() if p.get("later_passes")} == {"04687", "04786"}
    for number, before, arrival, departure, after in [
        ("04687", "11:32", "11:35", "11:42", "11:45"),
        ("04786", "17:14", "17:18", "17:24", "17:27"),
    ]:
        first = passes[number]
        (later,) = first["later_passes"]
        assert first["kind"] == later["kind"] == "estimado"
        assert (first["exit"], first["km_increasing"]) == (arrival, True)
        assert (later["enter"], later["km_increasing"]) == (departure, False)
        assert later["direction_label"] != first["direction_label"]
        for start, end, status, interval in [
            (before, arrival, "afectado_estimado", first),
            (arrival, departure, "no_afectado", first),
            (departure, after, "afectado_estimado", later),
            ("00:00", "23:59", "afectado_estimado", first),
        ]:
            answer = await client.post(
                "/api/simulations/closure",
                json={"segment_id": segment, "date": day, "start": start, "end": end},
            )
            assert answer.status_code == 200
            (chosen,) = [
                t for t in answer.json()["items"] if t["service"]["train_number"] == number
            ]
            assert chosen["status"] == status
            assert chosen["enter"] == interval["enter"]
            assert chosen["direction_label"] == interval["direction_label"]


async def test_dos_pasadas_separadas_en_plasencia(client: httpx.AsyncClient) -> None:
    """La vuelta ocupa otra franja. El tren solo suma uno aunque coincidan ambas."""
    segment = "lav-plasencia-badajoz:plasencia:bif-san-esteban"
    day = "2026-11-20"
    r = await client.get(f"/api/segments/{segment}/services", params={"date": day})
    assert r.status_code == 200
    data = r.json()
    assert len(data["passes"]) == sum(data["counts"].values())
    (first,) = [p for p in data["passes"] if p["service"]["train_number"] == "17018"]
    (later,) = first["later_passes"]
    assert (first["enter"], first["exit"], first["km_increasing"]) == ("22:36", "22:43", False)
    assert (later["enter"], later["exit"], later["km_increasing"]) == ("22:46", "22:50", True)
    assert later["direction_label"] != first["direction_label"]
    for start, end, status, interval in [
        ("22:30", "22:43", "afectado_estimado", first),
        ("22:43", "22:46", "no_afectado", first),
        ("22:46", "22:55", "afectado_estimado", later),
        ("22:30", "22:55", "afectado_estimado", first),
    ]:
        answer = await client.post(
            "/api/simulations/closure",
            json={"segment_id": segment, "date": day, "start": start, "end": end},
        )
        assert answer.status_code == 200
        items = answer.json()["items"]
        assert len(items) == len(data["passes"])
        (chosen,) = [i for i in items if i["service"]["train_number"] == "17018"]
        assert chosen["status"] == status
        assert chosen["enter"] == interval["enter"]
        assert chosen["direction_label"] == interval["direction_label"]
        assert "Paso 2." in chosen["explanation"]


async def test_segment_services_on_a_weekday(client: httpx.AsyncClient) -> None:
    r = await client.get(
        "/api/segments/lav-madrid-sevilla:ciudad-real:puertollano/services",
        params={"date": "2026-11-13"},
    )
    assert r.status_code == 200
    body = r.json()
    numbers = {p["service"]["train_number"]: p for p in body["passes"]}
    assert numbers["02070"]["kind"] == "publicado"
    assert numbers["02070"]["enter"] == "07:55" and numbers["02070"]["exit"] == "08:09"


async def test_diverted_trains_run_along_manzanares_ciudad_real(client: httpx.AsyncClient) -> None:
    """«Trenes que lo recorren» de un tramo nuevo: los MD con paso publicado y los Intercity y
    Alvia desviados con paso estimado, explicado con kilómetros por las líneas."""
    r = await client.get(
        f"/api/segments/{MZCR}:daimiel:almagro/services", params={"date": "2026-11-13"}
    )
    assert r.status_code == 200
    body = r.json()
    assert body["segment"]["tracks"] == 1
    passes = {p["service"]["train_number"]: p for p in body["passes"]}
    products = {p["service"]["product"] for p in body["passes"]}
    assert products == {"Media Distancia", "Intercity"}
    assert body["counts"]["indeterminado"] == 0 and body["counts"]["publicado"] > 0
    intercity = passes["10270"]
    assert intercity["kind"] == "estimado"
    assert intercity["enter"] == "08:09" and intercity["exit"] == "08:22"
    assert "entra en esta línea por Manzanares" in intercity["basis"]
    assert "196 km por esa línea hasta Madrid-Puerta de Atocha" in intercity["basis"]
    assert not any("línea recta" in p["basis"] for p in body["passes"])
    # Los billetes con destino Algeciras omiten la parada real en Ciudad Real.
    # Solo cuentan los Intercity, que sí la efectúan.
    assert {"09366", "09331"}.isdisjoint(passes)
    assert {"10182", "11393"} <= passes.keys()
    assert passes["10182"]["kind"] == "estimado"
    assert passes["10182"]["enter"] == intercity["enter"]
    # y siguen en la convencional hasta Manzanares, ya sin línea recta
    r = await client.get(
        f"/api/segments/{CONV}:cinco-casas:manzanares/services", params={"date": "2026-11-13"}
    )
    conv = {p["service"]["train_number"]: p for p in r.json()["passes"]}
    assert "64 km por esa línea hasta Ciudad Real" in conv["10270"]["basis"]
    assert "línea recta" not in conv["10270"]["basis"]


async def test_closure_between_manzanares_and_ciudad_real_affects_the_diverted_trains(
    client: httpx.AsyncClient,
) -> None:
    """El Intercity 10270 pasa por Almagro – Ciudad Real de 8:22 (estimado) a 8:35 (publicado):
    un cierre de 8:00 a 9:00 lo afecta, junto con los MD de esa hora."""
    r = await client.post(
        "/api/simulations/closure",
        json={
            "segment_id": f"{MZCR}:almagro:ciudad-real",
            "date": "2026-11-13",
            "start": "08:00",
            "end": "09:00",
        },
    )
    assert r.status_code == 200
    res = r.json()
    items = {i["service"]["train_number"]: i for i in res["items"]}
    assert items["10270"]["status"] == "afectado_estimado"
    assert items["10270"]["enter"] == "08:22" and items["10270"]["exit"] == "08:35"
    affected = [i for i in res["items"] if i["status"].startswith("afectado")]
    assert {"Intercity", "Media Distancia"} <= {i["service"]["product"] for i in affected}
    assert any(i["status"] == "afectado_publicado" for i in affected)
    assert sum(res["counts"].values()) == len(res["items"])
    # Ni Córdoba ni Atocha permiten pasar sin cambiador de la convencional a la 010.
    by_cuenca, granada, by_pio, *resto = res["alternatives"]
    assert [a["length_km"] for a in res["alternatives"]] == [
        602.9,
        689.5,
        764.6,
        841.8,
        873.9,
        874.6,
        891.5,
        924.1,
        1020.2,
        1133.7,
        1134.4,
    ]
    assert all(a["line_ids"] != [CONV, LAV] for a in res["alternatives"])
    assert res["omitted_alternatives"] == 13804346
    for option in res["alternatives"]:
        assert (option["from_node_id"], option["to_node_id"]) == ("manzanares", "ciudad-real")
        assert option["closed_line_length_km"] == 64.4
    assert "Granada" in granada["note"]
    assert "merida-zafra-los-rosales" in resto[3]["line_ids"]
    assert by_cuenca["length_km"] == 602.9
    assert by_pio["length_km"] == 764.6


async def test_el_calculo_de_rodeos_deja_libre_el_hilo_de_la_api(
    client: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    from oniel.sim import service
    from oniel.sim.closure import alternatives

    origin = threading.get_ident()
    workers: list[int] = []

    def observe(*args: Any, **kwargs: Any) -> Any:
        workers.append(threading.get_ident())
        return alternatives(*args, **kwargs)

    monkeypatch.setattr(service, "alternatives", observe)
    response = await client.post(
        "/api/simulations/closure",
        json={
            "segment_id": "miraflores-tardienta-lleida:tardienta:granen",
            "date": "2026-11-13",
            "start": "06:30",
            "end": "07:30",
        },
    )
    assert response.status_code == 200
    assert len(workers) == 1 and workers[0] != origin
    assert response.json()["alternatives"]


async def test_closure_hand_case(client: httpx.AsyncClient) -> None:
    """AVE 02070 el 13/11/2026 en Villanueva–Adamuz con cierre de 8:00 a 9:00: afectado (estimado)."""
    r = await client.post(
        "/api/simulations/closure",
        json={
            "segment_id": "lav-madrid-sevilla:villanueva-de-cordoba:adamuz",
            "date": "2026-11-13",
            "start": "08:00",
            "end": "09:00",
        },
    )
    assert r.status_code == 200
    res = r.json()
    item = next(i for i in res["items"] if i["service"]["train_number"] == "02070")
    assert item["status"] == "afectado_estimado"
    assert item["enter"] == "08:34" and item["exit"] == "08:44"
    assert res["counts"]["afectado_publicado"] + res["counts"]["afectado_estimado"] >= 1
    assert sum(res["counts"].values()) == len(res["items"])
    # la línea convencional une Madrid y Córdoba a ambos lados del tramo cerrado
    # y, más ceñido al tramo, el rodeo de Ciudad Real a Córdoba por Manzanares (dos líneas)
    alt = [a for a in res["alternatives"] if len(a["legs"]) == 1]
    lines = [a["line_ids"] for a in res["alternatives"]]
    assert lines[:2] == [[MZCR, CONV], [CONV]]
    assert all(
        x[-2:] == ["cordoba-sevilla-convencional", "sevilla-huelva"]
        for x in (lines[2], *lines[5:8])
    )
    assert all(x[-2:] == ["zafra-huelva", "sevilla-huelva"] for x in (lines[4], *lines[10:]))
    for i, a in enumerate(res["alternatives"]):
        assert (SAN_JERONIMO in a["segment_ids"]) == (i in (3, 8, 9))
    assert [a["length_km"] for a in res["alternatives"]] == [
        309.0,
        440.7,
        478.3,
        601.6,
        607.0,
        638.1,
        638.8,
        688.3,
        761.5,
        762.2,
        766.9,
        767.6,
    ]
    # los dos que bajan por Moreda y Granada hasta la bifurcación de Málaga (566,6 y 698,3 km)
    # se apartan de los anteriores en Linares-Baeza y recorren más del doble: no se listan. Tampoco
    # los dos que salen de la bifurcación de Torrejón de Velasco por Cuenca y Albacete y vuelven
    # por Alcázar de San Juan (709,4 y 967,0 km)
    # Incluye los rodeos por Barcelona, por Valls y Reus, por Xàtiva o por Perales del Río.
    assert res["omitted_alternatives"] == 189158
    assert [a["line_id"] for a in alt] == [CONV]
    assert alt[0]["from_node_id"] == "madrid-puerta-de-atocha" and alt[0]["to_node_id"] == "cordoba"
    assert alt[0]["length_km"] > alt[0]["closed_line_length_km"]
    assert alt[0]["single_track_km"] > 100
    assert "Alcázar de San Juan" in alt[0]["via"]
    assert any("alternativo" in c for c in res["caveats"])


async def test_closure_on_the_conventional_line_points_back_to_high_speed(
    client: httpx.AsyncClient,
) -> None:
    r = await client.post(
        "/api/simulations/closure",
        json={
            "segment_id": f"{CONV}:venta-de-cardenas:vilches",
            "date": "2026-11-13",
            "start": "07:00",
            "end": "10:00",
        },
    )
    assert r.status_code == 200
    res = r.json()
    assert res["segment"]["tracks"] == 1
    assert {i["service"]["product"] for i in res["items"]} <= {
        "Media Distancia",
        "Alvia",
        "Regional Exprés",
    }
    # Cambiar de ancho en Ciudad Real no da un atajo hacia Córdoba.
    [via] = res["alternatives"]
    assert via["line_ids"] == [LAV]
    assert via["length_km"] == 343.7 < via["closed_line_length_km"]


async def test_cerrar_las_salidas_de_lora_y_huelva_agota_los_desvios_a_sevilla(
    client: httpx.AsyncClient,
) -> None:
    r = await client.post(
        "/api/simulations/closure",
        json={
            "segment_id": "lav-madrid-sevilla:bif-malaga:majarabique",
            "date": "2026-11-13",
            "start": "08:00",
            "end": "09:00",
        },
    )
    assert r.status_code == 200
    rutas = r.json()["alternatives"]
    assert [a["length_km"] for a in rutas] == [
        129.3,
        478.3,
        638.1,
        638.8,
        688.3,
        761.5,
        762.2,
        766.9,
        767.6,
        811.6,
        817.0,
    ]
    assert r.json()["omitted_alternatives"] == 20
    assert all("cordoba-sevilla-convencional" in a["line_ids"] for a in rutas[:5])
    assert all("zafra-huelva" in a["line_ids"] for a in rutas[5:])
    r = await client.post(
        "/api/simulations/closure",
        json={
            "segment_id": "lav-madrid-sevilla:bif-malaga:majarabique",
            "date": "2026-11-13",
            "start": "08:00",
            "end": "09:00",
            "scenario": (
                "c~zafra-huelva:bif-zafra:fregenal-de-la-sierra;"
                "c~cordoba-sevilla-convencional:aguja-los-rosales:majarabique-estacion;"
                "c~cordoba-sevilla-convencional:lora-del-rio:rosales-400"
            ),
        },
    )
    assert r.status_code == 200
    assert r.json()["alternatives"] == []


async def test_closure_between_urda_and_ciudad_real_finds_the_detour_through_manzanares(
    client: httpx.AsyncClient,
) -> None:
    """El desvío de los Intercity y Alvia tras Urda: 260,5 km por dos líneas frente a 170,8 km."""
    r = await client.post(
        "/api/simulations/closure",
        json={
            "segment_id": f"{LAV}:urda:ciudad-real",
            "date": "2026-11-13",
            "start": "08:00",
            "end": "09:00",
        },
    )
    assert r.status_code == 200
    (
        detour,
        whole_line,
        rosales,
        plasencia,
        montijo,
        *por_san_jeronimo,
        directa,
        monfrague,
        montijo_san_jeronimo,
        las_tres,
    ) = r.json()["alternatives"]
    por_san_jeronimo.append(montijo_san_jeronimo)
    assert [a["length_km"] for a in por_san_jeronimo] == [761.5, 762.2, 811.6]
    assert all(SAN_JERONIMO in a["segment_ids"] for a in por_san_jeronimo)
    assert [a["length_km"] for a in (montijo, las_tres)] == [688.3, 817.0]
    assert [rosales["length_km"], plasencia["length_km"]] == [638.1, 638.8]
    assert [directa["length_km"], monfrague["length_km"]] == [766.9, 767.6]
    # la vuelta por Granada hasta la bifurcación de Málaga (698,3 km) no se lista, ni las tres
    # que salen de la bifurcación de Torrejón de Velasco por Cuenca y Albacete
    # con las de Barcelona (Vilanova o Vilafranca) y las que pasan por Xàtiva o por Perales del Río
    assert r.json()["omitted_alternatives"] == 283732
    assert detour["line_ids"] == [CONV, MZCR]
    assert (detour["from_node_id"], detour["to_node_id"]) == (
        "madrid-puerta-de-atocha",
        "ciudad-real",
    )
    assert (detour["length_km"], detour["closed_line_length_km"]) == (260.5, 170.9)
    assert detour["single_track_km"] == 64.4 and detour["time_min"] == 107
    assert "hasta Manzanares y por la línea convencional Manzanares – Ciudad Real" in detour["note"]
    # ese rodeo queda al norte del corte por obras de la convencional: sin interrupciones
    assert detour["interruptions"] == []
    assert whole_line["line_ids"] == [CONV] and whole_line["to_node_id"] == "cordoba"
    assert [i["id"] for i in whole_line["interruptions"]] == [WORKS_CUT]


async def test_closure_with_a_scenario_adds_its_other_changes(client: httpx.AsyncClient) -> None:
    """Con Daimiel – Almagro cerrado además, el rodeo por Manzanares desaparece."""
    body = {
        "segment_id": f"{LAV}:urda:ciudad-real",
        "date": "2026-11-13",
        "start": "08:00",
        "end": "09:00",
        "scenario": f"c~{MZCR}:daimiel:almagro",
    }
    r = await client.post("/api/simulations/closure", json=body)
    assert r.status_code == 200
    (
        convencional,
        rosales,
        plasencia,
        cabeza,
        montijo,
        *por_san_jeronimo,
        directa,
        monfrague,
        montijo_san_jeronimo,
        las_tres,
    ) = r.json()["alternatives"]
    por_san_jeronimo.append(montijo_san_jeronimo)
    assert [a["length_km"] for a in por_san_jeronimo] == [761.5, 762.2, 811.6]
    assert [a["length_km"] for a in (montijo, las_tres)] == [688.3, 817.0]
    assert cabeza["length_km"] == 655.5
    assert "ciudad-real-puertollano-merida" in cabeza["line_ids"]
    assert [rosales["length_km"], plasencia["length_km"]] == [638.1, 638.8]
    assert convencional["line_ids"] == [CONV]
    assert [directa["length_km"], monfrague["length_km"]] == [766.9, 767.6]
    # Incluye los rodeos por Barcelona, por Valls y Reus, por Xàtiva o por Perales del Río.
    assert r.json()["omitted_alternatives"] == 189163
    r = await client.post("/api/simulations/closure", json={**body, "scenario": "c~no:existe"})
    assert r.status_code == 422 and "Escenario no válido" in r.json()["detail"]


async def test_routes_between_madrid_and_ciudad_real(client: httpx.AsyncClient) -> None:
    r = await client.get(
        "/api/routes", params={"from": "madrid-puerta-de-atocha", "to": "ciudad-real"}
    )
    assert r.status_code == 200
    body = r.json()
    assert body["scenario_code"] == ""
    assert (body["max_changes"], body["max_ratio"]) == (None, 2)
    # Los andenes de la 400 en Córdoba no dan acceso a la 010.
    assert [route["line_ids"] for route in body["routes"]] == [[LAV], [CONV, MZCR]]
    assert [route["length_km"] for route in body["routes"]] == [170.9, 260.5]
    wide = {"from": "madrid-puerta-de-atocha", "to": "ciudad-real"}
    # Con un tope de 4 entra, en cambio, el que va por Cuenca hasta Albacete y vuelve por Alcázar
    # de San Juan (558,2 km): se aparta del más corto en Torrejón de Velasco y recorre 530,1 km
    # para lo que aquel hace en 142,8 km, 3,7 veces.
    r = await client.get("/api/routes", params={**wide, "max_ratio": "4"})
    assert [route["length_km"] for route in r.json()["routes"]] == [
        170.9,
        260.5,
        558.2,
        677.8,
        678.5,
    ]
    r = await client.get("/api/routes", params={**wide, "max_ratio": "7"})
    assert [route["length_km"] for route in r.json()["routes"]] == [
        170.9,
        260.5,
        558.2,
        677.8,
        678.5,
        694.9,
        847.0,
        # Tres recorridos por la 516 y Los Rosales antes de pasar por Huelva.
        937.6,
        938.3,
        954.6,
        1028.7,
        1029.4,
    ]
    # La llegada por Xàtiva no se puede encadenar con la salida en ancho
    # estándar hacia Albacete. En Alicante son grupos de vías separados.
    assert not any(
        {"valencia-xativa-alicante", "lav-albacete-alicante"} <= set(ruta["line_ids"])
        for ruta in r.json()["routes"]
    )
    # Los dos anchos no se comunican en Santa Justa. Se cambia de ancho en
    # Majarabique, tras invertir en la 400 o al llegar de Huelva por San Jerónimo.
    for index in range(7, 12):
        assert "cambiador-majarabique" in r.json()["routes"][index]["node_ids"]
    for index in (7, 8):
        assert r.json()["routes"][index]["reverse_node_ids"] == ["sevilla-santa-justa"]
    for index in (10, 11):
        assert r.json()["routes"][index]["reverse_node_ids"] == [
            "montijo",
            "sevilla-santa-justa",
            "benacazon",
        ]
    assert r.json()["routes"][5]["reverse_node_ids"] == ["plasencia"]
    assert r.json()["routes"][9]["reverse_node_ids"] == ["plasencia", "sevilla-santa-justa"]
    # Para pasar de la alta velocidad al acceso de la estación del Nord se invierte dos veces.
    assert r.json()["routes"][6]["reverse_node_ids"] == [
        "valencia-joaquin-sorolla",
        "valencia-la-font-de-sant-lluis",
    ]
    # Sin el sur de Extremadura se vuelve a ver el desvío por Teruel en los doce primeros.
    sin_sur = (
        "c~ciudad-real-puertollano-merida:puertollano:acceso-refineria-puertollano;"
        "c~zafra-huelva:bif-zafra:fregenal-de-la-sierra;"
        "c~cordoba-sevilla-convencional:aguja-los-rosales:majarabique-estacion;"
        "c~cordoba-sevilla-convencional:lora-del-rio:rosales-400"
    )
    r = await client.get("/api/routes", params={**wide, "max_ratio": "7", "scenario": sin_sur})
    # Por Teruel hay dos caminos. Cambiar de ancho en Plasencia de Jalón
    # adelanta la incorporación a la convencional respecto a Delicias.
    teruel, jalon = r.json()["routes"][-2:]
    assert teruel["length_km"] == 1118.4
    assert jalon["length_km"] == 1120.5
    assert "cambiador-zaragoza-delicias" in teruel["node_ids"]
    assert "cambiador-plasencia-de-jalon" not in teruel["node_ids"]
    assert "cambiador-plasencia-de-jalon" in jalon["node_ids"]
    assert "cambiador-zaragoza-delicias" not in jalon["node_ids"]
    for ruta in (teruel, jalon):
        assert "teruel" in ruta["node_ids"]
        assert ruta["reverse_node_ids"] == ["zaragoza-delicias", "sagunt"]
    assert body["routes"][0]["time_min"] == 40
    assert "velocidad habitual" in body["method"]
    assert all(route["interruptions"] == [] for route in body["routes"])


async def test_routes_with_a_scenario_and_the_interruptions_of_a_day(
    client: httpx.AsyncClient,
) -> None:
    params = {
        "from": "madrid-puerta-de-atocha",
        "to": "cordoba",
        "scenario": f"c~{LAV}:urda:ciudad-real",
        "date": CHECKED,
        "max_changes": "2",
    }
    r = await client.get("/api/routes", params=params)
    assert r.status_code == 200
    body = r.json()
    assert body["scenario"]["closures"] == [f"{LAV}:urda:ciudad-real"]
    assert body["scenario_code"] == f"c~{LAV}:urda:ciudad-real"
    # Sin Urda – Ciudad Real queda la convencional entera por Manzanares.
    assert [route["line_ids"] for route in body["routes"]] == [[CONV]]
    assert [[i["id"] for i in route["interruptions"]] for route in body["routes"]] == [
        [WORKS_CUT],
    ]
    # las interrupciones vigentes como cierres del escenario: ese día no queda ningún recorrido
    r = await client.get("/api/routes", params={**params, "avoid_interruptions": "true"})
    assert r.json()["routes"] == []
    assert len(r.json()["scenario"]["closures"]) > 1
    # el mismo escenario como JSON
    as_json = json.dumps({"closures": [f"{LAV}:urda:ciudad-real"]})
    r = await client.get("/api/routes", params={**params, "scenario": as_json})
    assert [route["line_ids"] for route in r.json()["routes"]] == [[CONV]]


async def test_routes_reject_unknown_nodes_and_unreadable_scenarios(
    client: httpx.AsyncClient,
) -> None:
    r = await client.get("/api/routes", params={"from": "atlantida", "to": "cordoba"})
    assert r.status_code == 404
    ok = {"from": "madrid-puerta-de-atocha", "to": "cordoba"}
    for scenario in ("x~nada", "c~no:existe:aqui", '{"closures": 3}'):
        r = await client.get("/api/routes", params={**ok, "scenario": scenario})
        assert r.status_code == 422 and "Escenario no válido" in r.json()["detail"]


async def test_unknown_segment_is_404(client: httpx.AsyncClient) -> None:
    r = await client.post(
        "/api/simulations/closure",
        json={"segment_id": "nada", "date": "2026-11-13", "start": "08:00", "end": "09:00"},
    )
    assert r.status_code == 404


async def test_history_gives_one_point_per_dataset_on_its_own_reference_day(
    client: httpx.AsyncClient,
) -> None:
    """Con un fichero por operador hay un punto por conjunto, cada uno con sus trenes."""
    segment_id = f"{LAV}:ciudad-real:puertollano"
    body = (await client.get(f"/api/segments/{segment_id}/history")).json()
    assert body["id"] == segment_id
    renfe, ouigo = body["points"]
    assert renfe == {
        "dataset_id": "renfe-gtfs-av-ld-md-2026-11-08",
        "source_id": "renfe-gtfs-av-ld-md",
        "operator_id": "renfe",
        "retrieved_on": "2026-11-08",
        "date": "2026-11-13",
        "trains": 110,
        "products": [
            {"product": "AVE", "trains": 66},
            {"product": "Intercity", "trains": 22},
            {"product": "Alvia", "trains": 12},
            {"product": "AVLO", "trains": 10},
        ],
        # con un solo fichero de la fuente no hay anterior con el que comparar
        "change": None,
    }
    # el fichero de Ouigo empieza en junio: su día de referencia es otro, y se cuenta en él
    assert (ouigo["dataset_id"], ouigo["operator_id"]) == (OUIGO_DATASET_ID, "ouigo")
    assert (ouigo["retrieved_on"], ouigo["date"]) == ("2026-11-12", "2026-07-17")
    assert ouigo["trains"] == 14 and ouigo["products"] == [{"product": "Ouigo", "trains": 14}]
    assert ouigo["change"] is None
    # cada punto cuenta los mismos trenes que la ficha del tramo ese día
    for point in body["points"]:
        services = (
            await client.get(f"/api/segments/{segment_id}/services", params={"date": point["date"]})
        ).json()
        mine = [
            p for p in services["passes"] if p["service"]["operator_id"] == point["operator_id"]
        ]
        assert len(mine) == point["trains"]

    node = (await client.get("/api/nodes/ciudad-real/history")).json()
    assert node["id"] == "ciudad-real"
    # 62 y los 2 Regional Exprés de Ciudad Real a Badajoz, uno por sentido, que no recorrían
    # ninguna línea cargada hasta que entraron las de Extremadura
    assert [(p["operator_id"], p["date"], p["trains"]) for p in node["points"]] == [
        ("renfe", "2026-11-13", 62 + 2),
        ("ouigo", "2026-07-17", 0),  # Ouigo no para en Ciudad Real: cero, que también es un dato
    ]
    assert node["points"][0]["products"][:2] == [
        {"product": "Intercity", "trains": 20},
        {"product": "AVE", "trains": 18},
    ]
    assert node["points"][1]["products"] == []
    # y los mismos que «Trenes que paran aquí»
    calls = (await client.get("/api/nodes/ciudad-real/services")).json()["calls"]
    assert len(calls) == 62 + 2
    madrid = (await client.get("/api/nodes/madrid-puerta-de-atocha/history")).json()["points"]
    calls = (await client.get("/api/nodes/madrid-puerta-de-atocha/services")).json()["calls"]
    assert madrid[0]["trains"] == sum(c["operator_id"] == "renfe" for c in calls)
    # un apeadero sin trenes tiene sus puntos, a cero
    urda = (await client.get("/api/nodes/urda/history")).json()["points"]
    assert [p["trains"] for p in urda] == [0, 0]

    assert (await client.get("/api/nodes/no-existe/history")).status_code == 404
    assert (await client.get("/api/segments/no-existe/history")).status_code == 404


@pytest_asyncio.fixture(loop_scope="module", scope="module")
async def snapshot(
    client: httpx.AsyncClient, dsn: str, tmp_path_factory: pytest.TempPathFactory
) -> tuple[Path, dict[str, Any]]:
    """La instantánea exportada una sola vez para las pruebas que la leen: carpeta y resumen."""
    from oniel.db.pool import connect
    from oniel.export.snapshot import export_snapshot

    out = tmp_path_factory.mktemp("instantanea")
    async with connect(dsn) as conn:
        return out, await export_snapshot(conn, out)


async def test_los_nodos_compartidos_tienen_la_misma_ficha_en_la_instantanea_y_en_la_api(
    client: httpx.AsyncClient, snapshot: tuple[Path, dict[str, Any]]
) -> None:
    carpeta, _ = snapshot
    indice = json.loads((carpeta / "index.json").read_text(encoding="utf-8"))
    apariciones = Counter(n["id"] for n in indice["nodes"])
    compartidos = [identificador for identificador, veces in apariciones.items() if veces > 1]
    assert "ciudad-real" in compartidos
    for identificador in compartidos:
        ruta = carpeta / "nodes" / f"{identificador}.json"
        ficha = json.loads(ruta.read_text(encoding="utf-8"))
        respuesta = await client.get(f"/api/nodes/{identificador}")
        respuesta.raise_for_status()
        assert ficha["node"] == respuesta.json(), identificador


async def test_consultas_agrupadas_conservan_cada_ficha(
    client: httpx.AsyncClient, dsn: str
) -> None:
    """Trenes compartidos, una estación sin servicio y los dos sentidos del recorrido."""
    from oniel.db.pool import connect
    from oniel.repo import services_repo as repo

    dia = dt.date(2026, 11, 13)
    estaciones = ["ciudad-real", "urda", "puertollano", "cordoba"]
    tramos = [f"{LAV}:ciudad-real:puertollano", f"{CONV}:andujar:villa-del-rio"]
    async with connect(dsn) as conn:
        horarios = await repo.calls_at_nodes(conn, estaciones, dia)
        destinos = await repo.destinations_from_nodes(conn, estaciones, dia)
        historicos = await repo.node_histories(conn, estaciones)
        pasos = await repo.segment_histories(conn, tramos)
        assert horarios["ciudad-real"] and destinos["puertollano"]
        assert horarios["urda"] == [] and destinos["urda"] == []
        assert [p.trains for p in historicos["urda"]] == [0, 0]
        for estacion in estaciones:
            assert horarios[estacion] == await repo.calls_at_node(conn, estacion, dia)
            assert destinos[estacion] == await repo.destinations_from_node(conn, estacion, dia)
            assert historicos[estacion] == await repo.node_history(conn, estacion)
        for tramo in tramos:
            assert pasos[tramo] == await repo.segment_history(conn, tramo)
        assert await repo.node_histories(conn, []) == {}
        assert await repo.destinations_from_nodes(conn, [], dia) == {}


async def test_snapshot_history_matches_the_api(
    client: httpx.AsyncClient, snapshot: tuple[Path, dict[str, Any]]
) -> None:
    """`historico/` lleva, por nodo y por tramo, lo mismo que responde `/history`."""
    from oniel.export.snapshot import safe_name

    tmp_path, _ = snapshot
    network = (await client.get("/api/network")).json()
    node_ids = {n["id"] for n in network["nodes"]}
    segment_ids = {s["id"] for s in network["segments"]}
    assert {p.stem for p in (tmp_path / "historico" / "nodes").iterdir()} == node_ids
    assert {p.stem for p in (tmp_path / "historico" / "segments").iterdir()} == {
        safe_name(s) for s in segment_ids
    }
    for kind, entity_id in [
        ("nodes", "ciudad-real"),
        ("nodes", "cordoba"),
        ("segments", f"{LAV}:ciudad-real:puertollano"),
        ("segments", f"{CONV}:andujar:villa-del-rio"),
    ]:
        exported = json.loads(
            (tmp_path / "historico" / kind / f"{safe_name(entity_id)}.json").read_text("utf-8")
        )
        assert exported == (await client.get(f"/api/{kind}/{entity_id}/history")).json()
        assert exported["points"], entity_id
    # el recuento compacto por conjunto, que lee el resumen del refresco, sigue en su sitio
    counts = json.loads(
        (tmp_path / "historico" / OUIGO_DATASET_ID / "segment-counts.json").read_text("utf-8")
    )
    assert counts["date"] == "2026-07-17"


async def test_every_segment_lists_each_train_once_and_all_its_counts_agree(
    snapshot: tuple[Path, dict[str, Any]],
) -> None:
    """En cada tramo de la instantánea la lista lleva cada tren una vez y tantos como las cifras.

    Un tren es del día en que sale: el de la víspera que roza la medianoche no se repite en la
    lista. La cifra del título (los renglones), la del esquema (``counts`` de la línea), la de
    «Tramos sin otro camino» (``alternatives.json``) y la del histórico salen de la misma regla.
    """
    from oniel.export.snapshot import safe_name

    tmp_path, result = snapshot
    day = result["date"]

    def read(path: str) -> Any:
        return json.loads((tmp_path / path).read_text("utf-8"))

    scheme: dict[str, int] = {}
    for line_id in result["lines"]:
        scheme |= read(f"lines/{safe_name(line_id)}.json")["counts"]
    alternatives = {s["segment_id"]: s for s in read("alternatives.json")["segments"]}
    files = sorted((tmp_path / "segments").iterdir())
    assert len(files) == result["segments"] == len(scheme)
    assert set(scheme) - set(alternatives) == set(STATION_CLOSURES)
    midnight = 0
    for file in files:
        body = json.loads(file.read_text("utf-8"))
        segment_id = body["segment"]["id"]
        if segment_id in STATION_CLOSURES:
            assert body["passes"] == []
            assert sum(body["counts"].values()) == scheme[segment_id]
            assert body["segment"]["station_closure"] == STATION_CLOSURES[segment_id].model_dump(
                mode="json"
            )
            continue
        ids = [p["service"]["id"] for p in body["passes"]]
        assert len(ids) == len(set(ids)), segment_id
        assert sum(body["counts"].values()) == len(ids), segment_id
        assert scheme[segment_id] == len(ids), segment_id
        assert alternatives[segment_id]["trains"] == len(ids), segment_id
        by_operator = Counter(p["service"]["operator_id"] for p in body["passes"])
        assert alternatives[segment_id]["by_operator"] == dict(by_operator), segment_id
        history = read(f"historico/segments/{file.name}")["points"]
        for point in history:
            if point["date"] == day:
                assert point["trains"] == by_operator[point["operator_id"]], segment_id
        midnight += any(p["exit"] and "(+1)" in p["exit"] for p in body["passes"])
    # la comprobación pasa por tramos con trenes que terminan pasada la medianoche
    assert midnight > 0


async def test_a_train_of_the_day_before_only_enters_a_closure_that_reaches_it(
    client: httpx.AsyncClient,
) -> None:
    """El AVE 02210 entra en Bifurcación Málaga – Majarabique a las 23:09 y sale a las 23:53 ± 8 min.

    El de la víspera no es un tren del día: no está en la ficha del tramo, y en la simulación solo
    aparece cuando la franja del cierre lo alcanza, rotulado como salido el día anterior.
    """
    segment_id = f"{LAV}:bif-malaga:majarabique"
    services = (
        await client.get(f"/api/segments/{segment_id}/services", params={"date": "2026-11-13"})
    ).json()
    assert [p["service"]["train_number"] for p in services["passes"]].count("02210") == 1
    closure = {"segment_id": segment_id, "date": "2026-11-13"}
    by_day = (
        await client.post(
            "/api/simulations/closure", json={**closure, "start": "10:00", "end": "12:00"}
        )
    ).json()
    assert len(by_day["items"]) == len(services["passes"])
    assert not any(i["from_previous_day"] for i in by_day["items"])
    at_midnight = (
        await client.post(
            "/api/simulations/closure", json={**closure, "start": "00:00", "end": "01:00"}
        )
    ).json()
    previous = [i for i in at_midnight["items"] if i["from_previous_day"]]
    assert [(i["service"]["train_number"], i["status"]) for i in previous] == [
        ("02210", "indeterminado")
    ]
    assert len(at_midnight["items"]) == len(services["passes"]) + 1
    assert sum(at_midnight["counts"].values()) == len(at_midnight["items"])


async def test_lines_endpoints_serve_the_network_in_parts(client: httpx.AsyncClient) -> None:
    network = (await client.get("/api/network")).json()
    index = (await client.get("/api/lines")).json()
    assert index["lines"] == network["lines"]
    assert index["connections"] == network["connections"]
    assert index["connection_features"] == network["connection_features"]
    assert index["interruptions"] == network["interruptions"]
    assert index["annotations"] == [
        {k: v for k, v in a.items() if a["kind"] != "proyecto" or v is not None}
        for a in network["annotations"]
    ]
    assert any(a["kind"] == "proyecto" and "schedule_note" not in a for a in index["annotations"])
    # Los dos datos opcionales solo se omiten si valen null. El PK cero es un dato.
    expected_nodes = [
        {
            **{k: v for k, v in n.items() if k not in ("description", "details")},
            **{k: n["details"][k] for k in ("track_groups", "reversal_pairs") if k in n["details"]},
        }
        for n in network["nodes"]
    ]
    assert index["nodes"] == [
        {k: v for k, v in n.items() if k not in ("adif_code", "reference_pk_km") or v is not None}
        for n in expected_nodes
    ]
    assert [
        {"adif_code": None, "reference_pk_km": None, **n} for n in index["nodes"]
    ] == expected_nodes
    # los tramos son los mismos, con sus datos, y la geometría simplificada no mueve los extremos
    full = {f["id"]: f for f in network["segment_features"]["features"]}
    assert [f["id"] for f in index["segment_features"]["features"]] == list(full)
    points = 0
    for f in index["segment_features"]["features"]:
        assert f["properties"] == full[f["id"]]["properties"]
        coords, original = f["geometry"]["coordinates"], full[f["id"]]["geometry"]["coordinates"]
        assert coords[0] == original[0] and coords[-1] == original[-1]
        assert set(map(tuple, coords)) <= set(map(tuple, original))
        points += len(coords)
    assert points < sum(len(f["geometry"]["coordinates"]) for f in full.values()) / 10

    counts = (await client.get("/api/segment-counts")).json()
    nodes: list[Any] = []
    segments: list[Any] = []
    features: list[Any] = []
    merged: dict[str, int] = {}
    for line in index["lines"]:
        detail = (await client.get(f"/api/lines/{line['id']}")).json()
        assert detail["line"] == line
        assert detail["date"] == counts["date"]
        assert detail["network_max_count"] == max(counts["counts"].values())
        node_ids = {n["id"] for n in detail["nodes"]}
        assert detail["connections"] == [
            c
            for c in network["connections"]
            if c["node_id"] in node_ids or c["to_node_id"] in node_ids
        ]
        assert detail["interruptions"] == [
            i for i in network["interruptions"] if i["line_id"] == line["id"]
        ]
        nodes += detail["nodes"]
        shared = set(line.get("shared_segment_ids", ()))
        segments += [s for s in detail["segments"] if s["id"] not in shared]
        features += [f for f in detail["segment_features"]["features"] if f["id"] not in shared]
        if shared:
            assert shared <= set(detail["counts"])
            for segment in detail["segments"]:
                if segment["id"] in shared:
                    assert segment["length_km"] == full[segment["id"]]["properties"]["length_km"]
        merged |= detail["counts"]
        # el reparto por operador de cada tramo suma su recuento, y hoy todo es de Renfe
        assert detail["counts_by_operator"] == {
            s: counts["by_operator"][s] for s, n in detail["counts"].items() if n
        }
        # todos los tramos de la línea figuran en el recuento, también el que no lleva trenes
        assert set(detail["counts"]) == {s["id"] for s in detail["segments"]}
    assert {s: sum(by.values()) for s, by in counts["by_operator"].items()} == counts["counts"]
    # las líneas, juntas, suman lo mismo que la red entera
    assert nodes == network["nodes"]
    assert segments == network["segments"]
    assert features == network["segment_features"]["features"]
    assert {s: n for s, n in merged.items() if n} == counts["counts"]
    # entre Moreda y la bifurcación de Almería no pasa ningún tren: figura con 0, no falta
    assert merged[f"{LBMG}:moreda:bif-almeria"] == 0

    other_day = (await client.get(f"/api/lines/{MZCR}", params={"date": "2026-11-14"})).json()
    assert other_day["date"] == "2026-11-14"
    assert (await client.get("/api/lines/no-existe")).status_code == 404


async def test_alternatives_count_the_trains_of_each_segment(client: httpx.AsyncClient) -> None:
    out = (await client.get("/api/alternatives")).json()
    counts = (await client.get("/api/segment-counts")).json()
    assert out["date"] == counts["date"] == "2026-11-13"
    assert out["line_ids"] == [
        LAV,
        CONV,
        MZCR,
        JAEN,
        LBMG,
        ALBACETE,
        LAV_MALAGA,
        LAV_GRANADA,
        BCN,
        LAV_VALENCIA,
        BYPASS_ZARAGOZA,
        BYPASS_LLEIDA,
        LAV_ALICANTE,
        LAV_MURCIA,
        MEDITERRANEO,
        LINK_MONFORTE,
        LAV_VALLADOLID,
        *EXTREMADURA,
        LAV_LEON,
        LAV_OURENSE,
        LAV_BURGOS,
        LEON_GIJON,
        BURGOS_VITORIA,
        LAV_SANTIAGO,
        EJE_ATLANTICO,
        SEVILLA_CADIZ,
        LAV_FIGUERES,
        "lav-la-sagra-toledo",
        "lav-zaragoza-huesca",
        "barcelona-girona-portbou",
        TARRAGONA_BARCELONA,
        "valencia-xativa-alicante",
        "madrid-avila-valladolid",
        "palencia-santander",
        "zaragoza-castejon-logrono",
        "castejon-pamplona",
        "miranda-bilbao",
        "sevilla-huelva",
        "enlace-soto-de-cerrato",
        "enlace-aljucen-la-garrovilla",
        "enlace-atocha-chamartin",
        "vitoria-irun",
        "variante-olloniego",
        "enlace-la-encina-caudete",
        "enlace-principe-pio-pinar",
        "avila-salamanca",
        "medina-del-campo-salamanca",
        "enlace-medina-av-salamanca",
        "logrono-miranda",
        "enlace-el-chaparral-arroyo-de-la-herrera",
        "enlace-gobantes-bobadilla",
        "enlace-conxo",
        "pamplona-altsasu",
        "enlace-altsasu-vitoria",
        "llers-frontera-pertus",
        "tortosa-l-aldea",
        "salou-tarragona",
        "portbou-iberico",
        "portbou-estandar",
        "lleida-la-pobla",
        "badajoz-elvas",
        "enlace-blancales-yeles",
        "barcelona-sants-franca",
        "sant-vicenc-vilafranca",
        "hospitalet-sants",
        "enlace-perales-del-rio",
        "enlace-jesus-joaquin-sorolla",
        "lleida-valls-sant-vicenc",
        "la-plana-reus",
        "reus-bif-vila-seca",
        "zaragoza-delicias-miraflores",
        "miraflores-caspe-reus",
        "miraflores-tardienta-lleida",
        "enlace-cambiador-zaragoza",
        "canfranc-huesca",
        "zaragoza-teruel-sagunt",
        "enlace-pasillo-verde",
        "villalba-segovia",
        "villallana-ujo",
        "guadalajara-casetas",
        "madrid-guadalajara",
        "torralba-soria",
        "valladolid-burgos",
        "venta-de-banos-palencia",
        "ramal-magaz",
        "palencia-leon",
        "enlace-cambiador-villamuriel",
        "enlace-cambiador-burgos",
        "enlace-cambiador-vilecha",
        "enlace-cambiador-clasificacion",
        "enlace-quintana-raneros",
        "villabona-aviles",
        "astorga-ponferrada",
        "ponferrada-monforte",
        "monforte-ourense",
        "monforte-lugo-coruna",
        "betanzos-ferrol",
        "ourense-vigo-guixar",
        "guillarei-tui",
        "enlace-guillarei",
        "angueira-vilagarcia",
        "faxil-san-amaro",
        "arcade-redondela",
        "conv-ourense-santiago",
        "medina-zamora-sanabria",
        "caceres-valencia-de-alcantara",
        "merida-zafra-los-rosales",
        "zafra-huelva",
        "cordoba-sevilla-convencional",
        "ciudad-real-puertollano-merida",
        "utrera-osuna-bobadilla",
        "bobadilla-el-chorro-malaga",
        "ferrol-ribadeo",
        "ribadeo-pravia",
        "pravia-trubia",
        "oviedo-trubia",
        "oviedo-llanes-santander",
        "santander-bilbao-concordia",
        "asuncion-aranguren",
        "xativa-alcoi",
        "bobadilla-ronda-algeciras",
        "antequera-av-las-maravillas",
        "enlace-cambiador-antequera",
        "moreda-guadix-almeria",
        "enlace-moreda",
        "murcia-cartagena",
        "alicante-elx-murcia",
        "chinchilla-murcia",
        "rampa-pajares",
        "la-isla-san-nicolas",
        "enlace-bif-la-isla",
        "enlace-montijo-este",
        "enlace-montijo-oeste",
        "enlace-cambiador-majarabique",
        "enlace-tunel-sol",
        "enlace-cambiador-plasencia-de-jalon",
        "enlace-espeluy",
        "bilbao-pasaia",
        "pasaia-frontera-bidasoa",
        "enlace-grisen",
        "enlace-san-jeronimo",
    ]
    # ningún operador declarado se queda sin trenes: los de Iryo salen de una compilación no oficial
    assert out["missing_operator_ids"] == []
    assert "líneas que Oniel tiene cargadas" in out["scope_note"]
    by_id = {s["segment_id"]: s for s in out["segments"]}
    red = (await client.get("/api/network")).json()
    assert set(by_id) == {s["id"] for s in red["segments"]} - set(STATION_CLOSURES)
    assert {k: s["trains"] for k, s in by_id.items() if s["trains"]} == {
        k: n for k, n in counts["counts"].items() if k not in STATION_CLOSURES
    }
    # El rodeo más corto al sur de Córdoba continúa por Palma del Río y Los Rosales.
    south = by_id[f"{LAV}:bif-malaga:majarabique"]
    assert (south["trains"], south["without_alternative"]) == (89, 20)
    assert sum(g["trains"] for g in south["groups"] if g["alternative"] is None) == 20
    for g in south["groups"]:
        if g["alternative"]:
            # A Huelva se llega antes por Extremadura que por Santa Justa.
            por = "Zafra" if g["to_node_id"] == "huelva" else "Palma del Río"
            assert por in g["alternative"]["via"]
    first = by_id[f"{LAV}:cordoba:bif-malaga"]
    assert (first["trains"], first["without_alternative"]) == (144, 20)
    with_another_way = {g["to_name"] for g in first["groups"] if g["alternative"]}
    assert {"Málaga-María Zambrano", "Granada", "Sevilla-Santa Justa", "Cádiz"} <= with_another_way
    assert "más del doble" in out["scope_note"] and "más del doble" in out["method"]
    # De Madrid a Sevilla la alternativa recorre las dos partes de la 400.
    north = by_id[f"{LAV}:adamuz:cordoba"]
    assert (north["trains"], north["without_alternative"]) == (122, 0)
    top = north["groups"][0]
    # (39: los 2 Alvia de Madrid a Cádiz que paran en Córdoba y en Sevilla-Santa Justa siguen
    # ahora por la línea de Sevilla a Cádiz y forman su grupo; 37: los 2 Intercity de Madrid a
    # Huelva que paran en Santa Justa siguen por la línea de Sevilla a Huelva y forman el suyo)
    assert (top["trains"], top["from_name"], top["to_name"]) == (
        37,
        "Madrid-Puerta de Atocha",
        "Sevilla-Santa Justa",
    )
    assert top["alternative"]["line_ids"] == [
        CONV,
        "cordoba-sevilla-convencional",
        "sevilla-huelva",
    ]
    assert (top["alternative"]["extra_km"], top["alternative"]["extra_min"]) == (99.5, 125)
    # qué tramos dejan a sus trenes sin otro camino, uno por uno
    assert_alternatives_of_13_november_2026(AlternativesOut.model_validate(out))
    # otro día, otros trenes
    sunday = (await client.get("/api/alternatives", params={"date": "2026-11-15"})).json()
    assert sunday["date"] == "2026-11-15"
    assert sunday["segments"] != out["segments"]


async def test_snapshot_parts_add_up_to_the_whole_network(
    imported: dict[str, Any], dsn: str, tmp_path: Path
) -> None:
    from oniel.db.pool import connect
    from oniel.export.snapshot import export_snapshot
    from oniel.repo import network_repo, services_repo

    retirada = tmp_path / "segments" / "tramo-dividido.json"
    retirada.parent.mkdir()
    retirada.write_text("{}")
    async with connect(dsn) as conn:
        result = await export_snapshot(conn, tmp_path)
        assert not retirada.exists()
        whole = await network_repo.fetch_network(conn)
        day = result["date"]
        counts = {
            "date": day,
            "counts": await services_repo.daily_counts(conn, dt.date.fromisoformat(day)),
            "by_operator": await services_repo.daily_counts_by_operator(
                conn, dt.date.fromisoformat(day)
            ),
        }
    network = whole.model_dump(mode="json")

    def read(name: str) -> Any:
        return json.loads((tmp_path / name).read_text(encoding="utf-8"))

    index = read("index.json")
    assert "interruptions" not in index
    from oniel.domain.schemas import AnnotationOut

    # Las posiciones solo tienen sentido dentro del mismo índice. Reconstruir
    # todas las listas en orden y compararlas con las de la API sin compactar.
    features = index["segment_features"]["features"]

    def restore_segments(annotation: dict[str, Any]) -> dict[str, Any]:
        positions = annotation["segment_ids"]
        assert all(type(i) is int and 0 <= i < len(features) for i in positions)
        return {**annotation, "segment_ids": [features[i]["id"] for i in positions]}

    restored = [restore_segments(a) for a in index["annotations"]]
    assert [a["segment_ids"] for a in restored] == [
        a["segment_ids"] for a in network["annotations"]
    ]
    cuts = [{**a, "sources": list(a["sources"])} for a in restored if a["kind"] == "interrupcion"]
    assert cuts and all(None not in a.values() for a in cuts)
    # Verificar las referencias contra las fuentes de la API, sin usar el lector del visor.
    seen_sources: dict[str, dict[str, Any]] = {}
    assert any(isinstance(s, str) for a in cuts for s in a["sources"])
    for cut in cuts:
        for i, source in enumerate(cut["sources"]):
            if isinstance(source, str):
                assert source in seen_sources
                cut["sources"][i] = seen_sources[source]
            else:
                assert source["id"] not in seen_sources
                seen_sources[source["id"]] = source
    assert [AnnotationOut.model_validate(a).model_dump(mode="json") for a in cuts] == network[
        "interruptions"
    ]
    assert cuts == [{k: v for k, v in a.items() if v is not None} for a in network["interruptions"]]
    # trenes por tramo y alternativa: el mismo resultado que da la API, en un fichero aparte
    async with connect(dsn) as conn:
        alternatives = await network_repo.fetch_segment_alternatives(conn)
    assert read("alternatives.json") == alternatives.model_dump(mode="json")
    # la red entera ya no se exporta en un solo fichero: el visor no lo descargaba
    assert not (tmp_path / "network.json").exists()
    assert not (tmp_path / "segment-counts.json").exists()
    assert result["lines"] == [
        LAV,
        CONV,
        MZCR,
        JAEN,
        LBMG,
        ALBACETE,
        LAV_MALAGA,
        LAV_GRANADA,
        BCN,
        LAV_VALENCIA,
        BYPASS_ZARAGOZA,
        BYPASS_LLEIDA,
        LAV_ALICANTE,
        LAV_MURCIA,
        MEDITERRANEO,
        LINK_MONFORTE,
        LAV_VALLADOLID,
        *EXTREMADURA,
        LAV_LEON,
        LAV_OURENSE,
        LAV_BURGOS,
        LEON_GIJON,
        BURGOS_VITORIA,
        LAV_SANTIAGO,
        EJE_ATLANTICO,
        SEVILLA_CADIZ,
        LAV_FIGUERES,
        "lav-la-sagra-toledo",
        "lav-zaragoza-huesca",
        "barcelona-girona-portbou",
        TARRAGONA_BARCELONA,
        "valencia-xativa-alicante",
        "madrid-avila-valladolid",
        "palencia-santander",
        "zaragoza-castejon-logrono",
        "castejon-pamplona",
        "miranda-bilbao",
        "sevilla-huelva",
        "enlace-soto-de-cerrato",
        "enlace-aljucen-la-garrovilla",
        "enlace-atocha-chamartin",
        "vitoria-irun",
        "variante-olloniego",
        "enlace-la-encina-caudete",
        "enlace-principe-pio-pinar",
        "avila-salamanca",
        "medina-del-campo-salamanca",
        "enlace-medina-av-salamanca",
        "logrono-miranda",
        "enlace-el-chaparral-arroyo-de-la-herrera",
        "enlace-gobantes-bobadilla",
        "enlace-conxo",
        "pamplona-altsasu",
        "enlace-altsasu-vitoria",
        "llers-frontera-pertus",
        "tortosa-l-aldea",
        "salou-tarragona",
        "portbou-iberico",
        "portbou-estandar",
        "lleida-la-pobla",
        "badajoz-elvas",
        "enlace-blancales-yeles",
        "barcelona-sants-franca",
        "sant-vicenc-vilafranca",
        "hospitalet-sants",
        "enlace-perales-del-rio",
        "enlace-jesus-joaquin-sorolla",
        "lleida-valls-sant-vicenc",
        "la-plana-reus",
        "reus-bif-vila-seca",
        "zaragoza-delicias-miraflores",
        "miraflores-caspe-reus",
        "miraflores-tardienta-lleida",
        "enlace-cambiador-zaragoza",
        "canfranc-huesca",
        "zaragoza-teruel-sagunt",
        "enlace-pasillo-verde",
        "villalba-segovia",
        "villallana-ujo",
        "guadalajara-casetas",
        "madrid-guadalajara",
        "torralba-soria",
        "valladolid-burgos",
        "venta-de-banos-palencia",
        "ramal-magaz",
        "palencia-leon",
        "enlace-cambiador-villamuriel",
        "enlace-cambiador-burgos",
        "enlace-cambiador-vilecha",
        "enlace-cambiador-clasificacion",
        "enlace-quintana-raneros",
        "villabona-aviles",
        "astorga-ponferrada",
        "ponferrada-monforte",
        "monforte-ourense",
        "monforte-lugo-coruna",
        "betanzos-ferrol",
        "ourense-vigo-guixar",
        "guillarei-tui",
        "enlace-guillarei",
        "angueira-vilagarcia",
        "faxil-san-amaro",
        "arcade-redondela",
        "conv-ourense-santiago",
        "medina-zamora-sanabria",
        "caceres-valencia-de-alcantara",
        "merida-zafra-los-rosales",
        "zafra-huelva",
        "cordoba-sevilla-convencional",
        "ciudad-real-puertollano-merida",
        "utrera-osuna-bobadilla",
        "bobadilla-el-chorro-malaga",
        "ferrol-ribadeo",
        "ribadeo-pravia",
        "pravia-trubia",
        "oviedo-trubia",
        "oviedo-llanes-santander",
        "santander-bilbao-concordia",
        "asuncion-aranguren",
        "xativa-alcoi",
        "bobadilla-ronda-algeciras",
        "antequera-av-las-maravillas",
        "enlace-cambiador-antequera",
        "moreda-guadix-almeria",
        "enlace-moreda",
        "murcia-cartagena",
        "alicante-elx-murcia",
        "chinchilla-murcia",
        "rampa-pajares",
        "la-isla-san-nicolas",
        "enlace-bif-la-isla",
        "enlace-montijo-este",
        "enlace-montijo-oeste",
        "enlace-cambiador-majarabique",
        "enlace-tunel-sol",
        "enlace-cambiador-plasencia-de-jalon",
        "enlace-espeluy",
        "bilbao-pasaia",
        "pasaia-frontera-bidasoa",
        "enlace-grisen",
        "enlace-san-jeronimo",
    ]
    assert sorted(p.name for p in (tmp_path / "lines").iterdir()) == sorted(
        f"{line}.json" for line in result["lines"]
    )
    assert index["lines"] == network["lines"]
    assert [n["id"] for n in index["nodes"]] == [n["id"] for n in network["nodes"]]
    details = [read(f"lines/{line}.json") for line in result["lines"]]
    assert [n for d in details for n in d["nodes"]] == network["nodes"]
    assert [
        s for d in details for s in d["segments"] if s["line_id"] == d["line"]["id"]
    ] == network["segments"]
    assert [
        f
        for d in details
        for f in d["segment_features"]["features"]
        if f["properties"]["line_id"] == d["line"]["id"]
    ] == network["segment_features"]["features"]
    merged: dict[str, int] = {}
    by_operator: dict[str, dict[str, int]] = {}
    for d in details:
        assert d["date"] == counts["date"]
        merged |= d["counts"]
        by_operator |= d["counts_by_operator"]
    assert {s: n for s, n in merged.items() if n} == counts["counts"]
    # entre Moreda y la bifurcación de Almería no pasa ningún tren: figura con 0, no falta
    assert merged[f"{LBMG}:moreda:bif-almeria"] == 0
    assert by_operator == counts["by_operator"]
    assert {s: sum(by.values()) for s, by in by_operator.items()} == counts["counts"]
    # el índice pesa una fracción de la red entera: es lo que el visor descarga al arrancar. Las
    # anotaciones van enteras en los dos y no dependen de la geometría, así que se miden aparte
    notes = {"annotations", "interruptions"}

    def size(payload: dict[str, Any], keys: set[str]) -> int:
        part = {k: v for k, v in payload.items() if k in keys}
        return len(json.dumps(part, ensure_ascii=False).encode())

    assert size(index, set(index) - notes) < size(network, set(network) - notes) / 5
    # y tienen su propio tope: cuando no quepan, su detalle tendrá que pedirse aparte. Subió de
    # 40 a 45 KB con la interrupción de Álora (43 KB) y de 45 a 70 KB, el mismo tope que
    # comprueba el visor, con los cuatro proyectos de la línea de Valencia a Camp de Tarragona
    # y de la alta velocidad de Madrid a Extremadura (64 KB); lo siguiente es retirar el alias
    # `interruptions`, que repite las interrupciones. Subió de 70 a 75 KB con la «Y» vasca y un
    # hito más del proyecto de Burgos a Vitoria (71,7 KB medidos así; 69,3 KB en el visor), y de
    # 75 a 85 KB con los dos proyectos de la línea de València a Alicante por Xàtiva (77,8 KB)
    # Con Haro, los dos cortes programados con sus fuentes suman 6.032 bytes entre
    # las anotaciones y el alias de interrupciones. El presupuesto pasa a 90 KB.
    # Desde la R13 las interrupciones se incluyen una sola vez en el índice estático.
    # Desde Bobadilla a Algeciras se reutilizan los tramos del propio índice.
    # Desde Espelúy cada fuente compartida entre cortes viaja una sola vez.
    assert size(index, notes) < 90_000
    # La compactación del Miño conserva cada fuente, hito y fecha de los proyectos.
    api_projects = {a["id"]: a for a in network["annotations"] if a["kind"] == "proyecto"}
    recovered = {}
    for entry in restored:
        if entry["kind"] != "proyecto":
            continue
        project = dict(entry)
        for name, keys in (
            ("sources", ("id", "name", "publisher", "url")),
            ("milestones", ("date", "text", "source_id")),
        ):
            project[name] = [
                dict(zip(keys, row, strict=True)) if isinstance(row, list) else row
                for row in entry[name]
            ]
        recovered[entry["id"]] = project
    assert recovered == {
        key: {k: v for k, v in obj.items() if v is not None} for key, obj in api_projects.items()
    }

    # una línea que deja de estar cargada no deja su fichero en la instantánea
    (tmp_path / "lines" / "retirada.json").write_text("{}", encoding="utf-8")
    async with connect(dsn) as conn:
        await export_snapshot(conn, tmp_path)
    assert not (tmp_path / "lines" / "retirada.json").exists()


async def test_a_connection_dropped_from_a_spec_goes_away_even_on_a_shared_node(
    dsn: str, imported: dict[str, Any], tmp_path: Path
) -> None:
    """La línea de Sevilla anunciaba a trazos el camino de Levante desde la bifurcación de Torrejón
    de Velasco, que ahora comparte con la línea de Valencia. Al retirar esa conexión de su
    especificación tiene que desaparecer de la base aunque el nodo sea de dos líneas."""
    from oniel.db.pool import connect
    from oniel.network.importer import import_network

    raw = json.loads(SPEC.read_text(encoding="utf-8"))
    raw["connections"].append(
        {
            "id": "conexion-retirada",
            "node_id": "bif-torrejon-de-velasco",
            "name": "Conexión de prueba",
            "towards": "Ninguna parte",
            "sketch": [[-3.62, 40.09]],
        }
    )
    with_extra = tmp_path / SPEC.name
    with_extra.write_text(json.dumps(raw), encoding="utf-8")
    count = "SELECT count(*) FROM connections"
    async with connect(dsn) as conn:
        before = len(await conn.fetch("SELECT id FROM connections"))
        await import_network(conn, with_extra, SOURCES, DATA_DIR)
        assert await conn.fetchval(count) == before + 1
        await import_network(conn, SPEC, SOURCES, DATA_DIR)
        assert await conn.fetchval(count) == before
        ids = {r["id"] for r in await conn.fetch("SELECT id FROM connections")}
    assert "conexion-retirada" not in ids and "lav-madrid-levante" not in ids
    # tampoco queda una conexión sin dueño, de antes de que la base lo guardara, en un nodo de
    # la línea que se reimporta
    async with connect(dsn) as conn:
        await conn.execute(
            """
            INSERT INTO connections (id, node_id, name, towards, status)
            VALUES ('lav-madrid-levante', 'bif-torrejon-de-velasco', 'LAV', 'Levante', 'no_cargada')
            """
        )
        await import_network(conn, SPEC, SOURCES, DATA_DIR)
        assert await conn.fetchval(count) == before
    # las de la otra línea que comparte el nodo y las del resto siguen en su sitio
    assert "enlace-blancales-lav-sevilla" not in ids
    assert "enlace-vallecas-perales-del-rio" not in ids
    assert "convencional-plasencia-de-jalon-tudela" not in ids
    assert "conv-irun-hendaya" in ids


# --- Lo leído de la base, guardado en memoria mientras los datos no cambien (`oniel.repo.cache`) ---

#: Tablas que no salen en ninguna respuesta de la API: escribir en ellas no cambia la versión.
STATE_TABLES = {"schema_migrations", "import_state", "import_runs", "data_version"}


async def _data_version(conn: asyncpg.Connection) -> int:
    from oniel.repo import cache

    version = await cache.data_version(conn)
    assert version is not None
    return version


async def test_every_table_the_api_reads_bumps_the_data_version(
    imported: dict[str, Any], dsn: str
) -> None:
    from oniel.db.pool import connect

    async with connect(dsn) as conn:
        rows = await conn.fetch(
            """
            SELECT c.relname AS name,
                   count(t.oid) FILTER (WHERE t.tgname LIKE 'data_version_%') AS triggers
            FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace AND n.nspname = 'public'
            LEFT JOIN pg_trigger t ON t.tgrelid = c.oid AND NOT t.tgisinternal
            WHERE c.relkind = 'r' GROUP BY c.relname
            """
        )
    triggers = {r["name"]: r["triggers"] for r in rows}
    # una tabla nueva sin sus dos disparadores (escritura y vaciado) dejaría a la API sirviendo
    # lo que tenía guardado después de cambiarla
    assert {name for name, n in triggers.items() if n != 2} == STATE_TABLES
    assert len(triggers) > len(STATE_TABLES)


async def test_data_version_goes_up_once_per_writing_transaction(
    imported: dict[str, Any], dsn: str
) -> None:
    from oniel.db.pool import connect

    async with connect(dsn) as conn:
        before = await _data_version(conn)
        # leer no la cambia
        await conn.fetch("SELECT * FROM lines")
        assert await _data_version(conn) == before
        # ni escribir en una tabla de estado
        await conn.execute("UPDATE import_state SET updated_at = updated_at")
        assert await _data_version(conn) == before
        # una transacción con varias escrituras, aunque no cambien ninguna fila, es un incremento
        async with conn.transaction():
            await conn.execute("UPDATE lines SET name = name")
            await conn.execute("UPDATE service_dates SET service_date = service_date WHERE false")
            await conn.execute("DELETE FROM segments WHERE false")
        assert await _data_version(conn) == before + 1
        # una sentencia suelta es su propia transacción
        await conn.execute("UPDATE nodes SET name = name")
        assert await _data_version(conn) == before + 2
        # y una transacción que se deshace no deja rastro
        with pytest.raises(RuntimeError):
            async with conn.transaction():
                await conn.execute("UPDATE lines SET name = 'no llega'")
                raise RuntimeError
        assert await _data_version(conn) == before + 2


async def test_la_cobertura_y_las_fichas_solo_reciben_los_datos_que_necesitan(
    imported: dict[str, Any], dsn: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    from oniel.db.pool import connect
    from oniel.repo import network_repo, services_repo

    columnas: list[set[str]] = []
    fetch = asyncpg.Connection.fetch

    async def observar(conn: asyncpg.Connection, *args: Any, **kwargs: Any) -> Any:
        filas = await fetch(conn, *args, **kwargs)
        if filas:
            columnas.append(set(filas[0].keys()))
        return filas

    async with connect(dsn) as conn:
        # Dos viajes con distinto número de paradas y en orden inverso al de la consulta.
        ids = await conn.fetch(
            """WITH viajes AS (
                   SELECT service_id, count(*) AS n FROM service_stops
                   GROUP BY service_id HAVING count(DISTINCT dataset_id) = 1
               )
               (SELECT * FROM viajes ORDER BY n, service_id LIMIT 1)
               UNION ALL
               (SELECT * FROM viajes ORDER BY n DESC, service_id LIMIT 1)"""
        )
        assert ids[0]["n"] < ids[1]["n"]
        viajes = sorted((r["service_id"] for r in ids), reverse=True)
        esperados = [await services_repo.fetch_service(conn, viaje) for viaje in viajes]
        assert all(esperados)
        paradas_sql = await conn.fetch(
            """SELECT service_id, array_agg(stop_id ORDER BY seq) AS paradas
               FROM service_stops WHERE service_id = ANY($1::text[]) GROUP BY service_id""",
            viajes,
        )
        lineas = await conn.fetch("SELECT length_km, shared_segment_ids FROM lines")
        longitudes = {
            r["id"]: float(r["length_km"])
            for r in await conn.fetch("SELECT id, length_km FROM segments")
        }
        km = sum(float(r["length_km"]) for r in lineas) - sum(
            longitudes[tramo] for r in lineas for tramo in set(r["shared_segment_ids"] or [])
        )

        monkeypatch.setattr(asyncpg.Connection, "fetch", observar)
        cobertura = await network_repo.fetch_coverage(conn)
        assert cobertura.lines and columnas
        assert cobertura.total_length_km == round(km, 1)
        assert all("geometry" not in campos for campos in columnas)
        columnas.clear()
        fichas = await services_repo.fetch_services(conn, [*viajes, "ausente", viajes[0]], None)
        assert set(fichas) == set(viajes)
        assert [fichas[viaje] for viaje in viajes] == esperados
        for fila in paradas_sql:
            assert [p.stop_id for p in fichas[fila["service_id"]][1]] == fila["paradas"]
        paradas = [campos for campos in columnas if "stop_name" in campos]
        assert paradas and all(
            campos.isdisjoint({"service_id", "dataset_id"}) for campos in paradas
        )


async def test_a_request_with_everything_kept_does_not_query_the_network_again(
    imported: dict[str, Any], dsn: str
) -> None:
    from oniel.db.pool import connect
    from oniel.repo import cache, network_repo

    async def read(conn: asyncpg.Connection) -> list[Any]:
        return [
            await network_repo.fetch_line_detail(conn, "lav-madrid-sevilla"),
            await network_repo.fetch_line_detail(conn, "manzanares-ciudad-real"),
            await network_repo.fetch_line_detail(conn, "no-existe"),
            await network_repo.fetch_index(conn),
            await network_repo.fetch_coverage(conn),
            await network_repo.fetch_segment(conn, "lav-madrid-sevilla:bif-yeles:bif-la-sagra"),
            await network_repo.fetch_node(conn, "ciudad-real"),
            await network_repo.fetch_interruptions(
                conn, segment_id="lav-madrid-sevilla:bif-yeles:bif-la-sagra"
            ),
        ]

    cache.clear()
    async with connect(dsn) as conn:
        # sin petición en curso cada lectura va a la base
        with count_round_trips() as direct_trips:
            direct = await read(conn)
        assert sum(direct_trips.values()) > 30
        with cache.session(await _data_version(conn)):
            first = await read(conn)
            with count_round_trips() as trips:
                again = await read(conn)
        # la segunda vez no hace ninguna consulta, y las dos dan lo mismo que leer de la base
        assert sum(trips.values()) == 0
        assert first == direct and again == direct
        assert direct[2] is None and direct[0].segments and direct[3].segment_features.features
    cache.clear()


async def test_kept_readings_give_the_same_as_the_filtered_queries(
    imported: dict[str, Any], dsn: str
) -> None:
    """Con lo leído guardado, nodos, tramos y anotaciones se filtran en memoria: tiene que dar lo
    mismo, y en el mismo orden, que filtrar en la consulta."""
    from oniel.db.pool import connect
    from oniel.repo import cache, network_repo

    days = [None, dt.date(2026, 9, 1), dt.date.fromisoformat(CHECKED), dt.date(2027, 6, 1)]
    cache.clear()
    async with connect(dsn) as conn:
        lines = [line.id for line in await network_repo.fetch_lines(conn)]
        segments = [s for s, _ in await network_repo.fetch_segments(conn)]
        cut = {s for a in await network_repo.fetch_annotations(conn) for s in a.segment_ids}
        assert cut
        # los tramos con alguna anotación y unos cuantos sin ninguna
        some_segments = sorted(cut) + [s.id for s in segments[::25]]

        async def read() -> list[Any]:
            out: list[Any] = []
            for line_id in [*lines, "no-existe"]:
                out.append(await network_repo.fetch_nodes(conn, line_id))
                out.append(await network_repo.fetch_segments(conn, line_id))
                for day in days:
                    out.append(await network_repo.fetch_annotations(conn, line_id=line_id, day=day))
            for segment_id in [*some_segments, "no-existe"]:
                out.append(await network_repo.fetch_segment(conn, segment_id))
                for day in days:
                    out.append(
                        await network_repo.fetch_interruptions(conn, day=day, segment_id=segment_id)
                    )
            for kind in [None, "interrupcion", "proyecto", "sin-declarar"]:
                for day in days:
                    out.append(await network_repo.fetch_annotations(conn, kind=kind, day=day))
            return out

        direct = await read()
        with cache.session(await _data_version(conn)):
            kept = await read()
    cache.clear()
    assert kept == direct
    assert sum(1 for x in direct if x) > len(lines) * 3


async def test_api_keeps_what_it_read_until_the_data_change(
    client: httpx.AsyncClient, dsn: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    from oniel.db.pool import connect
    from oniel.repo import network_repo

    readings = 0
    load_lines = network_repo._load_lines

    async def counting(conn: asyncpg.Connection) -> Any:
        nonlocal readings
        readings += 1
        return await load_lines(conn)

    monkeypatch.setattr(network_repo, "_load_lines", counting)
    line = "/api/lines/manzanares-ciudad-real"

    async def name() -> list[str]:
        detail = (await client.get(line)).json()
        index = (await client.get("/api/lines")).json()
        coverage = (await client.get("/api/coverage")).json()
        return [
            detail["line"]["short_name"],
            next(x for x in index["lines"] if x["id"] == detail["line"]["id"])["short_name"],
            next(x for x in coverage["lines"] if x["id"] == detail["line"]["id"])["short_name"],
        ]

    async with connect(dsn) as conn:
        await conn.execute("UPDATE lines SET name = name")  # versión nueva: se empieza de cero
        original = await name()
        assert len(set(original)) == 1
        assert readings == 1
        # varias peticiones más, a tres rutas, y las líneas no se vuelven a leer
        assert await name() == original and await name() == original
        assert readings == 1
        try:
            # en cuanto alguien escribe, la petición siguiente lo ve
            await conn.execute(
                "UPDATE lines SET short_name = 'Cambiada' WHERE id = 'manzanares-ciudad-real'"
            )
            assert await name() == ["Cambiada"] * 3
            assert readings == 2
        finally:
            await conn.execute(
                "UPDATE lines SET short_name = $1 WHERE id = 'manzanares-ciudad-real'", original[0]
            )
        assert await name() == original
        assert readings == 3
