"""Los dos anchos y las dos formas de llegar desde Madrid al valle del Ebro."""

from collections import Counter
from datetime import date
from itertools import pairwise

from conftest import DATA_DIR, SOURCES

from oniel.gtfs.reader import read_feed
from oniel.gtfs.trips import route_for_trip, select_trips_for_spec
from oniel.network.build import build_network
from oniel.network.spec import load_network_spec, load_sources

ENLACE = "enlace-cambiador-plasencia-de-jalon"
LAV = "lav-madrid-barcelona"
JALON = "guadalajara-casetas"
BIF = "bif-plasencia-de-jalon"
AGUJA = "aguja-plasencia-de-jalon"
CAMBIO = "cambiador-plasencia-de-jalon"


def test_los_dos_extremos_enlazan_en_la_aguja_sin_prolongar_la_282() -> None:
    enlace, lav, via = [
        build_network(load_network_spec(DATA_DIR / "curated" / f"{k}.json"), DATA_DIR)
        for k in (ENLACE, LAV, JALON)
    ]
    entrada, unica, salida = enlace.segments
    assert enlace.spec.line.link_of == LAV
    assert enlace.spec.line.link_towards == "calatayud"
    assert not enlace.line.gaps_km and not enlace.line.joins_km
    assert lav.segments[5].to_node.spec.id == BIF
    assert (
        entrada.coords[0]
        == lav.segments[5].coords[-1]
        == lav.segments[6].coords[0]
        == (-1.2639277, 41.6755238)
    )
    assert entrada.coords[-1] == unica.coords[0] == (-1.23138, 41.6932018)
    assert unica.coords[-1] == salida.coords[0] == (-1.2280962, 41.696325)
    assert salida.from_node.spec.id == CAMBIO
    assert (
        salida.coords[-1]
        == via.segments[32].coords[-1]
        == via.segments[33].coords[0]
        == (-1.2208949, 41.7020179)
    )
    assert via.segments[32].to_node.spec.id == AGUJA
    assert via.segments[32].from_node.spec.id == "plasencia-de-jalon"
    assert via.segments[33].to_node.spec.id == "grisen"
    assert 3.818 < entrada.length_km + unica.length_km < 3.820
    assert 0.870 < salida.length_km < 0.872
    assert 1.785 < via.segments[32].length_km < 1.787
    assert 6.629 < via.segments[33].length_km < 6.631
    assert all(n.spec.id != CAMBIO for n in lav.nodes)


def test_las_dos_vias_confluyen_antes_de_cambiar_de_ancho() -> None:
    spec = load_network_spec(DATA_DIR / "curated" / f"{ENLACE}.json")
    enlace = build_network(spec, DATA_DIR)
    fuentes = {s.id: s for s in load_sources(SOURCES)}
    for parte in spec.line.geometry_source.parts:
        fuente = fuentes[parte.source_id]
        assert fuente.license == "ODbL 1.0"
        assert fuente.file == parte.file and (DATA_DIR / parte.file).is_file()
    assert [s.tracks for s in enlace.segments] == [2, 1, 1]
    for s, ancho, tension in zip(
        enlace.segments,
        ("estandar", "estandar", "iberico"),
        ("25 kV 50 Hz", "25 kV 50 Hz", "3 kV CC"),
        strict=True,
    ):
        assert s.attributes["gauge"].value == ancho
        assert s.attributes["electrification"].value == tension
        assert s.max_speed_kmh is None
        for k in ("proteccion_tren", "bloqueo", "mando"):
            assert s.attributes[k].value == "sin_dato_publicado"
            assert s.attributes[k].source_id == "adif-declaracion-red-2026-mapas"
    assert all(a.source_id in fuentes for a in spec.attribute_sections)


def test_las_tres_secuencias_excluyen_delicias_y_no_duplican_logrono() -> None:
    inicio = date(2026, 12, 19)
    horario = read_feed(
        DATA_DIR / "raw/renfe/google_transit_av_ld_md_2026-12-19.zip", active_from=inicio
    )
    enlace = load_network_spec(DATA_DIR / "curated" / f"{ENLACE}.json")
    lav = load_network_spec(DATA_DIR / "curated" / f"{LAV}.json")
    previstas = {
        ("60000", "81202"): 107,
        ("81202", "60000"): 98,
        ("70600", "81202"): 66,
        ("81202", "70600"): 53,
        ("80100", "70600"): 25,
    }
    por_par: Counter[tuple[str, str]] = Counter()
    servicios: Counter[tuple[date, str]] = Counter()
    seleccionados = {t.trip_id for t in select_trips_for_spec(horario, enlace)}
    admitidos = {frozenset(x) for x in previstas}
    for t in horario.trips.values():
        paradas = [p.stop_id for p in t.stop_times]
        pares = [par for par in pairwise(paradas) if frozenset(par) in admitidos]
        assert (t.trip_id in seleccionados) == bool(pares)
        if not pares:
            continue
        (par,) = pares
        assert not {"04040", "70705", "70706", "70800"}.intersection(paradas)
        assert t.product == "Intercity"
        regla = route_for_trip(enlace, t)
        origen = route_for_trip(lav, t)
        assert regla is not None and origen is not None
        assert regla.override.consecutive_stop_ids == origen.override.consecutive_stop_ids
        for d in horario.service_dates[t.service_id]:
            por_par[par] += 1
            servicios[d, t.train_number] += 1
    assert por_par == previstas
    assert set(servicios.values()) == {1}
    assert len(servicios) == 349
    assert len({d for d, _ in servicios}) == 37
    assert len({n for _, n in servicios}) == 20
    assert {n for d, n in servicios if d == inicio} == {
        "00600",
        "00603",
        "00606",
        "00613",
        "00757",
        "00764",
    }
    assert sum(1 for _, n in servicios if n in {"00757", "00752", "00764", "00772"}) == 72
