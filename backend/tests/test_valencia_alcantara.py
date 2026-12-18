"""El regional extremeño acaba en Valencia de Alcántara, antes de la frontera."""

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

LINEA = "caceres-valencia-de-alcantara"
LAV = "lav-plasencia-badajoz"
PARADAS = ["35400", "35402", "35405", "35406"]


@pytest.fixture(scope="module")
def redes() -> dict[str, BuiltNetwork]:
    return {
        k: build_network(load_network_spec(DATA_DIR / "curated" / f"{k}.json"), DATA_DIR)
        for k in (LINEA, LAV)
    }


def test_la_502_sale_de_caceres_y_termina_en_la_ultima_parada_espanola(
    redes: dict[str, BuiltNetwork],
) -> None:
    regional = redes[LINEA]
    estacion = redes[LAV].node("caceres")
    assert regional.segments[0].coords[0] == pytest.approx((estacion.lon, estacion.lat))
    assert not regional.line.gaps_km and not regional.line.joins_km
    assert regional.nodes[0].spec.shared and regional.nodes[0].km == pytest.approx(0)
    assert regional.nodes[-1].km == pytest.approx(87.471, abs=0.001)
    assert regional.spec.line.reference_length_km == 87.2
    assert regional.nodes[1].spec.kind == "referencia"
    assert [n.spec.adif_code for n in regional.nodes[2:]] == PARADAS[1:]
    assert [s.max_speed_kmh for s in regional.segments] == [80, 90, 90, 75]
    assert [s.attributes["electrification"].value for s in regional.segments] == ["25 kV 50 Hz"] + [
        "Sin electrificar"
    ] * 3
    for s in regional.segments:
        assert s.tracks == 1 and s.attributes["gauge"].value == "iberico"
        assert s.attributes["proteccion_tren"].value == "asfa"
        assert s.attributes["bloqueo"].value == "bt"
        assert s.attributes["mando"].value == "sin_ctc"


def test_ida_y_vuelta_los_miercoles_viernes_y_domingos_incluidos_los_festivos(
    redes: dict[str, BuiltNetwork],
) -> None:
    f = read_feed(DATA_DIR / "raw/renfe/google_transit_av_ld_md_2026-12-18.zip")
    regional = redes[LINEA]
    red = loaded_line(regional)
    viajes = select_trips_for_spec(f, regional.spec)
    tramos = [LineSegment(s.id, s.km_from, s.km_to) for s in regional.segments]
    assert Counter(t.train_number for t in viajes) == {"17028": 2, "17029": 2}
    inicio = date(2026, 12, 18)
    dias = [inicio + timedelta(days=i) for i in range((date(2027, 1, 24) - inicio).days + 1)]
    activos = Counter(d for d in dias if d.weekday() in (2, 4, 6))
    assert activos[date(2026, 12, 25)] == activos[date(2027, 1, 1)] == 1
    for numero in ("17028", "17029"):
        # El día 17 lo rige la entrega anterior, que ya está en el histórico.
        dias_servicio = Counter(
            d
            for t in viajes
            if t.train_number == numero
            for d in f.service_dates[t.service_id]
            if d >= inicio
        )
        assert dias_servicio == activos
    for t in viajes:
        ida = t.train_number == "17028"
        assert [s.stop_id for s in t.stop_times] == (PARADAS if ida else PARADAS[::-1])
        regla = route_for_trip(regional.spec, t)
        llamadas = calls_for_trip(
            t, f, regional.spec, nodes=red.nodes, others=[loaded_line(redes[LAV])], route=regla
        )
        pasos, estado = resolve_passes(calls_on_line(llamadas, regla), red.nodes, tramos)
        assert estado == "completa"
        assert Counter(p.segment_id for p in pasos) == Counter(s.id for s in regional.segments)
        assert all(p.km_increasing is ida for p in pasos)
