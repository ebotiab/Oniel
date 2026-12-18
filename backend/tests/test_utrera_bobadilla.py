"""Los regionales de Osuna y Málaga dejan la línea de Cádiz en la bifurcación Utrera."""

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

LINEA = "utrera-osuna-bobadilla"
CADIZ = "sevilla-cadiz"
LAV = "lav-cordoba-malaga"
MALAGA = {f"139{i:02}" for i in range(12)}
OSUNA = {"13051", "13052"}


@pytest.fixture(scope="module")
def redes() -> dict[str, BuiltNetwork]:
    return {
        k: build_network(load_network_spec(DATA_DIR / "curated" / f"{k}.json"), DATA_DIR)
        for k in (LINEA, CADIZ, LAV, "lav-antequera-granada")
    }


def test_separacion_en_utrera_y_acceso_a_los_andenes_de_antequera(
    redes: dict[str, BuiltNetwork],
) -> None:
    linea = redes[LINEA]
    assert not linea.line.gaps_km
    assert sum(linea.line.joins_km) < 0.012
    assert linea.nodes[-1].km == pytest.approx(123.154, abs=0.003)
    for k, otro in (("bif-utrera", CADIZ), ("antequera-santa-ana", LAV)):
        n, vecino = linea.node(k), redes[otro].node(k)
        assert n.spec.shared and not vecino.spec.shared
        assert n.spec.position == vecino.spec.position
        assert haversine_km((n.lon, n.lat), (vecino.lon, vecino.lat)) < 0.035
    tramos = linea.segments
    assert [t.max_speed_kmh for t in tramos] == [160] * 2 + [120] * 4 + [160] * 4 + [
        155,
        None,
        None,
        155,
        160,
    ]
    assert [t.attributes["bloqueo"].value for t in tramos] == ["bau"] * 3 + ["blau"] * 7 + [
        "bau"
    ] * 5
    assert all(t.attributes["gauge"].value == "iberico" for t in tramos)
    # Hilo de contacto en la entrada de Fuente de Piedra. La 460 hasta la aguja de
    # la 418 figura sin electrificar en el mapa 3 y la tramificación de Adif.
    assert [t.attributes["electrification"].value for t in tramos] == [
        *(["Sin electrificar"] * 9),
        "3 kV CC",
        "Sin electrificar",
        *(["3 kV CC"] * 4),
    ]
    assert tramos[10].attributes["electrification"].source_id == "adif-declaracion-red-2026-mapas"

    assert tramos[-4].source_id == tramos[-3].source_id == "osm-relation-11149219"
    assert tramos[-2].source_id == "osm-relation-20962536"
    assert "osm-way-227757224" in tramos[-1].other_geometry_source_ids


@pytest.mark.parametrize(
    "edicion", ["2026-11-08", "2026-11-12", "2026-11-17", "2026-12-16", "2026-12-17", "2026-12-18"]
)
def test_solo_los_de_malaga_siguen_desde_osuna_y_pasan_por_fuente_de_piedra(
    redes: dict[str, BuiltNetwork], edicion: str
) -> None:
    f = read_feed(DATA_DIR / f"raw/renfe/google_transit_av_ld_md_{edicion}.zip")
    regional = redes[LINEA]
    red = loaded_line(regional)
    otros = [loaded_line(r) for k, r in redes.items() if k != LINEA]
    viajes = select_trips_for_spec(f, regional.spec)
    assert {t.train_number for t in viajes} == MALAGA | OSUNA
    tramos = [LineSegment(s.id, s.km_from, s.km_to) for s in regional.segments]
    cadiz = redes[CADIZ]
    hacia_cadiz = loaded_line(cadiz)
    otros_cadiz = [loaded_line(r) for k, r in redes.items() if k != CADIZ]
    tramos_cadiz = [LineSegment(s.id, s.km_from, s.km_to) for s in cadiz.segments]
    for t in viajes:
        numero = t.train_number
        ida = int(numero) % 2 == 0
        llamadas = calls_for_trip(t, f, regional.spec, nodes=red.nodes, others=otros)
        pasos, estado = resolve_passes(calls_on_line(llamadas, None), red.nodes, tramos)
        assert estado == "completa"
        cuenta = 5 if numero in OSUNA else 15
        assert Counter(p.segment_id for p in pasos) == Counter(
            s.id for s in regional.segments[:cuenta]
        )
        assert all(p.km_increasing is ida for p in pasos)
        # Al repartir el tiempo entre Dos Hermanas y Arahal, ambos cálculos deben
        # situar el paso por la bifurcación de Utrera en el mismo instante.
        llamadas_cadiz = calls_for_trip(
            t, f, cadiz.spec, nodes=hacia_cadiz.nodes, others=otros_cadiz
        )
        pasos_cadiz, estado_cadiz = resolve_passes(
            calls_on_line(llamadas_cadiz, None), hacia_cadiz.nodes, tramos_cadiz
        )
        assert estado_cadiz == "completa"
        (entrada,) = [p for p in pasos_cadiz if p.segment_id.endswith(":bif-utrera")]
        (salida,) = [p for p in pasos if p.segment_id == tramos[0].id]
        por_cadiz = entrada.exit_s if ida else entrada.enter_s
        por_osuna = salida.enter_s if ida else salida.exit_s
        assert por_osuna is not None and por_cadiz is not None
        assert por_osuna == pytest.approx(por_cadiz, abs=0.001)
    if edicion == "2026-12-18":
        for fecha, esperados in [
            (date(2026, 12, 18), MALAGA | OSUNA),
            (date(2026, 12, 19), MALAGA - {"13906", "13907"}),
            (date(2026, 12, 24), MALAGA - {"13910", "13911"}),
            (date(2026, 12, 25), MALAGA - {"13900", "13901", "13906", "13907"}),
            (date(2027, 1, 24), MALAGA),
        ]:
            activos = [t.train_number for t in viajes if fecha in f.service_dates[t.service_id]]
            assert Counter(activos) == Counter(esperados), fecha
