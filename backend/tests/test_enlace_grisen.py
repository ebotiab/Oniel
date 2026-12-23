"""El enlace de Grisén a Cabañas de Ebro, por el que los trenes de Madrid llegan al Ebro."""

import json
from collections import Counter
from datetime import date

from conftest import DATA_DIR, SOURCES

from oniel.gtfs.reader import read_feed
from oniel.gtfs.trips import route_for_trip, select_trips_for_spec
from oniel.network.build import build_network
from oniel.network.spec import load_network_spec, load_sources

ENLACE = "enlace-grisen"
CAMBIADOR = "enlace-cambiador-plasencia-de-jalon"
JALON = "guadalajara-casetas"
EBRO = "zaragoza-castejon-logrono"
CALATAYUD = "70600"


def test_el_eje_de_adif_une_las_dos_estaciones() -> None:
    red = {
        k: build_network(load_network_spec(DATA_DIR / "curated" / f"{k}.json"), DATA_DIR)
        for k in (ENLACE, JALON, EBRO)
    }
    enlace = red[ENLACE]
    (tramo,) = enlace.segments
    assert enlace.spec.line.link_of == EBRO
    assert not enlace.line.gaps_km and not enlace.line.joins_km
    # Adif da 5.846 m; el eje dibujado y sus dos extremos suman algo más.
    assert enlace.spec.line.reference_length_km == 5.846
    assert 5.9 < tramo.length_km < 6.1
    for nodo, linea in (("grisen", JALON), ("cabanas-de-ebro", EBRO)):
        aqui = next(n for n in enlace.nodes if n.spec.id == nodo)
        alli = next(n for n in red[linea].nodes if n.spec.id == nodo)
        assert aqui.spec.shared and aqui.spec.position == alli.spec.position


def test_los_mapas_de_adif_dan_todos_los_atributos() -> None:
    spec = load_network_spec(DATA_DIR / "curated" / f"{ENLACE}.json")
    (tramo,) = build_network(spec, DATA_DIR).segments
    assert (tramo.tracks, tramo.max_speed_kmh) == (2, 160)
    esperados = {"proteccion_tren": "asfa", "bloqueo": "bab", "mando": "ctc"}
    for nombre, valor in esperados.items():
        assert tramo.attributes[nombre].value == valor
    assert {a.source_id for a in spec.attribute_sections} == {"adif-declaracion-red-2026-mapas"}
    assert "adif-tramos-v68" in {s.id for s in load_sources(SOURCES)}


def test_pasan_los_mismos_trenes_que_por_el_cambiador() -> None:
    """De la aguja a Grisén, por la línea de Calatayud, van solo los que cambian de ancho.

    Los demás viajes de esa línea son los de Calatayud a Zaragoza, que hoy van por carretera.
    """
    horario = read_feed(
        DATA_DIR / "raw/renfe/google_transit_av_ld_md_2026-12-23.zip",
        active_from=date(2026, 12, 23),
    )
    viajes = {}
    for nombre in (CAMBIADOR, JALON, ENLACE):
        spec = load_network_spec(DATA_DIR / "curated" / f"{nombre}.json")
        reglas = {
            t.trip_id: r.override.id
            for t in select_trips_for_spec(horario, spec)
            if (r := route_for_trip(spec, t))
        }
        assert len(Counter(reglas.values())) == 3
        viajes[nombre] = set(reglas)
    assert viajes[CAMBIADOR]
    assert viajes[CAMBIADOR] == viajes[JALON] == viajes[ENLACE]


def test_calatayud_es_la_estacion_de_alta_velocidad_para_estos_trenes() -> None:
    """En la línea del Jalón, Calatayud es un nodo; un tren que cambia de ancho no pasa por él."""
    spec = load_network_spec(DATA_DIR / "curated" / f"{JALON}.json")
    assert spec.stop_mappings[CALATAYUD].node == "calatayud"
    con_parada = [r for r in spec.route_overrides if CALATAYUD in r.consecutive_stop_ids]
    assert len(con_parada) == 2
    for regla in con_parada:
        assert regla.stop_mappings[CALATAYUD].exits == ["aguja-plasencia-de-jalon"]


def test_la_interrupcion_del_jalon_deja_libre_el_trecho_de_los_trenes_de_madrid() -> None:
    texto = (DATA_DIR / "curated" / "anotaciones.json").read_text(encoding="utf-8")
    datos = json.loads(texto)
    notas = datos if isinstance(datos, list) else next(v for v in datos.values() if type(v) is list)
    vigentes = {
        (a["from_node"], a["to_node"])
        for a in notas
        if a.get("line_id") == JALON and a["status"] == "vigente"
    }
    assert vigentes == {("guadalajara", "aguja-plasencia-de-jalon"), ("grisen", "casetas")}
