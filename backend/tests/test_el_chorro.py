"""El itinerario de los regionales de Málaga conserva la entrada de superficie."""

from collections import Counter
from datetime import date

import pytest
from conftest import DATA_DIR

from oniel.geo import haversine_km
from oniel.gtfs.reader import read_feed
from oniel.gtfs.trips import calls_for_trip, calls_on_line, select_trips_for_spec
from oniel.network.build import BuiltNetwork, build_network
from oniel.network.spec import load_network_spec
from oniel.sim.passes import LineSegment, resolve_passes
from oniel.validate import loaded_line

LINEA = "bobadilla-el-chorro-malaga"
OSUNA = "utrera-osuna-bobadilla"
LAV = "lav-cordoba-malaga"
MALAGA = {f"139{i:02}" for i in range(12)}


@pytest.fixture(scope="module")
def redes() -> dict[str, BuiltNetwork]:
    return {
        k: build_network(load_network_spec(DATA_DIR / "curated" / f"{k}.json"), DATA_DIR)
        for k in (LINEA, OSUNA, LAV, "sevilla-cadiz")
    }


def test_desde_bobadilla_hasta_la_superficie_de_maria_zambrano(
    redes: dict[str, BuiltNetwork],
) -> None:
    red = redes[LINEA]
    assert not red.line.gaps_km
    assert sum(red.line.joins_km) < 0.001
    assert red.nodes[-1].km == pytest.approx(69.160, abs=0.002)
    assert red.segments[0].km_to == pytest.approx(19.935, abs=0.002)
    assert red.segments[0].source_id == "adif-tramos-v68"
    assert red.segments[0].other_geometry_source_ids == ["osm-relation-11149219"]
    assert red.segments[0].coords[0] == redes[OSUNA].segments[-1].coords[-1]
    assert red.segments[-1].coords[-1] == pytest.approx((-4.4331899, 36.7109921), abs=1e-7)
    assert red.node("malaga-maria-zambrano").spec.shared
    terminal = redes[LAV].node("malaga-maria-zambrano")
    assert terminal.spec.details["track_groups"] == {LAV: "estandar", LINEA: "iberico"}
    assert haversine_km((terminal.lon, terminal.lat), red.segments[-1].coords[-1]) < 0.13
    assert [
        n.spec.adif_code for n in red.nodes if not n.spec.shared and n.spec.kind == "estacion"
    ] == ["54403", "54404", "54405"]
    tramos = red.segments
    assert [t.max_speed_kmh for t in tramos] == [160] * 4 + [50, None]
    assert [t.attributes["tracks"].value for t in tramos] == [1] * 4 + [2] * 2
    assert [t.attributes["bloqueo"].value for t in tramos] == ["bau"] * 4 + ["bab"] * 2
    assert {t.attributes["gauge"].value for t in tramos} == {"iberico"}
    assert {t.attributes["electrification"].value for t in tramos} == {"3 kV CC"}
    assert tramos[-2].source_id == "osm-relation-11155171"
    assert {tramos[-1].source_id, *tramos[-1].other_geometry_source_ids} == {
        "osm-way-23161428",
        "osm-way-184367863",
        "osm-way-185127043",
    }


@pytest.mark.parametrize(
    "edicion", ["2026-11-08", "2026-11-12", "2026-11-17", "2026-12-16", "2026-12-17", "2026-12-18"]
)
def test_los_doce_regionales_atraviesan_todos_los_tramos_incluso_sin_parada(
    redes: dict[str, BuiltNetwork], edicion: str
) -> None:
    f = read_feed(DATA_DIR / f"raw/renfe/google_transit_av_ld_md_{edicion}.zip")
    regional = redes[LINEA]
    red = loaded_line(regional)
    otros = [loaded_line(r) for k, r in redes.items() if k != LINEA]
    viajes = select_trips_for_spec(f, regional.spec)
    assert {t.train_number for t in viajes} == MALAGA
    tramos = [LineSegment(s.id, s.km_from, s.km_to) for s in regional.segments]
    for t in viajes:
        numero = t.train_number
        ida = int(numero) % 2 == 0
        llamadas = calls_for_trip(t, f, regional.spec, nodes=red.nodes, others=otros)
        pasos, estado = resolve_passes(calls_on_line(llamadas, None), red.nodes, tramos)
        assert estado == "completa"
        if edicion == "2026-12-18":
            paradas = {s.stop_id for s in t.stop_times} & {"54403", "54404", "54405"}
            assert bool(paradas) == (numero not in {"13901", "13910", "13911"})
            if "54404" in paradas:
                assert "54403" in paradas
        assert not numero.startswith(("103", "104", "389"))
        assert Counter(p.segment_id for p in pasos) == Counter(s.id for s in regional.segments)
        assert all(p.km_increasing is ida for p in pasos)
        # Bobadilla es una parada comercial. La espera se limita al intervalo
        # comprendido entre la llegada y la salida del horario.
        (parada,) = [s for s in t.stop_times if s.stop_id == "54400"]
        (al_sur,) = [s for s in pasos if s.segment_id == tramos[0].id]
        osuna = redes[OSUNA]
        norte = loaded_line(osuna)
        llamadas_norte = calls_for_trip(
            t,
            f,
            osuna.spec,
            nodes=norte.nodes,
            others=[loaded_line(r) for k, r in redes.items() if k != OSUNA],
        )
        pasos_norte, estado_norte = resolve_passes(
            calls_on_line(llamadas_norte, None),
            norte.nodes,
            [LineSegment(s.id, s.km_from, s.km_to) for s in osuna.segments],
        )
        assert estado_norte == "completa"
        (al_norte,) = [s for s in pasos_norte if s.segment_id == osuna.segments[-1].id]
        previo, siguiente = (al_norte, al_sur) if ida else (al_sur, al_norte)
        assert previo.exit_s == parada.arrival_s
        assert siguiente.enter_s == parada.departure_s
    if edicion == "2026-12-18":
        for fecha, esperados in [
            (date(2026, 12, 18), MALAGA),
            (date(2026, 12, 19), MALAGA - {"13906", "13907"}),
            (date(2026, 12, 24), MALAGA - {"13910", "13911"}),
            (date(2026, 12, 25), MALAGA - {"13900", "13901", "13906", "13907"}),
            (date(2027, 1, 24), MALAGA),
        ]:
            activos = [t.train_number for t in viajes if fecha in f.service_dates[t.service_id]]
            assert Counter(activos) == Counter(esperados), fecha
