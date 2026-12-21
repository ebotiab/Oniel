"""De Ribadeo a Oviedo, con inversión en Trubia y una sola entrada al andén."""

import json
from collections import Counter
from datetime import date

import pytest
from conftest import DATA_DIR

from oniel.gtfs.reader import read_feed
from oniel.gtfs.trips import calls_for_trip, calls_on_line, select_trips_for_spec
from oniel.network.build import BuiltNetwork, build_network, trace_osm_relation
from oniel.network.spec import load_network_spec
from oniel.sim.passes import LineSegment, resolve_passes
from oniel.validate import loaded_line

COSTA = "ribadeo-pravia"
NALON = "pravia-trubia"
CAPITAL = "oviedo-trubia"
HACIA_OVIEDO = {"71811", "71813"}
HACIA_FERROL = {"71830", "71832"}
RAMALES = (COSTA, NALON, CAPITAL)


@pytest.fixture(scope="module")
def redes() -> dict[str, BuiltNetwork]:
    return {
        k: build_network(load_network_spec(DATA_DIR / "curated" / f"{k}.json"), DATA_DIR)
        for k in (*RAMALES, "ferrol-ribadeo", "leon-oviedo-gijon")
    }


def test_del_eo_al_nalon_y_la_entrada_comun_en_trubia(redes: dict[str, BuiltNetwork]) -> None:
    costa, nalon, capital = [redes[k] for k in RAMALES]
    for red, n, km in zip(
        (costa, nalon, capital), (35, 9, 9), (122.940, 28.384, 12.070), strict=True
    ):
        assert len(red.segments) == n
        assert round(red.segments[-1].km_to, 3) == km
        assert not red.line.gaps_km and not red.line.joins_km
        assert {t.attributes["tracks"].value for t in red.segments} == {1}
        assert {t.attributes["gauge"].value for t in red.segments} == {"metrico"}
        assert {t.attributes["proteccion_tren"].value for t in red.segments} == {"asfa"}
    assert [n.spec.id for n in costa.nodes[3:5]] == ["castropol", "las-campas-de-castropol"]
    assert [n.spec.adif_code for n in costa.nodes[3:5]] == ["05299", "05297"]
    assert [n.spec.id for n in costa.nodes[29:32]] == ["villademar", "cudillero", "el-pito-pinera"]
    assert [t.attributes["electrification"].value for t in costa.segments] == [
        "Sin electrificar"
    ] * 30 + ["1,5 kV CC"] * 5
    assert {
        t.attributes["electrification"].value for r in (nalon, capital) for t in r.segments
    } == {"1,5 kV CC"}
    assert capital.segments[0].max_speed_kmh is None
    assert Counter(t.max_speed_kmh for t in costa.segments) == {60: 12, 70: 22, 80: 1}
    assert capital.nodes[0].spec.id == "oviedo" and capital.nodes[0].spec.shared
    estacion = next(n.spec for n in redes["leon-oviedo-gijon"].nodes if n.spec.id == "oviedo")
    assert estacion.details["track_groups"] == {
        CAPITAL: "metrico",
        "oviedo-llanes-santander": "metrico",
        "leon-oviedo-gijon": "iberico",
    }
    assert nalon.nodes[-1].spec.shared
    assert nalon.nodes[-1].spec.id == capital.nodes[-2].spec.id == "aguja-trubia"
    assert capital.nodes[-1].spec.id == "trubia"
    assert capital.nodes[-3].spec.adif_code == "05308"
    assert all(n.spec.adif_code != "05308" for n in nalon.nodes)
    assert [t.id for r in (nalon, capital) for t in r.segments if t.id.endswith(":trubia")] == [
        "oviedo-trubia:aguja-trubia:trubia"
    ]


@pytest.mark.parametrize(
    "edicion", ["2026-11-08", "2026-11-12", "2026-11-17", "2026-12-16", "2026-12-17", "2026-12-18"]
)
def test_las_dos_visitas_separadas_por_la_parada_en_trubia(
    redes: dict[str, BuiltNetwork], edicion: str
) -> None:
    f = read_feed(DATA_DIR / f"raw/renfe/google_transit_av_ld_md_{edicion}.zip")
    nodos = {k: loaded_line(r) for k, r in redes.items()}
    costa = {
        t.trip_id
        for t in select_trips_for_spec(f, redes["ferrol-ribadeo"].spec)
        if "15211" in (t.stop_times[0].stop_id, t.stop_times[-1].stop_id)
    }
    assert costa
    for k in RAMALES:
        red = redes[k]
        otras = [z for j, z in nodos.items() if j != k]
        linea = nodos[k]
        tramos = [LineSegment(s.id, s.km_from, s.km_to) for s in red.segments]
        trenes = select_trips_for_spec(f, red.spec)
        assert {t.trip_id for t in trenes} == costa
        dias: dict[date, set[str]] = {}
        for t in trenes:
            assert t.product == "Regional"
            ida = t.train_number in HACIA_OVIEDO
            assert (t.stop_times[0].stop_id, t.stop_times[-1].stop_id) == (
                ("21010", "15211") if ida else ("15211", "21010")
            )
            for dia in f.service_dates[t.service_id]:
                numeros = dias.setdefault(dia, set())
                assert t.train_number not in numeros
                numeros.add(t.train_number)
            llamadas = calls_for_trip(t, f, red.spec, nodes=linea.nodes, others=otras)
            pasos, estado = resolve_passes(calls_on_line(llamadas, None), linea.nodes, tramos)
            assert estado == "completa"
            assert {p.segment_id for p in pasos} == {s.id for s in red.segments}
            for paso in pasos:
                if paso.segment_id == "oviedo-trubia:aguja-trubia:trubia":
                    entrada, salida = paso.visits
                    assert entrada.km_increasing and salida.km_increasing is False
                    assert entrada.exit_s is not None and salida.enter_s is not None
                    assert salida.enter_s - entrada.exit_s == 300
                else:
                    assert len(paso.visits) == 1
                    assert paso.km_increasing is (not ida if k == CAPITAL else ida)
        if edicion == "2026-12-18":
            assert len(dias) == 39
            assert sum(map(len, dias.values())) == 148
            for dia, numeros in dias.items():
                if dia in (date(2026, 12, 24), date(2026, 12, 31)):
                    assert numeros == {"71811", "71830"}
                elif dia in (date(2026, 12, 25), date(2027, 1, 1)):
                    assert numeros == {"71813", "71832"}
                else:
                    assert numeros == HACIA_OVIEDO | HACIA_FERROL


def test_el_regional_cambia_de_linea_antes_de_parar_en_pravia(
    redes: dict[str, BuiltNetwork],
) -> None:
    llegada = redes[COSTA].segments[-1]
    salida = redes[NALON].segments[0]
    parada = (-6.1107367, 43.4911457)
    assert llegada.coords[-1] == salida.coords[0] == parada
    assert llegada.to_node.spec.adif_code == "05325"
    assert llegada.other_geometry_source_ids == [
        f"osm-way-{k}" for k in (1208798759, 360407500, 360407490, 507098345)
    ]
    assert salida.other_geometry_source_ids == ["osm-way-232313654"]
    a, b, c = (-6.1122308, 43.49246), (-6.1114378, 43.4917824), (-6.1112553, 43.4915805)
    assert llegada.coords.index(a) < llegada.coords.index(b) < llegada.coords.index(c)
    assert (-6.1095493, 43.4901946) in salida.coords
    assert (-6.1106848, 43.4912439) not in llegada.coords  # Parada de la 750.


def test_una_via_metrica_exige_identificador_y_ancho_explicitos() -> None:
    raw = json.loads((DATA_DIR / "raw/osm/via_360407490_pravia_2026-12-20.json").read_text())
    a, b = (-6.1114378, 43.4917824), (-6.1112553, 43.4915805)
    ida = trace_osm_relation(raw, None, a, b, way_id=360407490)
    vuelta = trace_osm_relation(raw, None, b, a, way_id=360407490)
    assert ida.polyline.coords == vuelta.polyline.coords[::-1]
    (via,) = [e for e in raw["elements"] if e["type"] == "way"]
    for cambio in ({"gauge": "1067"}, {"gauge": "1000", "railway": "construction"}):
        via["tags"].update(cambio)
        with pytest.raises(ValueError, match="No se identifica"):
            trace_osm_relation(raw, None, a, b, way_id=360407490)
