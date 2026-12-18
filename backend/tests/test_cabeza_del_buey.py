"""Los regionales de la 520 comparten estación con la alta velocidad en Ciudad Real y Puertollano."""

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

LINEA = "ciudad-real-puertollano-merida"
LAV = "lav-madrid-sevilla"
COMPLETOS = {"18330", "18331", "18770", "18777"}
CABEZA = {"17803", "17806", "17812"}
VILLANUEVA = {"17801", "17810"}


@pytest.fixture(scope="module")
def redes() -> dict[str, BuiltNetwork]:
    return {
        k: build_network(load_network_spec(DATA_DIR / "curated" / f"{k}.json"), DATA_DIR)
        for k in (LINEA, LAV, "manzanares-ciudad-real", "ramal-merida")
    }


def test_dos_anchos_y_tres_tramos_de_electrificacion(redes: dict[str, BuiltNetwork]) -> None:
    linea = redes[LINEA]
    assert not linea.line.gaps_km
    assert linea.nodes[-1].km == pytest.approx(278.668, abs=0.003)
    for k in ("ciudad-real", "puertollano"):
        n, av = linea.node(k), redes[LAV].node(k)
        assert n.spec.shared and not av.spec.shared
        assert n.spec.position == av.spec.position
        # La referencia de la estación es única, con vías distintas para cada ancho.
        assert haversine_km((n.lon, n.lat), (av.lon, av.lat)) < 0.1
    tramos = linea.segments
    assert [s.max_speed_kmh for s in tramos] == [140] * 4 + [135] * 4 + [125] * 5 + [160] * 9
    assert [s.attributes["electrification"].value for s in tramos] == ["3 kV CC"] * 7 + [
        "Sin electrificar"
    ] * 14 + ["25 kV 50 Hz"]
    assert [s.attributes["bloqueo"].value for s in tramos] == ["bau"] + ["blau"] * 7 + [
        "bt"
    ] * 8 + ["blau"] * 6
    for i, s in enumerate(tramos):
        assert s.attributes["gauge"].value == "iberico"
        assert s.attributes["proteccion_tren"].value == "asfa"
        assert s.attributes["mando"].value == ("sin_ctc" if 8 <= i < 16 else "ctc")
        assert s.tracks == 1


@pytest.mark.parametrize("edicion", ["2026-11-08", "2026-12-18"])
def test_los_regionales_cortos_no_entran_en_puertollano(
    redes: dict[str, BuiltNetwork], edicion: str
) -> None:
    f = read_feed(DATA_DIR / f"raw/renfe/google_transit_av_ld_md_{edicion}.zip")
    regional = redes[LINEA]
    red = loaded_line(regional)
    otros = [loaded_line(r) for k, r in redes.items() if k != LINEA]
    viajes = select_trips_for_spec(f, regional.spec)
    tramos = [LineSegment(s.id, s.km_from, s.km_to) for s in regional.segments]
    assert {t.train_number for t in viajes} == COMPLETOS | CABEZA | VILLANUEVA
    for t in viajes:
        numero = t.train_number
        ida = numero in {"18330", "18770", "17806", "17810", "17812"}
        stops = [s.stop_id for s in t.stop_times]
        if not ida:
            stops.reverse()
        assert ("37200" in stops) == ("37300" in stops) == (numero in COMPLETOS)
        if numero in COMPLETOS:
            assert stops[stops.index("37200") + 1] == "37300"
        elif numero in CABEZA:
            assert stops[0] == "37311"
        else:
            assert stops[0] == "37406"
        llamadas = calls_for_trip(t, f, regional.spec, nodes=red.nodes, others=otros)
        pasos, estado = resolve_passes(calls_on_line(llamadas, None), red.nodes, tramos)
        assert estado == "completa"
        origen = 0 if numero in COMPLETOS else 12 if numero in CABEZA else 16
        assert Counter(p.segment_id for p in pasos) == Counter(
            s.id for s in regional.segments[origen:]
        )
        assert all(p.km_increasing is ida for p in pasos)
    if edicion == "2026-12-18":
        for d, cortos in [
            (date(2026, 12, 18), ["17801", "17803", "17806", "17810"]),
            (date(2026, 12, 19), ["17801", "17803", "17812"]),
            (date(2026, 12, 25), ["17803"]),
            (date(2027, 1, 6), ["17803", "17810", "17812"]),
            (date(2027, 1, 24), ["17803", "17810", "17812"]),
        ]:
            activos = [t.train_number for t in viajes if d in f.service_dates[t.service_id]]
            assert Counter(activos) == Counter([*COMPLETOS, *cortos]), d
