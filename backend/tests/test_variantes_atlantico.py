"""Los regionales por Padrón, Portela y Cesantes se separan de las vías rápidas."""

from collections import Counter

import pytest
from conftest import DATA_DIR

from oniel.geo import haversine_km
from oniel.gtfs.reader import GtfsFeed
from oniel.gtfs.trips import calls_for_trip, calls_on_line, route_for_trip, select_trips_for_spec
from oniel.network.build import BuiltNetwork, build_network
from oniel.network.spec import load_network_spec
from oniel.sim.passes import LineSegment, resolve_passes
from oniel.validate import loaded_line

PADRON = "angueira-vilagarcia"
PORTELA = "faxil-san-amaro"
CESANTES = "arcade-redondela"
EJE = "eje-atlantico"
MINO = "ourense-vigo-guixar"


@pytest.fixture(scope="module")
def redes() -> dict[str, BuiltNetwork]:
    return {
        k: build_network(load_network_spec(DATA_DIR / "curated" / (k + ".json")), DATA_DIR)
        for k in (PADRON, PORTELA, CESANTES, EJE, MINO)
    }


def test_las_tres_variantes_tienen_dos_extremos_y_una_via(redes: dict[str, BuiltNetwork]) -> None:
    for key, longitud, velocidades, inicio, fin in (
        (PADRON, 27.657, [135] * 4 + [80], 12.49, 25.293),
        (PORTELA, 4.253, [85, 85], 0, 0),
        (CESANTES, 7.418, [105] * 5 + [80], 0, 7.424),
    ):
        red = redes[key]
        assert not red.line.gaps_km
        assert red.length_km == pytest.approx(longitud, abs=0.001)
        assert all(s.tracks == 1 for s in red.segments)
        assert [s.max_speed_kmh for s in red.segments] == velocidades
        # Los ejes de vía de la línea principal y el regional se separan en
        # las estaciones. Se comprueban también los nodos compartidos.
        for i, base, separacion in ((0, EJE, inicio), (-1, MINO if key == CESANTES else EJE, fin)):
            punto = red.nodes[i]
            assert punto.spec.shared
            anclaje = next(
                s.coords[j]
                for s in redes[base].segments
                for j, n in ((0, s.from_node), (-1, s.to_node))
                if n.spec.id == punto.spec.id
            )
            assert haversine_km(anclaje, red.segments[i].coords[i]) * 1000 == pytest.approx(
                separacion, abs=0.01
            )
    assert redes[CESANTES].nodes[-1].spec.id == "aguja-redondela"
    assert "redondela" not in [n.spec.id for n in redes[CESANTES].nodes]
    assert {"23011", "23010", "23009"} == {
        n.spec.adif_code for n in redes[PADRON].nodes if n.spec.adif_code
    }


def test_cesantes_distingue_las_tres_zonas_de_traccion(redes: dict[str, BuiltNetwork]) -> None:
    assert [s.attributes["electrification"].value for s in redes[CESANTES].segments] == [
        "Sin electrificar"
    ] * 2 + ["25 kV 50 Hz"] * 2 + ["3 kV CC"] * 2


def test_todos_los_pasos_incluso_el_12484_sin_parada_en_cesantes(
    feed: GtfsFeed, redes: dict[str, BuiltNetwork]
) -> None:
    for key, viajes, numeros in ((PADRON, 66, 20), (PORTELA, 6, 2), (CESANTES, 49, 15)):
        red = redes[key]
        own = loaded_line(red)
        other = [loaded_line(line) for k, line in redes.items() if k != key]
        segmentos = [LineSegment(s.id, s.km_from, s.km_to) for s in red.segments]
        trips = select_trips_for_spec(feed, red.spec)
        assert len(trips) == viajes
        trenes = {t.train_number for t in trips}
        assert len(trenes) == numeros
        if key == PORTELA:
            assert trenes == {"12441", "12488"}
        if key == CESANTES:
            assert "12484" in trenes
            assert not any(
                s.stop_id == "23001"
                for t in trips
                if t.train_number == "12484"
                for s in t.stop_times
            )
        for t in trips:
            route = route_for_trip(red.spec, t)
            calls = calls_on_line(
                calls_for_trip(t, feed, red.spec, nodes=own.nodes, others=other, route=route), route
            )
            passes, resolution = resolve_passes(calls, own.nodes, segmentos)
            assert resolution == "completa"
            assert Counter(p.segment_id for p in passes) == Counter(s.id for s in red.segments)


def test_desde_coruna_no_se_repite_la_aguja_antes_de_llegar_a_padron(
    trenes_noviembre: GtfsFeed, redes: dict[str, BuiltNetwork]
) -> None:
    red = redes[MINO]
    local = loaded_line(red)
    otras = [loaded_line(line) for k, line in redes.items() if k != MINO]
    segmentos = [LineSegment(s.id, s.km_from, s.km_to) for s in red.segments]
    recuento: Counter[str] = Counter()
    for trip in select_trips_for_spec(trenes_noviembre, red.spec):
        ids = [s.stop_id for s in trip.stop_times]
        if "22308" not in ids:
            continue
        route = route_for_trip(red.spec, trip)
        calls = calls_on_line(
            calls_for_trip(
                trip, trenes_noviembre, red.spec, nodes=local.nodes, others=otras, route=route
            ),
            route,
        )
        pasos, resolucion = resolve_passes(calls, local.nodes, segmentos)
        assert resolucion == "completa"
        assert [s.segment_id for s in pasos] == [s.id for s in red.segments[-3:]]
        for s in pasos:
            assert s.kind == "estimado" and not s.later_passes
            assert s.enter_s is not None and s.exit_s is not None
            assert s.km_increasing == (ids.index("22300") < ids.index("22308"))
        recuento[trip.train_number] += 1
    assert sum(recuento.values()) == 49 and len(recuento) == 15
