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
    assert len(spec.route_overrides) == 2
    for route in spec.route_overrides:
        assert route.replaces_segment == RECTA
        assert route.observations and route.trip_ids
        (observation,) = route.observations
        assert observation.from_stop_id == "15211" and observation.date == DIA
        source = next(
            s
            for s in load_sources(DATA_DIR / "curated/sources.json")
            if s.id == observation.source_id
        )
        assert source.file
        shots = json.loads((DATA_DIR / source.file).read_text())
        assert len(shots) == {"04060": 3, "04170": 7}[observation.train_number]
        for shot in shots:
            assert dt.datetime.fromisoformat(shot["consulta"]).date() == DIA
            assert (
                dt.datetime.fromtimestamp(
                    int(shot["header"]["timestamp"]), ZoneInfo("Europe/Madrid")
                ).date()
                == DIA
            )
            (vehicle,) = shot["entity"]
            assert vehicle["id"] == "VP_" + observation.train_number
            assert [vehicle["vehicle"]["trip"]["tripId"]] == route.trip_ids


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
