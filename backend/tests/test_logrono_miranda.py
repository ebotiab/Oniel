"""El recorrido de Haro, el acceso común y las ofertas de las tres ediciones de Renfe."""

from __future__ import annotations

import datetime as dt
from dataclasses import replace

import pytest
from conftest import BURGOS_VITORIA_SPEC, DATA_DIR, LOGRONO_MIRANDA_SPEC

from oniel.gtfs.importer import _add_passes
from oniel.gtfs.reader import parse_gtfs_time, read_feed
from oniel.gtfs.trips import select_trips_for_spec
from oniel.network.build import build_network
from oniel.network.spec import load_network_spec
from oniel.routing.turns import turn_sides
from oniel.sim.passes import SegmentPass, StopCall

LINE = "logrono-miranda"
OWNER = "burgos-miranda-vitoria"
JUNCTION = "aguja-haro-miranda"
MIRANDA = "miranda-de-ebro"
ACCESS = f"{OWNER}:{JUNCTION}:{MIRANDA}"


def test_una_sola_arista_de_acceso_y_dos_brazos_del_mismo_lado() -> None:
    nueva = build_network(load_network_spec(LOGRONO_MIRANDA_SPEC), DATA_DIR)
    burgos = build_network(load_network_spec(BURGOS_VITORIA_SPEC), DATA_DIR)
    comun = next(s for s in burgos.segments if s.id == ACCESS)
    pancorbo = next(s for s in burgos.segments if s.to_node.spec.id == JUNCTION)
    haro = nueva.segments[-2]
    assert [p.source_id for p in nueva.line.part_spans] == [
        "osm-relation-9277501",
        "ign-cortijo-700",
        "osm-relation-9277501",
        "osm-relation-18347132",
    ]
    assert not nueva.line.gaps_km
    tramo = nueva.segments[0].coords
    inicio = tramo.index((-2.5074573, 42.4868593))
    fin = tramo.index((-2.5195916, 42.4862936))
    # La curva del IGN sustituye la cuerda entre las bocas del túnel.
    assert fin - inicio == 31
    assert tramo[inicio + 1] == (-2.507978, 42.486915)
    assert nueva.segments[-1].id == comun.id
    assert nueva.segments[-1].length_km == pytest.approx(comun.length_km, abs=0.001)
    assert nueva.length_km == pytest.approx(68.812, abs=0.001)
    assert sum(s.length_km for s in nueva.segments[:-1]) == pytest.approx(67.472, abs=0.001)
    assert round(pancorbo.length_km + comun.length_km, 3) == 19.188

    class Salida:
        status = "disponible"

        def __init__(self, id_: str, from_id: str, to_id: str) -> None:
            self.id, self.from_node_id, self.to_node_id = id_, from_id, to_id

    turns, problems = turn_sides(
        [
            (
                Salida(s.id, s.from_node.spec.id, s.to_node.spec.id),
                {"coordinates": s.coords},
            )
            for s in (pancorbo, haro, comun)
        ],
        {"pancorbo", "haro", MIRANDA},
        {JUNCTION: 100},
    )
    assert not problems
    assert turns[JUNCTION][pancorbo.id] == turns[JUNCTION][haro.id]
    assert turns[JUNCTION][haro.id] != turns[JUNCTION][ACCESS]


@pytest.mark.parametrize(("edition", "variants"), [(8, 40), (12, 40), (17, 42)])
def test_los_dos_viernes_conservan_cabeceras_horas_y_permisos(edition: int, variants: int) -> None:
    feed = read_feed(
        DATA_DIR / "raw" / "renfe" / f"google_transit_av_ld_md_2026-11-{edition:02}.zip"
    )
    trips = select_trips_for_spec(feed, load_network_spec(LOGRONO_MIRANDA_SPEC))
    assert len(trips) == variants
    for day in [dt.date(2026, 11, 20), dt.date(2026, 12, 11)]:
        published = {t.train_number: t for t in trips if day in feed.service_dates[t.service_id]}
        assert set(published) == {"00437", "00438", "04687", "04786", "37437", "37438"}
        for ld, regional, direct, start, end, arrival, departure in [
            (
                "00438",
                "37438",
                ["81100", "81002", "11200"],
                "71801",
                "11200",
                "13:36:00",
                "13:37:00",
            ),
            (
                "00437",
                "37437",
                ["11200", "81002", "81100"],
                "13200",
                "04040",
                "17:11:00",
                "17:12:00",
            ),
        ]:
            for trip in [published[ld], published[regional]]:
                calls = [s for s in trip.stop_times if s.stop_id in direct]
                assert [s.stop_id for s in calls] == direct
                assert calls[1].arrival_s == parse_gtfs_time(arrival)
                assert calls[1].departure_s == parse_gtfs_time(departure)
                assert calls[1].pickup_type in (0, None)
                assert calls[1].drop_off_type in (0, None)
            assert published[ld].stop_times[0].stop_id == start
            assert published[regional].stop_times[-1].stop_id == end
            assert published[ld].stop_times[-1].stop_id != end


@pytest.mark.parametrize("desde_haro", [True, False])
def test_la_inversion_en_miranda_une_visitas_en_orden_horario(desde_haro: bool) -> None:
    stop = StopCall(3, "11200", "Miranda de Ebro", 41520, 41940, node_id=MIRANDA)
    llega = SegmentPass(ACCESS, "estimado", 41458.75, 41520, 180, 0, True, "llega")
    sale = SegmentPass(ACCESS, "estimado", 41940, 42006.12, 0, 180, False, "sale")
    a, b = (sale, llega) if desde_haro else (llega, sale)
    pasos = [a]
    _add_passes(pasos, [b], [stop])
    assert len(pasos) == 1
    assert pasos[0].visits == (replace(llega, later_passes=(sale,)), sale)
    # Ni una tercera línea ni una segunda estimación de la visita duplican el tren.
    _add_passes(pasos, [a, b], [stop])
    assert len(pasos) == 1 and len(pasos[0].visits) == 2


def test_solo_una_parada_entre_visitas_opuestas_justifica_la_vuelta() -> None:
    stop = StopCall(3, "11200", "Miranda de Ebro", 41520, 41940, node_id=MIRANDA)
    llega = SegmentPass(ACCESS, "estimado", 41458.75, 41520, 180, 0, True, "llega")
    sale = SegmentPass(ACCESS, "estimado", 41940, 42006.12, 0, 180, False, "sale")
    pasos = [llega]
    for dudoso in [
        llega,
        replace(sale, km_increasing=True),
        replace(sale, km_increasing=None),
        replace(sale, enter_s=41519),
        replace(sale, exit_s=None),
        replace(sale, enter_s=41942),
    ]:
        _add_passes(pasos, [dudoso], [stop])
    for falsa in [
        replace(stop, node_id=JUNCTION),
        replace(stop, arrival_s=41522),
        replace(stop, repeats_previous=True),
    ]:
        _add_passes(pasos, [sale], [falsa])
    assert pasos == [llega]
    # En Huesca ambas líneas ya traen las dos visitas. Prevalecen las de la propietaria.
    doble = replace(llega, later_passes=(sale,))
    pasos = [doble]
    _add_passes(pasos, [replace(doble, enter_s=41458.7)], [stop])
    assert pasos == [doble]
