"""La 780 de Santander a Bilbao y los regionales de León desde Aranguren."""

from collections import Counter
from datetime import date

import pytest
from conftest import DATA_DIR, SOURCES

from oniel.gtfs.reader import read_feed
from oniel.gtfs.trips import calls_for_trip, calls_on_line, select_trips_for_spec
from oniel.network.build import BuiltNetwork, build_network
from oniel.network.spec import load_feeds, load_network_spec
from oniel.sim.passes import LineSegment, resolve_passes
from oniel.validate import loaded_line

COSTA = "santander-bilbao-concordia"
DESDE_SANTANDER = {"71851", "71853", "71855"}
DESDE_BILBAO = {"71870", "71872", "71874"}
LEON = {"71876", "71891"}
VISPERAS = {date(2026, 12, 24), date(2026, 12, 31)}


@pytest.fixture(scope="module")
def red() -> BuiltNetwork:
    return build_network(load_network_spec(DATA_DIR / f"curated/{COSTA}.json"), DATA_DIR)


def test_via_unica_desde_la_cantabrica_y_sin_catenaria_de_orejo_a_karrantza(
    red: BuiltNetwork,
) -> None:
    tramos = red.segments
    assert len(tramos) == 38
    assert round(tramos[-1].km_to, 3) == 118.239
    assert not red.line.gaps_km
    assert len(red.line.joins_km) == 1 and red.line.joins_km[0] < 0.005
    assert [red.nodes[i].spec.id for i in (0, 6, 8, 17, 20, 25, 38)] == [
        "santander",
        "la-cantabrica",
        "orejo",
        "marron",
        "karrantza",
        "aranguren",
        "bilbao-la-concordia",
    ]
    assert red.nodes[6].spec.kind != "estacion"
    assert [s.attributes["tracks"].value for s in tramos] == [2] * 6 + [1] * 19 + [2] * 13
    assert [s.attributes["electrification"].value for s in tramos] == ["1,5 kV CC"] * 8 + [
        "Sin electrificar"
    ] * 12 + ["1,5 kV CC"] * 18
    assert {s.attributes["proteccion_tren"].value for s in tramos} == {"asfa"}
    assert {s.attributes["gauge"].value for s in tramos} == {"metrico"}


@pytest.mark.parametrize(
    "edicion", ["2026-11-08", "2026-11-12", "2026-11-17", "2026-12-16", "2026-12-17", "2026-12-18"]
)
def test_por_aranguren_los_de_leon_y_en_nochebuena_y_nochevieja_dos_recorridos_cortos(
    red: BuiltNetwork, edicion: str
) -> None:
    ficha = next(
        f
        for f in load_feeds(SOURCES)
        if f.source_id == "renfe-gtfs-av-ld-md" and f.retrieved_on == date.fromisoformat(edicion)
    )
    f = read_feed(
        DATA_DIR / ficha.file, trip_changes=ficha.trip_changes, active_from=ficha.active_from
    )
    linea = loaded_line(red)
    tramos = [LineSegment(s.id, s.km_from, s.km_to) for s in red.segments]
    trenes = select_trips_for_spec(f, red.spec)
    assert {t.train_number for t in trenes} == DESDE_SANTANDER | DESDE_BILBAO | LEON
    dias: dict[date, set[str]] = {}
    cortos: Counter[str] = Counter()
    for t in trenes:
        assert t.product == "Regional"
        numero = t.train_number
        este = numero in DESDE_SANTANDER or numero == "71891"
        paradas = [s.stop_id for s in t.stop_times]
        if not este:
            paradas.reverse()
        fechas = set(f.service_dates[t.service_id])
        if numero in LEON:
            assert (paradas[0], paradas[-1]) == ("05803", "05451")
            assert "05778" not in paradas
            assert len(paradas) == (63 if numero == "71876" else 54)
            intervalo = slice(25, 38)
        elif paradas[-1] == "05687":
            assert numero == "71855" and fechas <= VISPERAS
            assert paradas[0] == "14223"
            intervalo = slice(0, 17)
            cortos[numero] += len(fechas)
        elif paradas[0] == "05497":
            assert numero == "71874" and fechas <= VISPERAS
            assert paradas[-1] == "05451"
            intervalo = slice(20, 38)
            cortos[numero] += len(fechas)
        else:
            assert (paradas[0], paradas[-1]) == ("14223", "05451")
            assert len(paradas) == (31 if numero == "71851" else 32)
            intervalo = slice(0, 38)
        for dia in fechas:
            numeros = dias.setdefault(dia, set())
            assert numero not in numeros
            numeros.add(numero)
        llamadas = calls_for_trip(t, f, red.spec, nodes=linea.nodes, others=[])
        pasos, estado = resolve_passes(calls_on_line(llamadas, None), linea.nodes, tramos)
        assert estado == "completa"
        assert {p.segment_id for p in pasos} == {s.id for s in red.segments[intervalo]}
        assert all(len(p.visits) == 1 and p.km_increasing is este for p in pasos)
    if edicion == "2026-12-18":
        # El archivo empieza el 17. Desde el día 18 prevalece esta edición.
        assert (min(dias), max(dias), len(dias)) == (date(2026, 12, 18), date(2027, 1, 24), 38)
        assert cortos == {"71855": 2, "71874": 2}
        assert Counter(n for nums in dias.values() for n in nums) == {
            "71851": 36,
            "71853": 38,
            "71855": 38,
            "71870": 36,
            "71872": 38,
            "71874": 38,
            "71876": 38,
            "71891": 38,
        }
