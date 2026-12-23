"""Pasos del material de ancho variable por Los Naranjos en ambos sentidos."""

import json
from collections import Counter
from itertools import pairwise
from pathlib import Path

import pytest
from conftest import DATA_DIR, SOURCES

from oniel.gtfs.reader import GtfsFeed, GtfsTrip, read_feed
from oniel.gtfs.trips import (
    LoadedLine,
    calls_for_trip,
    calls_on_line,
    route_for_trip,
    select_trips_for_spec,
)
from oniel.network.build import build_network
from oniel.network.spec import load_feeds, load_network_spec
from oniel.sim.passes import SegmentPass, resolve_passes
from oniel.validate import loaded_line, validate_all

LAV = "lav-madrid-sevilla"
ENLACE = "enlace-cambiador-majarabique"
CONVENCIONAL = "cordoba-sevilla-convencional"
HUELVA = "sevilla-huelva"
CADIZ = "sevilla-cadiz"
RAMAL = "enlace-san-jeronimo"


@pytest.fixture(scope="module")
def lineas() -> dict[str, LoadedLine]:
    return {
        name: loaded_line(
            build_network(load_network_spec(DATA_DIR / "curated" / f"{name}.json"), DATA_DIR)
        )
        for name in (LAV, ENLACE, CONVENCIONAL, HUELVA, CADIZ, RAMAL)
    }


@pytest.fixture(scope="module")
def horario() -> GtfsFeed:
    config = next(
        f for f in load_feeds(SOURCES) if f.file.endswith("google_transit_av_ld_md_2026-12-19.zip")
    )
    return read_feed(
        DATA_DIR / config.file, trip_changes=config.trip_changes, active_from=config.active_from
    )


def pasos(
    lineas: dict[str, LoadedLine], horario: GtfsFeed, viaje: GtfsTrip, nombre: str
) -> tuple[list[SegmentPass], str]:
    linea = lineas[nombre]
    regla = route_for_trip(linea.spec, viaje)
    paradas = calls_for_trip(
        viaje,
        horario,
        linea.spec,
        nodes=linea.nodes,
        others=[v for k, v in lineas.items() if k != nombre],
        route=regla,
    )
    tramos, estado = resolve_passes(
        calls_on_line(paradas, regla),
        linea.nodes,
        linea.segments,
        unresolved_between_nodes=regla.override.unresolved_between_nodes if regla else None,
    )
    return [p for tramo in tramos for p in tramo.visits], estado


def test_por_el_cambiador_se_cuentan_los_trenes_de_cadiz_y_de_huelva(
    lineas: dict[str, LoadedLine],
    horario: GtfsFeed,
) -> None:
    trenes = select_trips_for_spec(horario, lineas[ENLACE].spec)
    assert len(trenes) == 22
    assert Counter(t.train_number for t in trenes for _ in horario.service_dates[t.service_id]) == {
        "02074": 35,
        "02075": 35,
        "02124": 37,
        "02135": 37,
        "02164": 37,
        "02165": 19,
        "02175": 35,
        "02375": 37,
        "02384": 35,
        "02494": 37,
    }
    assert (
        len({(t.train_number, d) for t in trenes for d in horario.service_dates[t.service_id]})
        == 344
    )


@pytest.mark.parametrize(
    "numero", ["02074", "02075", "02124", "02135", "02164", "02165", "02175", "02375", "02494"]
)
def test_una_sola_hora_por_aguja(
    lineas: dict[str, LoadedLine], horario: GtfsFeed, numero: str
) -> None:
    variantes = [t for t in horario.trips.values() if t.train_number == numero]
    assert variantes
    for viaje in variantes:
        sur = viaje.stop_times[0].stop_id == "60000"
        directo = numero in {"02164", "02175"}
        huelva = numero in {"02375", "02494"}
        # Los de Huelva visitan dos veces la zona de Los Naranjos. Para el
        # enlace se usa solo el paso que une la LAV con la estación de Sevilla.
        cadena = [LAV, ENLACE, CONVENCIONAL, HUELVA]
        nudos = ["majarabique", "aguja-los-naranjos", "bif-los-naranjos"]
        if directo:
            cadena.append(CADIZ)
            nudos.append("sevilla-santa-justa")
        visitas = {}
        for nombre in cadena:
            lista, estado = pasos(lineas, horario, viaje, nombre)
            assert estado == "completa"
            visitas[nombre] = lista
        assert len(visitas[ENLACE]) == 3
        assert len(visitas[CONVENCIONAL]) == 1
        assert not any(
            p.segment_id.endswith(":majarabique:sevilla-santa-justa") for p in visitas[LAV]
        )
        assert all(p.km_increasing == sur for p in visitas[ENLACE])
        assert sum(
            p.segment_id.endswith(":sevilla-santa-justa:bif-los-naranjos") for p in visitas[HUELVA]
        ) == (2 if huelva else 1)
        for j, nodo in enumerate(nudos):
            izq, der = cadena[j : j + 2]
            if not sur:
                izq, der = der, izq
            horas = []
            for llega, nombre in [(True, izq), (False, der)]:
                en_nudo = []
                for p in visitas[nombre]:
                    # Al invertir la marcha en Santa Justa se vuelve a pasar por
                    # Los Naranjos, esta vez entre la estación y San Jerónimo.
                    if (
                        nombre == HUELVA
                        and nodo == "bif-los-naranjos"
                        and not p.segment_id.endswith(":sevilla-santa-justa:bif-los-naranjos")
                    ):
                        continue
                    _, inicio, fin = p.segment_id.split(":")
                    if not p.km_increasing:
                        inicio, fin = fin, inicio
                    if (fin if llega else inicio) == nodo:
                        en_nudo.append(p.exit_s if llega else p.enter_s)
                assert len(en_nudo) == 1 and en_nudo[0] is not None, (viaje.trip_id, nombre, nodo)
                horas.append(en_nudo[0])
            assert horas[0] == pytest.approx(horas[1], abs=1e-6), (viaje.trip_id, nodo)


def test_huelva_sin_parada_en_sevilla_sale_del_cambiador_por_san_jeronimo(
    lineas: dict[str, LoadedLine],
    horario: GtfsFeed,
) -> None:
    trenes = [t for t in horario.trips.values() if t.train_number == "02384"]
    assert sum(len(horario.service_dates[t.service_id]) for t in trenes) == 35
    assert {t.trip_id for t in select_trips_for_spec(horario, lineas[RAMAL].spec)} == {
        t.trip_id for t in trenes
    }
    for tren in trenes:
        assert route_for_trip(lineas[CONVENCIONAL].spec, tren) is None
        recorrido = []
        for nombre in (LAV, ENLACE, RAMAL, HUELVA):
            tramos, estado = pasos(lineas, horario, tren, nombre)
            assert estado == "completa"
            assert all(p.km_increasing for p in tramos)
            recorrido += tramos
        ids = [p.segment_id.split(":", 1)[1] for p in recorrido]
        assert not any("sevilla-santa-justa" in t or "los-naranjos" in t for t in ids)
        ramal = ids.index("bif-san-jeronimo-cambiador:bif-san-jeronimo")
        assert ids[ramal - 1].endswith(":bif-san-jeronimo-cambiador")
        assert ids[ramal + 1] == "bif-san-jeronimo:bif-cartuja"
        for antes, despues in pairwise(recorrido[ramal - 1 : ramal + 2]):
            assert antes.exit_s == pytest.approx(despues.enter_s, abs=1), tren.trip_id


def test_el_tiempo_de_viaje_no_deja_entrar_en_santa_justa(horario: GtfsFeed) -> None:
    """Entre Córdoba y La Palma del Condado, el directo tarda bastante menos que el que entra."""
    minutos: dict[str, set[int]] = {}
    for tren in horario.trips.values():
        horas = {s.stop_id: s for s in tren.stop_times}
        if not {"50500", "43011"} <= set(horas) or tren.train_number not in {
            "02384",
            "02494",
            "02375",
        }:
            continue
        orden = sorted((horas["50500"], horas["43011"]), key=lambda s: s.arrival_s)
        total = orden[1].arrival_s - orden[0].departure_s
        if parada := horas.get("51003"):
            total -= parada.departure_s - parada.arrival_s
        minutos.setdefault(tren.train_number, set()).add(total // 60)
    assert minutos == {"02384": {114}, "02494": {134}, "02375": {122}}


@pytest.mark.parametrize(
    ("estacion", "valida"), [("sevilla-santa-justa", True), ("la-palma-del-condado", False)]
)
def test_la_estacion_del_ramal_tiene_que_ser_comun_a_sus_dos_brazos(
    tmp_path: Path, estacion: str, valida: bool
) -> None:
    datos = json.loads((DATA_DIR / "curated" / f"{RAMAL}.json").read_text(encoding="utf-8"))
    datos["line"]["link_reversal_at"] = estacion
    ficha = tmp_path / f"{RAMAL}.json"
    ficha.write_text(json.dumps(datos), encoding="utf-8")
    config = next(
        f for f in load_feeds(SOURCES) if f.file.endswith("google_transit_av_ld_md_2026-12-19.zip")
    )
    otras = [DATA_DIR / "curated" / f"{n}.json" for n in (LAV, ENLACE, CONVENCIONAL, HUELVA)]
    informe = validate_all(ficha, DATA_DIR / config.file, DATA_DIR, otras, require_rules=False)
    avisos = [p for p in informe["problems"] if "estación común" in p]
    assert bool(avisos) is not valida
