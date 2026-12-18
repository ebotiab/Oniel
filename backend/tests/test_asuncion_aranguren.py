"""Los regionales de León a Bilbao enlazan dos líneas en Aranguren."""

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

ROBLA = "asuncion-aranguren"
COSTA = "santander-bilbao-concordia"


@pytest.fixture(scope="module")
def red() -> BuiltNetwork:
    return build_network(load_network_spec(DATA_DIR / f"curated/{ROBLA}.json"), DATA_DIR)


def test_via_unica_y_enlace_con_las_vias_metricas_en_aranguren(red: BuiltNetwork) -> None:
    tramos = red.segments
    assert len(tramos) == 50
    assert round(tramos[-1].km_to, 3) == 309.126
    assert not red.line.gaps_km and not red.line.joins_km
    assert [red.nodes[i].spec.id for i in [0, 6, 15, 23, 43, 44, 49, 50]] == [
        "la-asuncion-universidad",
        "cistierna",
        "guardo",
        "mataporquera",
        "la-calzada-balmaseda",
        "balmaseda",
        "aranguren-apeadero",
        "aranguren",
    ]
    assert red.nodes[43].spec.kind == "referencia"
    assert {s.attributes["tracks"].value for s in tramos} == {1}
    assert {s.attributes["gauge"].value for s in tramos} == {"metrico"}
    assert [s.attributes["electrification"].value for s in tramos] == ["Sin electrificar"] * 43 + [
        "1,5 kV CC"
    ] * 7
    assert [s.attributes["bloqueo"].value for s in tramos] == ["bau"] * 6 + ["blau"] * 9 + [
        "bt"
    ] * 29 + ["sin_dato_publicado"] * 6
    assert [s.attributes["mando"].value for s in tramos] == ["ctc"] * 15 + ["sin_ctc"] * 29 + [
        "sin_dato_publicado"
    ] * 6
    assert Counter(s.max_speed_kmh for s in tramos) == {
        None: 16,
        40: 2,
        50: 14,
        60: 4,
        70: 12,
        80: 2,
    }


@pytest.mark.parametrize(
    "edicion", ["2026-11-08", "2026-11-12", "2026-11-17", "2026-12-16", "2026-12-17", "2026-12-18"]
)
def test_dos_sentidos_y_paradas_distintas_sin_autobus_ni_trenes_locales(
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
    costa = build_network(load_network_spec(DATA_DIR / f"curated/{COSTA}.json"), DATA_DIR)
    trenes = select_trips_for_spec(f, red.spec)
    assert {t.train_number for t in trenes} == {"71876", "71891"}
    dias: Counter[tuple[date, str]] = Counter()
    for t in trenes:
        assert t.product == "Regional"
        este = t.train_number == "71891"
        paradas = [x.stop_id for x in t.stop_times]
        if not este:
            paradas.reverse()
        assert paradas[0] == "05803" and paradas[-1] == "05451" and "05778" not in paradas
        assert paradas.count("05473") == 1
        via = [n.spec.adif_code for n in red.nodes if n.spec.kind == "estacion"]
        # Los nodos compartidos declaran el código en su línea de origen.
        via[23] = "14200"
        via[-1] = "05473"
        if este:
            via = [p for p in via if p not in {"05477", "05479", "05481"}]
        assert paradas[: paradas.index("05473") + 1] == via
        assert len(paradas) == (54 if este else 63)
        dias.update((d, t.train_number) for d in f.service_dates[t.service_id])
        total = 0
        for red_parcial, otro, inicio in [(red, costa, 0), (costa, red, 25)]:
            nodos = loaded_line(red_parcial).nodes
            llamadas = calls_for_trip(
                t, f, red_parcial.spec, nodes=nodos, others=[loaded_line(otro)]
            )
            secciones = red_parcial.segments
            pasos, estado = resolve_passes(
                calls_on_line(llamadas, None),
                nodos,
                [LineSegment(s.id, s.km_from, s.km_to) for s in secciones],
            )
            assert estado == "completa"
            assert {p.segment_id for p in pasos} == {s.id for s in secciones[inicio:]}
            assert all(p.km_increasing is este and len(p.visits) == 1 for p in pasos)
            total += len(pasos)
        assert total == 63
    assert set(dias.values()) == {1}
    if edicion == "2026-12-18":
        vigencia = {d for d, n in dias}
        assert (min(vigencia), max(vigencia), len(vigencia), len(dias)) == (
            date(2026, 12, 18),
            date(2027, 1, 24),
            38,
            76,
        )
