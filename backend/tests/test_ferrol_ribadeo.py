"""La 740 comparte estación con la 804 en Ferrol, con vías de distinto ancho."""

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

COSTA = "ferrol-ribadeo"
INTERIOR = "betanzos-ferrol"
FERROL = {"71800", "71802", "71830", "71832"}
RIBADEO = {"71801", "71803", "71811", "71813"}


@pytest.fixture(scope="module")
def redes() -> dict[str, BuiltNetwork]:
    return {
        k: build_network(load_network_spec(DATA_DIR / "curated" / f"{k}.json"), DATA_DIR)
        for k in (COSTA, INTERIOR)
    }


def test_ferrol_es_una_sola_estacion_con_dos_anchos(redes: dict[str, BuiltNetwork]) -> None:
    costa, otra = redes[COSTA], redes[INTERIOR]
    f = costa.nodes[0].spec
    assert f.id == otra.nodes[-1].spec.id == "ferrol"
    assert f.shared and not otra.nodes[-1].spec.shared
    assert otra.nodes[-1].spec.details["track_groups"] == {INTERIOR: "iberico", COSTA: "metrico"}
    assert costa.spec.line.gauge_mm == 1000
    assert otra.spec.line.gauge_mm == 1668
    assert not costa.line.gaps_km
    assert not costa.line.joins_km  # Los siete tramos de Adif se leen en una pieza.
    assert len(costa.nodes) == 52
    assert costa.nodes[23].spec.id == "ortigueira"
    assert [n.spec.id for n in costa.nodes[31:33]] == ["viveiro", "viveiro-apeadero"]
    assert costa.nodes[-1].spec.adif_code == "05193"
    tramos = costa.segments
    assert 145.5 < tramos[-1].km_to < 145.7
    assert {t.attributes["gauge"].value for t in tramos} == {"metrico"}
    assert {t.attributes["tracks"].value for t in tramos} == {1}
    assert {t.attributes["proteccion_tren"].value for t in tramos} == {"asfa"}
    assert [t.attributes["bloqueo"].value for t in tramos] == ["bau"] * 23 + ["bt"] * 28
    assert [t.attributes["mando"].value for t in tramos] == ["ctc"] * 23 + ["sin_ctc"] * 28
    assert Counter(t.max_speed_kmh for t in tramos) == {80: 32, 70: 15, 60: 4}


@pytest.mark.parametrize(
    "edicion", ["2026-11-08", "2026-11-12", "2026-11-17", "2026-12-16", "2026-12-17", "2026-12-18"]
)
def test_cada_regional_recorre_una_vez_la_parte_de_la_costa_que_le_corresponde(
    redes: dict[str, BuiltNetwork], edicion: str
) -> None:
    f = read_feed(DATA_DIR / f"raw/renfe/google_transit_av_ld_md_{edicion}.zip")
    costa = redes[COSTA]
    red, otra = loaded_line(costa), loaded_line(redes[INTERIOR])
    viajes = select_trips_for_spec(f, costa.spec)
    assert {t.train_number for t in viajes} == FERROL | RIBADEO
    assert {t.product for t in viajes} == {"Regional"}
    assert not {t.trip_id for t in viajes} & {
        t.trip_id for t in select_trips_for_spec(f, redes[INTERIOR].spec)
    }
    tramos = [LineSegment(s.id, s.km_from, s.km_to) for s in costa.segments]
    dias: dict[date, dict[str, tuple[str, str]]] = {}
    for t in viajes:
        llamadas = calls_for_trip(t, f, costa.spec, nodes=red.nodes, others=[otra])
        pasos, estado = resolve_passes(calls_on_line(llamadas, None), red.nodes, tramos)
        assert estado == "completa"
        assert all(c.node_id is not None or c.exit_node_ids == ("ribadeo",) for c in llamadas)
        extremos = (t.stop_times[0].stop_id, t.stop_times[-1].stop_id)
        hacia_ribadeo = t.train_number in RIBADEO
        assert extremos[0 if hacia_ribadeo else 1] == "21010"
        assert "05193" in extremos or "15211" in extremos
        esperados = tramos
        assert Counter(p.segment_id for p in pasos) == Counter(q.id for q in esperados)
        assert all(p.km_increasing is hacia_ribadeo for p in pasos)
        for dia in f.service_dates[t.service_id]:
            salidas = dias.setdefault(dia, {})
            assert t.train_number not in salidas
            salidas[t.train_number] = extremos
    if edicion != "2026-12-18":
        return
    assert len(dias) == 39
    assert sum(map(len, dias.values())) == 308
    for dia, trenes in dias.items():
        noche = dia in {date(2026, 12, 24), date(2026, 12, 31)}
        navidad = dia == date(2026, 12, 25)
        enero = dia == date(2027, 1, 1)
        faltan = {"71803"} if noche else {"71800"} if navidad or enero else set()
        assert set(trenes) == (FERROL | RIBADEO) - faltan
        assert not any("05139" in e for e in trenes.values())
        oviedo = {"71811", "71813", "71830", "71832"}
        if noche:
            oviedo -= {"71813", "71832"}
        if navidad or enero:
            oviedo -= {"71811", "71830"}
        assert {n for n, e in trenes.items() if "15211" in e} == oviedo


def test_el_71800_parcial_de_enero_coincide_con_la_c1_y_no_se_suma_al_regional(
    redes: dict[str, BuiltNetwork],
) -> None:
    f = read_feed(DATA_DIR / "raw/renfe/google_transit_av_ld_md_2026-12-18.zip")
    numero = [t for t in f.trips.values() if t.train_number == "71800"]
    (local,) = [t for t in numero if t.stop_times[0].stop_id == "05139"]
    assert local.stop_times[-1].stop_id == "21010" and len(local.stop_times) == 24
    assert f.service_dates[local.service_id] == {date(2027, 1, 1)}
    long_ids = {t.trip_id for t in select_trips_for_spec(f, redes[COSTA].spec)}
    assert local.trip_id not in long_ids
    assert {t.trip_id for t in numero if t.stop_times[0].stop_id == "05193"} <= long_ids
