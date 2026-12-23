from __future__ import annotations

import os
from collections import Counter
from collections.abc import Generator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import asyncpg
import pytest

from oniel.gtfs.reader import GtfsFeed, read_feed
from oniel.network.build import BuiltNetwork, build_network
from oniel.network.spec import NetworkSpec, load_feeds, load_network_spec

BACKEND = Path(__file__).resolve().parents[1]
DATA_DIR = BACKEND / "data"
SPEC = DATA_DIR / "curated" / "lav-madrid-sevilla.json"
CONV_SPEC = DATA_DIR / "curated" / "convencional-madrid-alcazar-cordoba.json"
MZCR_SPEC = DATA_DIR / "curated" / "manzanares-ciudad-real.json"
JAEN_SPEC = DATA_DIR / "curated" / "espeluy-jaen.json"
LBMG_SPEC = DATA_DIR / "curated" / "linares-baeza-moreda-granada.json"
ALBACETE_SPEC = DATA_DIR / "curated" / "alcazar-albacete.json"
LAV_MALAGA_SPEC = DATA_DIR / "curated" / "lav-cordoba-malaga.json"
LAV_GRANADA_SPEC = DATA_DIR / "curated" / "lav-antequera-granada.json"
CONXO_SPEC = DATA_DIR / "curated" / "enlace-conxo.json"
GOBANTES_SPEC = DATA_DIR / "curated" / "enlace-gobantes-bobadilla.json"
BCN_SPEC = DATA_DIR / "curated" / "lav-madrid-barcelona.json"
LAV_VALENCIA_SPEC = DATA_DIR / "curated" / "lav-madrid-valencia.json"
MADRID_PLASENCIA_SPEC = DATA_DIR / "curated" / "madrid-plasencia.json"
LAV_BADAJOZ_SPEC = DATA_DIR / "curated" / "lav-plasencia-badajoz.json"
CHAPARRAL_SPEC = DATA_DIR / "curated" / "enlace-el-chaparral-arroyo-de-la-herrera.json"
RAMAL_MERIDA_SPEC = DATA_DIR / "curated" / "ramal-merida.json"
MONFRAGUE_CACERES_SPEC = DATA_DIR / "curated" / "monfrague-caceres.json"
LAV_LEON_SPEC = DATA_DIR / "curated" / "lav-valladolid-leon.json"
LAV_BURGOS_SPEC = DATA_DIR / "curated" / "lav-venta-de-banos-burgos.json"
LEON_GIJON_SPEC = DATA_DIR / "curated" / "leon-oviedo-gijon.json"
BURGOS_VITORIA_SPEC = DATA_DIR / "curated" / "burgos-miranda-vitoria.json"
SEVILLA_CADIZ_SPEC = DATA_DIR / "curated" / "sevilla-cadiz.json"
LAV_FIGUERES_SPEC = DATA_DIR / "curated" / "lav-barcelona-figueres.json"
BARCELONA_PORTBOU_SPEC = DATA_DIR / "curated" / "barcelona-girona-portbou.json"
#: Los dos baipases de la alta velocidad de Barcelona: líneas cortas que cuelgan de ella.
BYPASS_ZARAGOZA_SPEC = DATA_DIR / "curated" / "baipas-zaragoza.json"
BYPASS_LLEIDA_SPEC = DATA_DIR / "curated" / "baipas-lleida.json"
LAV_ALICANTE_SPEC = DATA_DIR / "curated" / "lav-albacete-alicante.json"
LAV_MURCIA_SPEC = DATA_DIR / "curated" / "lav-monforte-murcia.json"
MEDITERRANEO_SPEC = DATA_DIR / "curated" / "valencia-castello-tarragona.json"
LAV_VALLADOLID_SPEC = DATA_DIR / "curated" / "lav-madrid-valladolid.json"
LAV_OURENSE_SPEC = DATA_DIR / "curated" / "lav-olmedo-ourense.json"
LAV_SANTIAGO_SPEC = DATA_DIR / "curated" / "lav-ourense-santiago.json"
EJE_ATLANTICO_SPEC = DATA_DIR / "curated" / "eje-atlantico.json"
LINK_MONFORTE_SPEC = DATA_DIR / "curated" / "enlace-monforte-del-cid.json"
#: Los ramales cortos de alta velocidad a Toledo y a Huesca.
TOLEDO_SPEC = DATA_DIR / "curated" / "lav-la-sagra-toledo.json"
HUESCA_SPEC = DATA_DIR / "curated" / "lav-zaragoza-huesca.json"
TARRAGONA_BARCELONA_SPEC = DATA_DIR / "curated" / "tarragona-barcelona.json"
#: La línea convencional de València a Alicante por Xàtiva y el nudo de La Encina.
VALENCIA_ALICANTE_SPEC = DATA_DIR / "curated" / "valencia-xativa-alicante.json"
MADRID_AVILA_VALLADOLID_SPEC = DATA_DIR / "curated" / "madrid-avila-valladolid.json"
PALENCIA_SANTANDER_SPEC = DATA_DIR / "curated" / "palencia-santander.json"
#: Las dos líneas del valle del Ebro: de Zaragoza a Logroño por Castejón y de Castejón a Pamplona.
ZARAGOZA_LOGRONO_SPEC = DATA_DIR / "curated" / "zaragoza-castejon-logrono.json"
CASTEJON_PAMPLONA_SPEC = DATA_DIR / "curated" / "castejon-pamplona.json"
#: La línea de Miranda de Ebro a Bilbao por Orduña y Llodio.
LOGRONO_MIRANDA_SPEC = DATA_DIR / "curated" / "logrono-miranda.json"
MIRANDA_BILBAO_SPEC = DATA_DIR / "curated" / "miranda-bilbao.json"
SEVILLA_HUELVA_SPEC = DATA_DIR / "curated" / "sevilla-huelva.json"
#: Los tres enlaces cargados el 23 de noviembre de 2026: el ramal de Soto de Cerrato, la vía de
#: Aljucén a La Garrovilla y el túnel de Atocha a Chamartín por Recoletos.
LINK_CERRATO_SPEC = DATA_DIR / "curated" / "enlace-soto-de-cerrato.json"
LINK_ALJUCEN_SPEC = DATA_DIR / "curated" / "enlace-aljucen-la-garrovilla.json"
LINK_MADRID_SPEC = DATA_DIR / "curated" / "enlace-atocha-chamartin.json"
VITORIA_IRUN_SPEC = DATA_DIR / "curated" / "vitoria-irun.json"
#: Las líneas cargadas, en el orden de importación.
SPECS = [
    SPEC,
    CONV_SPEC,
    MZCR_SPEC,
    JAEN_SPEC,
    LBMG_SPEC,
    ALBACETE_SPEC,
    LAV_MALAGA_SPEC,
    LAV_GRANADA_SPEC,
    GOBANTES_SPEC,
    BCN_SPEC,
    LAV_VALENCIA_SPEC,
    BYPASS_ZARAGOZA_SPEC,
    BYPASS_LLEIDA_SPEC,
    LAV_ALICANTE_SPEC,
    LAV_MURCIA_SPEC,
    MEDITERRANEO_SPEC,
    LAV_VALLADOLID_SPEC,
    LAV_OURENSE_SPEC,
    LAV_SANTIAGO_SPEC,
    EJE_ATLANTICO_SPEC,
    CONXO_SPEC,
    LINK_MONFORTE_SPEC,
    MADRID_PLASENCIA_SPEC,
    LAV_BADAJOZ_SPEC,
    CHAPARRAL_SPEC,
    RAMAL_MERIDA_SPEC,
    MONFRAGUE_CACERES_SPEC,
    LAV_LEON_SPEC,
    LAV_BURGOS_SPEC,
    LEON_GIJON_SPEC,
    BURGOS_VITORIA_SPEC,
    SEVILLA_CADIZ_SPEC,
    LAV_FIGUERES_SPEC,
    TOLEDO_SPEC,
    HUESCA_SPEC,
    BARCELONA_PORTBOU_SPEC,
    TARRAGONA_BARCELONA_SPEC,
    VALENCIA_ALICANTE_SPEC,
    MADRID_AVILA_VALLADOLID_SPEC,
    PALENCIA_SANTANDER_SPEC,
    ZARAGOZA_LOGRONO_SPEC,
    CASTEJON_PAMPLONA_SPEC,
    MIRANDA_BILBAO_SPEC,
    LOGRONO_MIRANDA_SPEC,
    SEVILLA_HUELVA_SPEC,
    LINK_CERRATO_SPEC,
    LINK_ALJUCEN_SPEC,
    LINK_MADRID_SPEC,
    VITORIA_IRUN_SPEC,
    DATA_DIR / "curated" / "enlace-la-encina-caudete.json",
    DATA_DIR / "curated" / "enlace-principe-pio-pinar.json",
    DATA_DIR / "curated" / "avila-salamanca.json",
    DATA_DIR / "curated" / "medina-del-campo-salamanca.json",
    DATA_DIR / "curated" / "enlace-medina-av-salamanca.json",
    DATA_DIR / "curated" / "pamplona-altsasu.json",
    DATA_DIR / "curated" / "enlace-altsasu-vitoria.json",
    DATA_DIR / "curated" / "llers-frontera-pertus.json",
    DATA_DIR / "curated" / "tortosa-l-aldea.json",
    DATA_DIR / "curated" / "salou-tarragona.json",
    DATA_DIR / "curated" / "portbou-iberico.json",
    DATA_DIR / "curated" / "portbou-estandar.json",
    DATA_DIR / "curated" / "lleida-la-pobla.json",
    DATA_DIR / "curated" / "badajoz-elvas.json",
    DATA_DIR / "curated" / "enlace-blancales-yeles.json",
    DATA_DIR / "curated" / "barcelona-sants-franca.json",
    DATA_DIR / "curated" / "sant-vicenc-vilafranca.json",
    DATA_DIR / "curated" / "hospitalet-sants.json",
    DATA_DIR / "curated" / "enlace-perales-del-rio.json",
    DATA_DIR / "curated" / "enlace-jesus-joaquin-sorolla.json",
    DATA_DIR / "curated" / "lleida-valls-sant-vicenc.json",
    DATA_DIR / "curated" / "la-plana-reus.json",
    DATA_DIR / "curated" / "reus-bif-vila-seca.json",
    DATA_DIR / "curated" / "zaragoza-delicias-miraflores.json",
    DATA_DIR / "curated" / "miraflores-caspe-reus.json",
    DATA_DIR / "curated" / "miraflores-tardienta-lleida.json",
    DATA_DIR / "curated" / "enlace-cambiador-zaragoza.json",
    DATA_DIR / "curated" / "enlace-cambiador-plasencia-de-jalon.json",
    DATA_DIR / "curated" / "enlace-espeluy.json",
    DATA_DIR / "curated" / "canfranc-huesca.json",
    DATA_DIR / "curated" / "zaragoza-teruel-sagunt.json",
    DATA_DIR / "curated" / "enlace-pasillo-verde.json",
    DATA_DIR / "curated" / "villalba-segovia.json",
    DATA_DIR / "curated" / "guadalajara-casetas.json",
    DATA_DIR / "curated" / "madrid-guadalajara.json",
    DATA_DIR / "curated" / "torralba-soria.json",
    DATA_DIR / "curated" / "valladolid-burgos.json",
    DATA_DIR / "curated" / "venta-de-banos-palencia.json",
    DATA_DIR / "curated" / "ramal-magaz.json",
    DATA_DIR / "curated" / "palencia-leon.json",
    DATA_DIR / "curated" / "enlace-cambiador-villamuriel.json",
    DATA_DIR / "curated" / "enlace-cambiador-burgos.json",
    DATA_DIR / "curated" / "enlace-cambiador-vilecha.json",
    DATA_DIR / "curated" / "enlace-cambiador-clasificacion.json",
    DATA_DIR / "curated" / "enlace-quintana-raneros.json",
    DATA_DIR / "curated" / "villabona-aviles.json",
    DATA_DIR / "curated" / "astorga-ponferrada.json",
    DATA_DIR / "curated" / "ponferrada-monforte.json",
    DATA_DIR / "curated" / "monforte-ourense.json",
    DATA_DIR / "curated" / "monforte-lugo-coruna.json",
    DATA_DIR / "curated" / "betanzos-ferrol.json",
    DATA_DIR / "curated" / "ferrol-ribadeo.json",
    DATA_DIR / "curated" / "ribadeo-pravia.json",
    DATA_DIR / "curated" / "pravia-trubia.json",
    DATA_DIR / "curated" / "oviedo-trubia.json",
    DATA_DIR / "curated" / "oviedo-llanes-santander.json",
    DATA_DIR / "curated" / "santander-bilbao-concordia.json",
    DATA_DIR / "curated" / "asuncion-aranguren.json",
    DATA_DIR / "curated" / "xativa-alcoi.json",
    DATA_DIR / "curated" / "bobadilla-ronda-algeciras.json",
    DATA_DIR / "curated" / "ourense-vigo-guixar.json",
    DATA_DIR / "curated" / "guillarei-tui.json",
    DATA_DIR / "curated" / "enlace-guillarei.json",
    DATA_DIR / "curated" / "angueira-vilagarcia.json",
    DATA_DIR / "curated" / "faxil-san-amaro.json",
    DATA_DIR / "curated" / "arcade-redondela.json",
    DATA_DIR / "curated" / "conv-ourense-santiago.json",
    DATA_DIR / "curated" / "medina-zamora-sanabria.json",
    DATA_DIR / "curated" / "caceres-valencia-de-alcantara.json",
    DATA_DIR / "curated" / "merida-zafra-los-rosales.json",
    DATA_DIR / "curated" / "zafra-huelva.json",
    DATA_DIR / "curated" / "cordoba-sevilla-convencional.json",
    DATA_DIR / "curated" / "ciudad-real-puertollano-merida.json",
    DATA_DIR / "curated" / "utrera-osuna-bobadilla.json",
    DATA_DIR / "curated" / "antequera-av-las-maravillas.json",
    DATA_DIR / "curated" / "enlace-cambiador-antequera.json",
    DATA_DIR / "curated" / "moreda-guadix-almeria.json",
    DATA_DIR / "curated" / "enlace-moreda.json",
    DATA_DIR / "curated" / "murcia-cartagena.json",
    DATA_DIR / "curated" / "alicante-elx-murcia.json",
    DATA_DIR / "curated" / "chinchilla-murcia.json",
    DATA_DIR / "curated" / "rampa-pajares.json",
    DATA_DIR / "curated" / "variante-olloniego.json",
    DATA_DIR / "curated" / "villallana-ujo.json",
    DATA_DIR / "curated" / "la-isla-san-nicolas.json",
    DATA_DIR / "curated" / "enlace-bif-la-isla.json",
    DATA_DIR / "curated" / "enlace-montijo-este.json",
    DATA_DIR / "curated" / "enlace-montijo-oeste.json",
    DATA_DIR / "curated" / "enlace-cambiador-majarabique.json",
    DATA_DIR / "curated" / "enlace-tunel-sol.json",
    DATA_DIR / "curated" / "bilbao-pasaia.json",
    DATA_DIR / "curated" / "pasaia-frontera-bidasoa.json",
    DATA_DIR / "curated" / "bobadilla-el-chorro-malaga.json",
    DATA_DIR / "curated" / "enlace-grisen.json",
    DATA_DIR / "curated" / "enlace-san-jeronimo.json",
]
SOURCES = DATA_DIR / "curated" / "sources.json"
#: Fichero de horarios fijo de las pruebas: el del 8 de noviembre de 2026, por su nombre. Los
#: recuentos que se comprueban son los suyos y no cambian aunque `sources.json` declare otros
#: ficheros más recientes para producción.
FEED = DATA_DIR / "raw" / "renfe" / "google_transit_av_ld_md_2026-11-08.zip"
FEED_SOURCE_ID = "renfe-gtfs-av-ld-md"
FEED_OPERATOR_ID = "renfe"
FEED_DATASET_ID = "renfe-gtfs-av-ld-md-2026-11-08"
#: Fichero de Ouigo España, descargado del Punto de Acceso Nacional el 12 de noviembre de 2026.
#: También es fijo y por su nombre. Sus paradas llevan el código UIC («0071» y el de Adif).
OUIGO_FEED = DATA_DIR / "raw" / "ouigo" / "gtfs_ouigo_2026-11-12.zip"
OUIGO_SOURCE_ID = "ouigo-gtfs-nap"
OUIGO_OPERATOR_ID = "ouigo"
OUIGO_DATASET_ID = "ouigo-gtfs-nap-2026-11-12"
OUIGO_STOP_ID_PREFIX = "0071"
OUIGO_PRODUCT = "Ouigo"


@pytest.fixture(scope="session")
def spec() -> NetworkSpec:
    return load_network_spec(SPEC)


@pytest.fixture(scope="session")
def built(spec: NetworkSpec) -> BuiltNetwork:
    return build_network(spec, DATA_DIR)


@pytest.fixture(scope="session")
def feed() -> GtfsFeed:
    return read_feed(FEED)


@pytest.fixture(scope="session")
def trenes_noviembre() -> GtfsFeed:
    """Misma edición que feed, tras separar los autobuses y las ofertas duplicadas."""
    config = next(f for f in load_feeds(SOURCES) if DATA_DIR / f.file == FEED)
    return read_feed(FEED, trip_changes=config.trip_changes)


@pytest.fixture(scope="session")
def ouigo_feed() -> GtfsFeed:
    return read_feed(OUIGO_FEED, stop_id_prefix=OUIGO_STOP_ID_PREFIX)


def database_url_for_tests() -> str | None:
    """URL de integración. En paralelo, cada proceso sustituye {worker} por su identificador."""
    url = os.environ.get("ONIEL_TEST_DATABASE_URL")
    worker = os.environ.get("PYTEST_XDIST_WORKER")
    if url and worker:
        if "{worker}" not in url:
            raise pytest.UsageError(
                "Incluye {worker} en ONIEL_TEST_DATABASE_URL para que cada proceso use su propia base."
            )
        return url.replace("{worker}", worker)
    return url


requires_db = pytest.mark.skipif(
    database_url_for_tests() is None,
    reason="define ONIEL_TEST_DATABASE_URL para las pruebas con PostgreSQL",
)


#: Lo que cuenta como una ida y vuelta a la base: cada llamada a uno de estos métodos de asyncpg.
_ROUND_TRIPS = ("execute", "executemany", "fetch", "fetchval", "fetchrow", "copy_records_to_table")


@contextmanager
def count_round_trips() -> Generator[Counter[str]]:
    """Cuenta, por método, las llamadas a la base que haga cualquier conexión dentro del bloque."""
    counts: Counter[str] = Counter()

    def counting(name: str) -> Any:
        original = getattr(asyncpg.Connection, name)

        async def call(self: asyncpg.Connection, *args: Any, **kwargs: Any) -> Any:
            counts[name] += 1
            return await original(self, *args, **kwargs)

        return call

    with pytest.MonkeyPatch.context() as patch:
        for name in _ROUND_TRIPS:
            patch.setattr(asyncpg.Connection, name, counting(name))
        yield counts
