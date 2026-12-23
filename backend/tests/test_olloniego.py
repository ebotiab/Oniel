"""Una posición identifica un itinerario en una fecha, nunca todas las ventas del tren."""

import csv
import datetime as dt
import gzip
import json
import math
from collections import Counter, defaultdict
from dataclasses import replace
from itertools import pairwise
from zoneinfo import ZoneInfo

import pytest
from conftest import DATA_DIR

from oniel.gtfs.importer import _ParallelPass, _separate_observed_days, _TripPlan
from oniel.gtfs.reader import GtfsFeed, GtfsTrip
from oniel.network.build import build_network
from oniel.network.spec import load_network_spec, load_sources
from oniel.sim.passes import SegmentPass

DIA = dt.date(2026, 12, 18)
OTRO = DIA + dt.timedelta(days=1)
RECTA = "leon-oviedo-gijon:padrun-sur:padrun-norte"
ARCO = "variante-olloniego:padrun-sur:padrun-norte"
TUNEL = "leon-oviedo-gijon:desvio-villallana:ujo-sur"
ARCHIVO = "renfe-asturias-valfiguer-20261223"
MADRID = ZoneInfo("Europe/Madrid")
HACIA_LEON = {"04060", "04080", "04110", "04140", "04170", "04190", "04200", "04280", "37190"}
OBS = _ParallelPass(RECTA, ARCO, "renfe-132-18-04060")


def _horario(*fechas: dt.date) -> tuple[dict[str, _TripPlan], GtfsFeed]:
    trip = GtfsTrip("viaje", "ruta", "laborable", "04060", "AVE")
    plan = _TripPlan(
        trip,
        [],
        passes=[SegmentPass(RECTA, "estimado", 1200, 1550, 42, 45, False, "Paso intermedio")],
    )
    return {"viaje": plan}, GtfsFeed(
        "Renfe", {}, {"viaje": trip}, {"laborable": set(fechas)}, DIA, OTRO
    )


def test_los_dos_trazados_unen_los_mismos_extremos_y_solo_se_mide_la_parte_separada() -> None:
    spec = load_network_spec(DATA_DIR / "curated/variante-olloniego.json")
    line = build_network(spec, DATA_DIR)
    assert [s.id for s in line.segments] == [ARCO]
    assert all(n.spec.shared and n.offset_m < 5 and n.spec.kind == "referencia" for n in line.nodes)
    assert line.line.polyline.length_km == pytest.approx(3.929, abs=0.001)
    assert line.segments[0].tracks == 1
    assert line.segments[0].max_speed_kmh == 130
    assert "15207" not in spec.stop_mappings


def test_las_capturas_de_tiempo_real_corresponden_al_tren_y_al_dia() -> None:
    fuentes = {s.id: s for s in load_sources(DATA_DIR / "curated/sources.json")}
    for clave, tomas, viaje in [
        ("132-18-04060", 3, "0406012026-12-17"),
        ("132-18-04170", 7, "0417012026-12-18"),
        ("132-19-04110", 4, "0411012026-12-18"),
        ("132-20-04140", 6, "0414012026-12-20"),
        ("130-19-04280", 4, "0428012026-12-18"),
        ("130-19-04110", 3, "0411012026-12-18"),
        ("130-19-04140", 5, "0414012026-12-19+0414022026-12-19+0414032026-12-19"),
        ("130-20-04110", 5, "0411012026-12-19"),
        ("130-20-04140", 5, "0414012026-12-20"),
    ]:
        _, numero_dia, tren = clave.split("-")
        dia = dt.date(2026, 12, int(numero_dia))
        assert tren in HACIA_LEON
        archivo = fuentes[f"renfe-{clave}"].file
        assert archivo
        capturas = json.loads((DATA_DIR / archivo).read_text())
        assert len(capturas) == tomas
        for captura in capturas:
            assert dt.datetime.fromisoformat(captura["consulta"]).date() == dia
            assert _dia(captura["header"]["timestamp"]) == dia
            vehiculos = captura["entity"]
            assert {v["id"] for v in vehiculos} == {"VP_" + tren}
            assert "+".join(v["vehicle"]["trip"]["tripId"] for v in vehiculos) == viaje


def _dia(segundos: str) -> dt.date:
    return dt.datetime.fromtimestamp(int(segundos), MADRID).date()


@pytest.mark.parametrize(
    ("linea", "original", "secuencias", "hacia_oviedo"),
    [
        (
            "variante-olloniego",
            RECTA,
            [["15211", "15203"], ["15211", "15122"], ["15211", "15100"]],
            {("04091", "11-09"), ("04121", "11-13"), ("04121", "11-14")}
            | {("04181", "11-13"), ("04181", "12-05")},
        ),
        (
            "villallana-ujo",
            TUNEL,
            [["15211", "15122"], ["15211", "15100"], ["15203", "15122"], ["15203", "15100"]],
            {("04091", "11-26")},
        ),
    ],
)
def test_la_via_habitual_vale_hacia_leon_y_hacia_oviedo_solo_en_sus_fechas(
    linea: str, original: str, secuencias: list[list[str]], hacia_oviedo: set[tuple[str, str]]
) -> None:
    spec = load_network_spec(DATA_DIR / "curated" / f"{linea}.json")
    reglas = spec.route_overrides
    assert all(r.replaces_segment == original for r in reglas)
    habituales = [r for r in reglas if r.usual_source_id]
    assert [r.consecutive_stop_ids for r in habituales] == secuencias
    assert all(set(r.train_numbers or []) == HACIA_LEON for r in habituales)
    assert {r.usual_source_id for r in habituales} == {ARCHIVO}
    sueltas = [r for r in reglas if not r.usual_source_id]
    observadas = [o for r in sueltas for o in r.observations or ()]
    assert {(o.train_number, f"{o.date:%m-%d}") for o in observadas} == hacia_oviedo
    assert len(observadas) == len(hacia_oviedo)
    assert all(o.source_id == ARCHIVO for o in observadas)


def test_el_archivo_situa_cada_sentido_en_su_via() -> None:
    """Se cuentan los trenes con dos posiciones o más a más de 50 metros de la otra vía."""
    vias = {
        nombre: next(
            s.coords
            for s in build_network(
                load_network_spec(DATA_DIR / "curated" / f"{linea}.json"), DATA_DIR
            ).segments
            if s.id.endswith(tramo)
        )
        for nombre, linea, tramo in [
            ("río", "villallana-ujo", ":desvio-villallana:ujo-sur"),
            ("túnel", "leon-oviedo-gijon", ":desvio-villallana:ujo-sur"),
            ("Olloniego", "variante-olloniego", ":padrun-sur:padrun-norte"),
            ("directa", "leon-oviedo-gijon", ":padrun-sur:padrun-norte"),
        ]
    }
    fuente = next(s for s in load_sources(DATA_DIR / "curated/sources.json") if s.id == ARCHIVO)
    assert fuente.file
    posiciones: dict[tuple[dt.date, str], set[tuple[float, float]]] = defaultdict(set)
    with gzip.open(DATA_DIR / fuente.file, "rt", encoding="utf-8") as fichero:
        for fila in csv.DictReader(fichero):
            clave = _dia(fila["reported_at"]), fila["trip_id"][:5]
            posiciones[clave].add((float(fila["lon"]), float(fila["lat"])))
    cuenta: Counter[tuple[bool, str]] = Counter()
    for (_, tren), puntos in posiciones.items():
        for via, otra in [("río", "túnel"), ("túnel", "río"), ("Olloniego", "directa")]:
            en_via = [
                p for p in puntos if _metros(p, vias[via]) < 10 and _metros(p, vias[otra]) > 50
            ]
            cuenta[tren in HACIA_LEON, via] += len(en_via) >= 2
    # Hacia Oviedo, dos pasos son del 04121 el 2 de noviembre, anterior a los horarios cargados.
    # Por el túnel no hay cobertura y ningún tren deja posiciones.
    assert cuenta == {
        (True, "río"): 275,
        (True, "Olloniego"): 112,
        (True, "túnel"): 0,
        (False, "río"): 2,
        (False, "Olloniego"): 6,
        (False, "túnel"): 0,
    }


def _metros(punto: tuple[float, float], via: list[tuple[float, float]]) -> float:
    x, y = punto
    escala = math.cos(math.radians(y))
    mejor = math.inf
    for (ax, ay), (bx, by) in pairwise(via):
        dx, dy = (bx - ax) * escala, by - ay
        px, py = (x - ax) * escala, y - ay
        largo = dx * dx + dy * dy
        t = min(1.0, max(0.0, (px * dx + py * dy) / largo)) if largo else 0.0
        mejor = min(mejor, math.hypot(px - t * dx, py - t * dy))
    return mejor * 111_195


def test_solo_cambia_el_paso_observado_sin_modificar_el_calendario_compartido() -> None:
    plans, feed = _horario(DIA, OTRO)
    direct = plans["viaje"]
    _separate_observed_days(plans, feed, {"viaje": {DIA: [OBS]}})
    assert feed.service_dates == {"laborable": {DIA, OTRO}}
    assert set(plans) == {"viaje", "viaje@2026-12-18"}
    assert direct.active_dates == {OTRO}
    assert [p.segment_id for p in direct.passes] == [RECTA]
    observed = plans["viaje@2026-12-18"]
    assert observed.active_dates == {DIA}
    assert observed.itinerary_sources == {DIA: OBS.source}
    assert observed.itinerary_line_id == "variante-olloniego"
    assert observed.trip.stop_times == direct.trip.stop_times
    (p,) = observed.passes
    assert p.segment_id == ARCO
    assert replace(p, segment_id=RECTA, basis="Paso intermedio") == direct.passes[0]


def test_una_sola_fecha_no_necesita_segundo_identificador() -> None:
    plans, feed = _horario(DIA)
    _separate_observed_days(plans, feed, {"viaje": {DIA: [OBS]}})
    assert list(plans) == ["viaje"]
    assert plans["viaje"].passes[0].segment_id == ARCO


def test_se_rechazan_fechas_ajenas_repeticiones_y_viajes_que_no_cruzan_el_tramo() -> None:
    plans, feed = _horario(DIA)
    with pytest.raises(ValueError, match="Fecha ausente"):
        _separate_observed_days(plans, feed, {"viaje": {OTRO: [OBS]}})
    with pytest.raises(ValueError, match="Falta el recorrido"):
        _separate_observed_days(plans, feed, {"ajeno": {DIA: [OBS]}})
    p = plans["viaje"].passes[0]
    for different in [
        [],
        [p, p],
        [p, replace(p, segment_id=ARCO)],
        [replace(p, later_passes=(p,))],
    ]:
        plans["viaje"].passes = list(different)
        with pytest.raises(ValueError, match="único paso"):
            _separate_observed_days(plans, feed, {"viaje": {DIA: [OBS]}})


def test_un_tren_puede_pasar_por_dos_variantes_distintas_en_un_dia() -> None:
    plans, feed = _horario(DIA, OTRO)
    alt = _ParallelPass("normal:a:b", "variante:a:b", "otra-fuente")
    plan = plans["viaje"]
    plan.passes.append(replace(plan.passes[0], segment_id=alt.original))
    _separate_observed_days(plans, feed, {"viaje": {DIA: [OBS, alt]}})
    daily = plans[f"viaje@{DIA}"]
    assert daily.active_dates == {DIA}
    assert [p.segment_id for p in daily.passes] == [ARCO, alt.replacement]
    assert daily.observed_passes == {ARCO: OBS.source, alt.replacement: alt.source}
    assert plan.active_dates == {OTRO}
    assert not plan.observed_passes
    assert [p.segment_id for p in plan.passes] == [RECTA, alt.original]


def test_dos_posiciones_no_autorizan_reemplazar_un_tramo_dos_veces() -> None:
    for second in [
        OBS,
        replace(OBS, replacement="otra:a:b"),
        _ParallelPass(ARCO, "otra:a:b", "otra"),
    ]:
        plans, feed = _horario(DIA, OTRO)
        with pytest.raises(ValueError):
            _separate_observed_days(plans, feed, {"viaje": {DIA: [OBS, second]}})
        assert [p.segment_id for p in plans["viaje"].passes] == [RECTA]


# Los dos puntos de venta de un tren pueden aparecer en el mismo segundo.
# En los archivos diarios se conservan ambos y se mide una sola posición.
def test_los_pasos_del_archivo_tienen_posiciones_en_la_fecha_exacta() -> None:
    por_ramal = {
        "variante-olloniego": {
            (15, "04060"): 2,
            (16, "04110"): 5,
            (16, "04140"): 3,
            (17, "04060"): 4,
            (20, "04170"): 6,
            (21, "04080"): 2,
            (21, "04140"): 4,
            (21, "04170"): 4,
            (22, "04060"): 3,
            (22, "04110"): 4,
        },
        "villallana-ujo": {
            (15, "04060"): 5,
            (15, "04110"): 9,
            (15, "04190"): 7,
            (16, "04060"): 4,
            (16, "04080"): 8,
            (16, "04110"): 4,
            (16, "04140"): 7,
            (16, "04170"): 4,
            (16, "04190"): 4,
            (17, "04080"): 8,
            (17, "04110"): 3,
            (17, "04140"): 8,
            (19, "04190"): 4,
            (20, "04170"): 4,
            (20, "04190"): 3,
            (21, "04080"): 5,
            (21, "04110"): 5,
            (21, "04140"): 6,
            (21, "04170"): 4,
            (21, "04190"): 9,
            (22, "04060"): 3,
            (22, "04080"): 9,
            (22, "04110"): 4,
            (22, "04140"): 6,
            (22, "04170"): 9,
            (22, "04190"): 6,
        },
    }
    fuentes = {s.id: s for s in load_sources(DATA_DIR / "curated/sources.json")}
    total_posiciones = total_filas = 0
    for linea, esperados in por_ramal.items():
        zona = "Padrún" if linea == "variante-olloniego" else "Villallana"
        for (numero_dia, tren), distintas in esperados.items():
            assert tren in HACIA_LEON
            dia = dt.date(2026, 12, numero_dia)
            ruta = fuentes[f"renfe-asturias-{dia}"].file
            assert ruta
            doc = json.loads((DATA_DIR / ruta).read_bytes())
            assert doc["fecha"] == dia.isoformat()
            [paso] = [r for r in doc["circulaciones"] if r["numero"] == tren and r["zona"] == zona]
            coords = set()
            siguientes = set()
            for fila in paso["filas"]:
                assert fila["source"] == "renfe_ld" and fila["trip_id"].startswith(tren)
                assert _dia(fila["reported_at"]) == _dia(fila["received_at"]) == dia
                if fila["stop_id"]:
                    siguientes.add(fila["stop_id"])
                coords.add((fila["lon"], fila["lat"]))
            assert len(siguientes) == 1 and siguientes <= {"15203", "15122", "15100"}
            assert len(coords) == distintas
            assert len(paso["filas"]) == len(coords) * (2 if tren == "04190" else 1)
            total_posiciones += len(coords)
            total_filas += len(paso["filas"])
    assert (total_posiciones, total_filas) == (185, 218)
