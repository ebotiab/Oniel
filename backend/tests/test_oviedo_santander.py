"""Los regionales entre Oviedo, Llanes y Santander y las dos salidas de vía métrica."""

from collections import Counter
from datetime import date

import pytest
from conftest import DATA_DIR

from oniel.gtfs.reader import read_feed
from oniel.gtfs.trips import calls_for_trip, calls_on_line, select_trips_for_spec
from oniel.network.build import BuiltNetwork, build_network
from oniel.network.spec import load_network_spec
from oniel.sim.passes import LineSegment, resolve_passes
from oniel.validate import loaded_line

COSTA = "oviedo-llanes-santander"
CORTOS = {"71820", "71821", "71822", "71823"}
LARGOS = {"71831", "71833", "71850", "71852"}
HACIA_EL_ESTE = {"71821", "71823", "71831", "71833"}


@pytest.fixture(scope="module")
def red() -> BuiltNetwork:
    return build_network(load_network_spec(DATA_DIR / f"curated/{COSTA}.json"), DATA_DIR)


def test_la_costa_tiene_dos_tramos_de_via_doble_y_dos_con_catenaria(red: BuiltNetwork) -> None:
    tramos = red.segments
    assert len(tramos) == 53
    assert round(tramos[-1].km_to, 3) == 215.089
    assert not red.line.gaps_km
    assert len(red.line.joins_km) == 1 and red.line.joins_km[0] < 0.005
    assert [red.nodes[i].spec.id for i in (0, 7, 30, 39, 50, 52, 53)] == [
        "oviedo",
        "la-carrera-de-siero",
        "ribadesella",
        "llanes",
        "cabezon-de-la-sal",
        "torrelavega-centro",
        "santander",
    ]
    assert [s.attributes["tracks"].value for s in tramos] == [2] * 7 + [1] * 45 + [2]
    assert [s.attributes["electrification"].value for s in tramos] == ["1,5 kV CC"] * 30 + [
        "Sin electrificar"
    ] * 20 + ["1,5 kV CC"] * 3
    assert {s.attributes["proteccion_tren"].value for s in tramos} == {"asfa"}
    assert {s.attributes["gauge"].value for s in tramos} == {"metrico"}
    assert [s.attributes["bloqueo"].value for s in tramos[19:50]] == ["bt"] * 31
    assert tramos[51].attributes["bloqueo"].value == "bau"
    assert [s.max_speed_kmh for s in tramos] == [100] * 6 + [80] * 15 + [60] * 10 + [70] * 8 + [
        80
    ] * 7 + [70] * 4 + [100] * 3


@pytest.mark.parametrize(
    "edicion", ["2026-11-08", "2026-11-12", "2026-11-17", "2026-12-16", "2026-12-17", "2026-12-18"]
)
def test_sin_abreviar_el_trayecto_cuando_se_saltan_paradas(red: BuiltNetwork, edicion: str) -> None:
    f = read_feed(DATA_DIR / f"raw/renfe/google_transit_av_ld_md_{edicion}.zip")
    linea = loaded_line(red)
    tramos = [LineSegment(s.id, s.km_from, s.km_to) for s in red.segments]
    trenes = select_trips_for_spec(f, red.spec)
    assert {t.train_number for t in trenes} == CORTOS | LARGOS
    dias: dict[date, set[str]] = {}
    for t in trenes:
        assert t.product == "Regional"
        este = t.train_number in HACIA_EL_ESTE
        largo = t.train_number in LARGOS
        paradas = [s.stop_id for s in t.stop_times]
        if not este:
            paradas.reverse()
        assert (paradas[0], paradas[-1]) == ("15211", "14223" if largo else "05571")
        assert len(paradas) == (46 if largo else 40)
        assert ("15217" in paradas) is not largo
        for dia in f.service_dates[t.service_id]:
            numeros = dias.setdefault(dia, set())
            assert t.train_number not in numeros
            numeros.add(t.train_number)
        llamadas = calls_for_trip(t, f, red.spec, nodes=linea.nodes, others=[])
        pasos, estado = resolve_passes(calls_on_line(llamadas, None), linea.nodes, tramos)
        assert estado == "completa"
        assert {p.segment_id for p in pasos} == {s.id for s in red.segments[: 53 if largo else 39]}
        assert all(len(p.visits) == 1 and p.km_increasing is este for p in pasos)
    if edicion == "2026-12-18":
        assert (min(dias), max(dias), len(dias)) == (date(2026, 12, 17), date(2027, 1, 24), 39)
        assert Counter(n for nums in dias.values() for n in nums) == {
            "71820": 37,
            "71821": 24,
            "71822": 24,
            "71823": 37,
            "71831": 37,
            "71833": 39,
            "71850": 37,
            "71852": 39,
        }
