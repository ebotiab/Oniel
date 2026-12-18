"""Paradas de la 512 y accesos compartidos en Zafra y Huelva, en ambos sentidos."""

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

LINEA = "zafra-huelva"
ZAFRA = "merida-zafra-los-rosales"
HUELVA = "sevilla-huelva"
PARADAS = [
    "42005",
    "42006",
    "42008",
    "42009",
    "42012",
    "42013",
    "42015",
    "42016",
    "42018",
    "42019",
    "42020",
]


@pytest.fixture(scope="module")
def redes() -> dict[str, BuiltNetwork]:
    return {
        k: build_network(load_network_spec(DATA_DIR / "curated" / f"{k}.json"), DATA_DIR)
        for k in (LINEA, ZAFRA, HUELVA)
    }


def test_las_agujas_no_duplican_la_entrada_en_las_dos_terminales(
    redes: dict[str, BuiltNetwork],
) -> None:
    linea = redes[LINEA]
    assert not linea.line.gaps_km
    assert [n.spec.adif_code for n in linea.nodes[1:-1]] == PARADAS
    assert linea.nodes[-1].km == pytest.approx(182.499, abs=0.003)
    # Las dos bocas se leen en OSM. El trazado subterráneo es el de Adif.
    tunel = linea.line.part_spans[1]
    assert tunel.source_id == "adif-tramos-v68"
    assert tunel.km_from == pytest.approx(94.437, abs=0.002)
    assert tunel.km_to == pytest.approx(95.812, abs=0.002)
    for sitio, v, extremo, punto in [("bif-zafra", ZAFRA, 0, 0), ("aguja-huelva", HUELVA, -1, -1)]:
        n = redes[v].node(sitio)
        assert not n.spec.shared and linea.node(sitio).spec.shared
        assert linea.segments[extremo].coords[punto] == (n.lon, n.lat)
    assert redes[HUELVA].segments[-1].id == "sevilla-huelva:aguja-huelva:huelva"
    assert [s.max_speed_kmh for s in linea.segments] == [120] + [100] * 6 + [115] * 5
    for s in linea.segments:
        assert s.tracks == 1
        assert s.attributes["electrification"].value == "Sin electrificar"
        assert s.attributes["gauge"].value == "iberico"
        assert s.attributes["bloqueo"].value == "bt"
        assert s.attributes["mando"].value == "sin_ctc"
        assert s.attributes["proteccion_tren"].value == "sin_dato_publicado"


@pytest.mark.parametrize("edicion", ["2026-11-08", "2026-12-18"])
def test_los_regionales_parciales_giran_en_jabugo_y_solo_los_de_zafra_usan_la_salida_comun(
    redes: dict[str, BuiltNetwork], edicion: str
) -> None:
    f = read_feed(DATA_DIR / f"raw/renfe/google_transit_av_ld_md_{edicion}.zip")
    regional = redes[LINEA]
    red = loaded_line(regional)
    otros = [loaded_line(redes[k]) for k in (ZAFRA, HUELVA)]
    viajes = select_trips_for_spec(f, regional.spec)
    tramos = [LineSegment(s.id, s.km_from, s.km_to) for s in regional.segments]
    assert {t.train_number for t in viajes} == {"13084", "13086", "13087", "13089"}
    for t in viajes:
        numero = t.train_number
        ida = numero in {"13084", "13086"}
        stops = [s.stop_id for s in t.stop_times]
        if not ida:
            stops.reverse()
        assert stops[-1] == "43019" and stops[0] in {"40100", "42008"}
        completa = stops[0] == "40100"
        if numero == "13084":
            assert not completa
        elif numero in {"13086", "13087"}:
            assert completa
        if edicion == "2026-12-18":
            assert ("42016" in stops) == (numero in {"13084", "13089"})
            assert ("42019" in stops) == ("42018" in stops) == ("42016" in stops)
        llamadas = calls_for_trip(t, f, regional.spec, nodes=red.nodes, others=otros)
        pasos, estado = resolve_passes(calls_on_line(llamadas, None), red.nodes, tramos)
        assert estado == "completa"
        esperados = regional.segments if completa else regional.segments[3:]
        assert Counter(p.segment_id for p in pasos) == Counter(s.id for s in esperados)
        assert all(p.km_increasing is ida for p in pasos)
        assert (route_for_trip(redes[ZAFRA].spec, t) is not None) == completa
        regla = route_for_trip(redes[HUELVA].spec, t)
        assert regla and regla.override.id == "regionales-de-zafra-y-jabugo"
    if edicion == "2026-12-18":
        inicio = date(2026, 12, 18)
        for i in range(38):
            d = inicio + timedelta(days=i)
            activos = [t for t in viajes if d in f.service_dates[t.service_id]]
            numeros = ["13089"]
            if d.weekday() != 5 and d not in (date(2026, 12, 25), date(2027, 1, 1)):
                numeros.append("13084")
            if d.weekday() >= 4:
                numeros.append("13086")
            if d.weekday() >= 5:
                numeros.append("13087")
            assert Counter(t.train_number for t in activos) == Counter(numeros), d
            (vuelta,) = [t for t in activos if t.train_number == "13089"]
            assert (vuelta.stop_times[-1].stop_id == "40100") == (d.weekday() == 4)
