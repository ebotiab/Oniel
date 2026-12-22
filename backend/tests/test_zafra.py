"""La 516, los viajes que terminan en Zafra y los trenes que sí pasan por Llerena."""

from collections import Counter
from datetime import date, timedelta

import pytest
from conftest import DATA_DIR

from oniel.gtfs.reader import read_feed
from oniel.gtfs.trips import calls_for_trip, calls_on_line, route_for_trip, select_trips_for_spec
from oniel.network.build import BuiltNetwork, build_network
from oniel.network.spec import load_network_spec
from oniel.sim.passes import LineSegment, resolve_passes
from oniel.validate import loaded_line

LINEA = "merida-zafra-los-rosales"
RAMAL = "ramal-merida"
PARADAS = [
    "37500",
    "40002",
    "40004",
    "40005",
    "40006",
    "40008",
    "40100",
    "40105",
    "40107",
    "40108",
    "40113",
    "40115",
    "40119",
    "40122",
    "50700",
]


@pytest.fixture(scope="module")
def redes() -> dict[str, BuiltNetwork]:
    return {
        k: build_network(load_network_spec(DATA_DIR / "curated" / f"{k}.json"), DATA_DIR)
        for k in (LINEA, RAMAL, "zafra-huelva")
    }


def test_de_merida_al_enlace_de_los_rosales_sin_anadir_paradas_de_cercanias(
    redes: dict[str, BuiltNetwork],
) -> None:
    regional = redes[LINEA]
    estacion = redes[RAMAL].node("merida")
    assert regional.segments[0].coords[0] == pytest.approx((estacion.lon, estacion.lat))
    assert not regional.line.gaps_km and not regional.line.joins_km
    assert regional.nodes[0].spec.shared and regional.nodes[0].km == pytest.approx(0)
    assert regional.nodes[-1].km == pytest.approx(204.722, abs=0.001)
    assert regional.spec.line.reference_length_km == 204.3
    assert estacion.spec.adif_code == PARADAS[0]
    assert [n.spec.adif_code for n in regional.nodes[1:] if n.spec.adif_code] == PARADAS[1:]
    assert [n.spec.id for n in regional.nodes[1:] if not n.spec.adif_code] == [
        "fin-catenaria-merida",
        "bif-zafra",
        "aguja-los-rosales",
    ]
    assert [s.max_speed_kmh for s in regional.segments] == [None] * 2 + [155] * 4 + [120] * 3 + [
        100
    ] * 8
    assert [s.attributes["electrification"].value for s in regional.segments] == ["25 kV 50 Hz"] + [
        "Sin electrificar"
    ] * 16
    for i, s in enumerate(regional.segments):
        assert s.tracks == 1 and s.attributes["gauge"].value == "iberico"
        assert s.attributes["proteccion_tren"].value == ("asfa" if i < 7 else "sin_dato_publicado")
        assert s.attributes["bloqueo"].value == ("blau" if i < 7 else "bt")
        assert s.attributes["mando"].value == ("ctc" if i < 7 else "sin_ctc")


@pytest.mark.parametrize("edicion", ["2026-11-08", "2026-12-18", "2026-12-19"])
def test_el_enlace_de_madrid_termina_en_zafra_y_los_regionales_llegan_en_tren_a_los_rosales(
    redes: dict[str, BuiltNetwork], edicion: str
) -> None:
    f = read_feed(DATA_DIR / f"raw/renfe/google_transit_av_ld_md_{edicion}.zip")
    regional = redes[LINEA]
    red = loaded_line(regional)
    viajes = select_trips_for_spec(f, regional.spec)
    tramos = [LineSegment(s.id, s.km_from, s.km_to) for s in regional.segments]
    numeros = {t.train_number for t in viajes}
    a_huelva = {"13086", "13087", "13089"}
    assert numeros == a_huelva | {
        "17815",
        "17817",
        "17823",
        "17902",
        "17907",
        "18773",
        "18775",
        "18779",
    }
    hacia_sevilla = {"17823", "17902", "18773", "18775"}
    completos = {"18773", "18775", "18779"}
    for t in viajes:
        numero = t.train_number
        ida = numero in hacia_sevilla or numero == "13086"
        regla = route_for_trip(regional.spec, t)
        assert (regla is not None) == (numero in ({"17902", "17907"} | a_huelva))
        llamadas = calls_for_trip(
            t,
            f,
            regional.spec,
            nodes=red.nodes,
            others=[loaded_line(redes[k]) for k in (RAMAL, "zafra-huelva")],
            route=regla,
        )
        pasos, estado = resolve_passes(calls_on_line(llamadas, regla), red.nodes, tramos)
        assert estado == "completa"
        esperados = regional.segments if numero in completos else regional.segments[:7]
        if numero in a_huelva:
            esperados = regional.segments[7:8]
        assert Counter(p.segment_id for p in pasos) == Counter(s.id for s in esperados)
        assert all(p.km_increasing is ida for p in pasos)
    if edicion in {"2026-12-18", "2026-12-19"}:
        inicio = date.fromisoformat(edicion)
        dias = [inicio + timedelta(days=i) for i in range((date(2027, 1, 24) - inicio).days + 1)]
        for d in dias:
            activos = Counter(t.train_number for t in viajes if d in f.service_dates[t.service_id])
            assert activos["17902"] == activos["17907"] == 1
            assert activos["18773"] + activos["18775"] == activos["18779"] == 1
            if d in {date(2026, 12, 25), date(2027, 1, 1)}:
                assert activos == Counter(["13086", "13089", "17902", "17907", "18775", "18779"])
