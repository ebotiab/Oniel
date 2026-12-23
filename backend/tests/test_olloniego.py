"""Una posición identifica un itinerario en una fecha, nunca todas las ventas del tren."""

import datetime as dt
import json
from dataclasses import replace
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
    esperado = {
        (18, "04060"): (3, "0406012026-12-17", "0406012026-12-17"),
        (18, "04170"): (7, "0417012026-12-18", "0417012026-12-18"),
        (19, "04110"): (4, "0411012026-12-18", "0411012026-12-18"),
        (20, "04140"): (6, "0414012026-12-19", "0414012026-12-20"),
    }
    assert len(spec.route_overrides) == len(esperado) + 8
    vistas = set()
    assert len({viaje for rule in spec.route_overrides for viaje in (rule.trip_ids or [])}) == sum(
        len(rule.trip_ids or []) for rule in spec.route_overrides
    )
    for route in spec.route_overrides:
        assert route.replaces_segment == RECTA
        assert route.observations and route.trip_ids
        for observation in route.observations:
            assert observation.from_stop_id == "15211"
            key = observation.date.day, observation.train_number
            assert observation.date == dt.date(2026, 12, key[0])
            if observation.source_id.startswith("renfe-asturias-"):
                assert key not in esperado
                continue
            assert key not in vistas
            vistas.add(key)
            count, horario, tiempo_real = esperado[key]
            assert route.trip_ids == [horario]
            source = next(
                s
                for s in load_sources(DATA_DIR / "curated/sources.json")
                if s.id == observation.source_id
            )
            assert source.file
            shots = json.loads((DATA_DIR / source.file).read_text())
            assert len(shots) == count
            for shot in shots:
                assert dt.datetime.fromisoformat(shot["consulta"]).date() == observation.date
                assert (
                    dt.datetime.fromtimestamp(
                        int(shot["header"]["timestamp"]), ZoneInfo("Europe/Madrid")
                    ).date()
                    == observation.date
                )
                (vehicle,) = shot["entity"]
                assert vehicle["id"] == "VP_" + observation.train_number
                assert vehicle["vehicle"]["trip"]["tripId"] == tiempo_real
    assert vistas == set(esperado)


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


def test_los_cinco_pasos_nuevos_por_el_rio_identifican_dia_viaje_y_sentido() -> None:
    esperado = {
        (19, "04280"): ("0428012026-12-18", 4, "15203", "15100"),
        (19, "04110"): ("0411012026-12-18", 3, "15211", "15100"),
        (19, "04140"): ("0414012026-12-19+0414022026-12-19+0414032026-12-19", 5, "15203", "15122"),
        (20, "04110"): ("0411012026-12-18", 5, "15211", "15100"),
        (20, "04140"): ("0414012026-12-19", 5, "15203", "15122"),
    }
    spec = load_network_spec(DATA_DIR / "curated/villallana-ujo.json")
    fuentes = {s.id: s for s in load_sources(DATA_DIR / "curated/sources.json")}
    vistas = set()
    assert len(spec.route_overrides) == 31
    assert len({viaje for rule in spec.route_overrides for viaje in (rule.trip_ids or [])}) == sum(
        len(rule.trip_ids or []) for rule in spec.route_overrides
    )
    for route in spec.route_overrides:
        assert route.replaces_segment == "leon-oviedo-gijon:desvio-villallana:ujo-sur"
        assert route.observations and route.trip_ids
        for obs in route.observations:
            if obs.date <= DIA or obs.source_id.startswith("renfe-asturias-"):
                continue
            key = obs.date.day, obs.train_number
            assert key not in vistas
            vistas.add(key)
            viaje, n, origen, destino = esperado[key]
            assert route.trip_ids == [viaje] and obs.operator_id == "renfe"
            assert obs.date == dt.date(2026, 12, key[0])
            assert route.from_stop_id == obs.from_stop_id == origen
            assert route.to_stop_id == destino
            archivo = fuentes[obs.source_id].file
            assert archivo
            tomas = json.loads((DATA_DIR / archivo).read_bytes())
            assert len(tomas) == n
            coords = set()
            for toma in tomas:
                assert dt.datetime.fromisoformat(toma["consulta"]).date() == obs.date
                assert (
                    dt.datetime.fromtimestamp(
                        int(toma["header"]["timestamp"]), ZoneInfo("Europe/Madrid")
                    ).date()
                    == obs.date
                )
                ids = "+".join(z["vehicle"]["trip"]["tripId"] for z in toma["entity"])
                assert ids == (
                    viaje
                    if key[0] == 19
                    else {"04110": "0411012026-12-19", "04140": "0414012026-12-20"}[key[1]]
                )
                assert {z["vehicle"].get("stopId") for z in toma["entity"]} - {None} == {destino}
                for item in toma["entity"]:
                    assert item["id"] == "VP_" + obs.train_number
                    pos = item["vehicle"]["position"]
                    coords.add((pos["longitude"], pos["latitude"]))
            assert len(coords) == n
    assert vistas == set(esperado)


# Los dos puntos de venta de un tren pueden aparecer en el mismo segundo.
# En los archivos diarios se conservan ambos y se mide una sola posición.
def test_los_pasos_del_archivo_tienen_posiciones_y_sentido_en_la_fecha_exacta() -> None:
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
        spec = load_network_spec(DATA_DIR / "curated" / f"{linea}.json")
        pad = linea == "variante-olloniego"
        zona = "Padrún" if pad else "Villallana"
        vistos = set()
        for rule in spec.route_overrides:
            assert rule.replaces_segment == (
                RECTA if pad else "leon-oviedo-gijon:desvio-villallana:ujo-sur"
            )
            assert rule.trip_ids and rule.observations
            for obs in rule.observations:
                if not obs.source_id.startswith("renfe-asturias-"):
                    continue
                dia = obs.date
                clave = dia.day, obs.train_number
                assert clave not in vistos
                vistos.add(clave)
                assert (dia.year, dia.month, obs.operator_id) == (2026, 12, "renfe")
                assert obs.source_id == f"renfe-asturias-{dia}"
                assert rule.from_stop_id == obs.from_stop_id
                assert rule.consecutive_stop_ids == [rule.from_stop_id, rule.to_stop_id]
                assert len(rule.trip_ids) == 1 and rule.trip_ids[0].startswith(obs.train_number)
                ruta = fuentes[obs.source_id].file
                assert ruta
                doc = json.loads((DATA_DIR / ruta).read_bytes())
                assert doc["fecha"] == dia.isoformat()
                [paso] = [
                    r
                    for r in doc["circulaciones"]
                    if r["numero"] == obs.train_number and r["zona"] == zona
                ]
                coords = set()
                siguientes = set()
                for fila in paso["filas"]:
                    assert fila["source"] == "renfe_ld" and fila["trip_id"].startswith(
                        obs.train_number
                    )
                    assert (
                        dt.datetime.fromtimestamp(
                            int(fila["reported_at"]), ZoneInfo("Europe/Madrid")
                        ).date()
                        == dia
                    )
                    assert (
                        dt.datetime.fromtimestamp(
                            int(fila["received_at"]), ZoneInfo("Europe/Madrid")
                        ).date()
                        == dia
                    )
                    if fila["stop_id"]:
                        siguientes.add(fila["stop_id"])
                    coords.add((fila["lon"], fila["lat"]))
                assert siguientes == {rule.to_stop_id}
                assert len(coords) == esperados[clave]
                assert len(paso["filas"]) == len(coords) * (2 if obs.train_number == "04190" else 1)
                total_posiciones += len(coords)
                total_filas += len(paso["filas"])
        assert vistos == set(esperados)
    assert (total_posiciones, total_filas) == (185, 218)
