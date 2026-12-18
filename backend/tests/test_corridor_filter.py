"""Selección de viajes del GTFS para la línea convencional: entran los que la recorren y no otros."""

from __future__ import annotations

from collections import Counter

import pytest
from conftest import DATA_DIR

from oniel.gtfs.reader import GtfsFeed
from oniel.gtfs.trips import calls_for_trip, calls_on_line, route_for_trip, select_trips_for_spec
from oniel.network.build import build_network
from oniel.network.spec import NetworkSpec, load_network_spec
from oniel.repo.network_repo import coverage_notice
from oniel.sim.passes import LineNode, LineSegment, resolve_passes

CONV_SPEC = DATA_DIR / "curated" / "convencional-madrid-alcazar-cordoba.json"


@pytest.fixture(scope="module")
def conv_spec() -> NetworkSpec:
    return load_network_spec(CONV_SPEC)


def _stop_names(feed: GtfsFeed, trip_id: str) -> list[str]:
    trip = feed.trips[trip_id]
    return [feed.stops[s.stop_id].name for s in trip.stop_times]


def test_conventional_filter_selects_the_trains_that_use_the_line(
    trenes_noviembre: GtfsFeed, conv_spec: NetworkSpec
) -> None:
    feed = trenes_noviembre
    trips = select_trips_for_spec(feed, conv_spec)
    products = Counter(t.product for t in trips)
    # Los trenes de la línea de Extremadura entran por una regla de recorrido, de Madrid-Atocha
    # Cercanías a la bifurcación Planetario: 92 Media Distancia, 64 de Proximidad a Illescas, 55
    # Alvia, 26 Regional Exprés y 30 Regional, 267 en total. De los Regional, 7 no paran en
    # Leganés y entran por la regla de los que tienen Fuenlabrada como primera parada
    assert products["Media Distancia"] == 195 + 92 and products["Proximidad"] == 73 + 64
    assert (products["Regional Exprés"], products["Regional"]) == (14 + 26, 30)
    # Los 8 Alvia de Barcelona entran por el filtro. Se cuentan los Intercity de Madrid
    # hasta Manzanares una vez, sin volver a añadir los billetes combinados de Algeciras.
    assert products["Alvia"] == 8 + 55 and products["Intercity"] == 20
    assert {t.train_number for t in trips}.isdisjoint({"09331", "09366"})
    assert {"10182", "11393"} <= {t.train_number for t in trips if t.product == "Intercity"}
    assert "AVE" not in products and "AVLO" not in products
    names = {
        _stop_names(feed, t.trip_id)[0] + " → " + _stop_names(feed, t.trip_id)[-1] for t in trips
    }
    assert "Almuradiel-Viso del Marqués → Madrid-Chamartín-Clara Campoamor" in names
    assert "Barcelona-Sants → Almuradiel-Viso del Marqués" in names
    assert "Alcázar de San Juan → Ciudad Real" in names
    assert "Cádiz → Jaén" not in names
    assert not any("Jaén" in name for name in names)
    assert "Madrid-Atocha Cercanías → Sevilla-Santa Justa" in names


def test_every_selected_stop_is_mapped_and_every_trip_resolves(
    trenes_noviembre: GtfsFeed, conv_spec: NetworkSpec
) -> None:
    feed = trenes_noviembre
    net = build_network(conv_spec, DATA_DIR)
    nodes = {n.spec.id: LineNode(n.spec.id, n.km, n.lon, n.lat) for n in net.nodes}
    segments = [LineSegment(s.id, s.km_from, s.km_to) for s in net.segments]
    for trip in select_trips_for_spec(feed, conv_spec):
        route = route_for_trip(conv_spec, trip)
        calls = calls_on_line(calls_for_trip(trip, feed, conv_spec, route=route), route)
        assert all(c.node_id or c.exit_node_ids for c in calls), trip.train_number
        passes, resolution = resolve_passes(calls, nodes, segments)
        assert resolution == "completa"
        assert passes, trip.train_number


def test_18032_no_atribuye_el_autobus_a_la_via_de_despenaperros(
    feed: GtfsFeed, trenes_noviembre: GtfsFeed, conv_spec: NetworkSpec
) -> None:
    # Sin separar el autobús, el archivo original induce pasos estimados por Despeñaperros.
    net = build_network(conv_spec, DATA_DIR)
    nodes = {n.spec.id: LineNode(n.spec.id, n.km, n.lon, n.lat) for n in net.nodes}
    segments = [LineSegment(s.id, s.km_from, s.km_to) for s in net.segments]
    trips = [t for t in select_trips_for_spec(feed, conv_spec) if t.train_number == "18032"]
    assert trips
    trip = max(trips, key=lambda t: len(t.stop_times))
    passes, _ = resolve_passes(calls_for_trip(trip, feed, conv_spec), nodes, segments)
    by_segment = {p.segment_id.split(":", 1)[1]: p for p in passes}
    # para en Santa Cruz de Mudela y en Almuradiel: paso publicado
    assert by_segment["santa-cruz-de-mudela:almuradiel-viso-del-marques"].kind == "publicado"
    # entre Almuradiel y Linares-Baeza no para: pasos estimados por Venta de Cárdenas y Vadollano
    assert by_segment["venta-de-cardenas:vilches"].kind == "estimado"
    assert by_segment["vilches:vadollano"].kind == "estimado"
    # sale de la línea en Espelúy hacia Jaén: no recorre Espelúy–Andújar
    assert "espeluy:andujar" not in by_segment

    reales = [
        t for t in select_trips_for_spec(trenes_noviembre, conv_spec) if t.train_number == "18032"
    ]
    assert reales
    assert {d for t in reales for d in trenes_noviembre.service_dates[t.service_id]} == {
        d for t in trips for d in feed.service_dates[t.service_id]
    }
    for rail in reales:
        assert rail.stop_times[-1].stop_id == "50202"
        actual, resolution = resolve_passes(
            calls_for_trip(rail, trenes_noviembre, conv_spec), nodes, segments
        )
        assert resolution == "completa"
        assert actual[-1].segment_id.endswith(":santa-cruz-de-mudela:almuradiel-viso-del-marques")
        assert not any("venta-de-cardenas" in p.segment_id for p in actual)


def test_high_speed_filter_also_takes_the_trains_that_do_not_stop_in_madrid(
    feed: GtfsFeed, spec: NetworkSpec
) -> None:
    """A los 317 que paran en Córdoba y en Madrid se suman 47 que recorren la línea sin parar en
    Madrid: 27 Avant que van de Sevilla a Córdoba sin paradas (por las paradas seguidas del
    filtro) y 20 AVE de Barcelona y de Valencia (por las reglas de recorrido). Y 36 que no paran
    en Córdoba y entran por otras reglas: 13 directos de Madrid a Málaga, 10 AVE sin paradas de
    Madrid a Sevilla y 13 Alvia de Madrid a Cádiz. Y los 132 Avant de Toledo, que van de
    Madrid-Puerta de Atocha a Toledo sin paradas y entran por la suya. Los 40 de Levante
    con origen o destino en Atocha usan la línea hasta Torrejón de Velasco. Los que
    continúan hasta Toledo o vienen de allí ya entraban por la regla de Toledo."""
    trips = select_trips_for_spec(feed, spec)
    assert len(trips) == 317 + 27 + 20 + 36 + 132 + 40
    assert sum("50500" not in feed.stop_ids_of(t) for t in trips) == 36 + 132 + 40
    levante = [
        t
        for t in trips
        if "03208" in feed.stop_ids_of(t)
        and "60000" in {t.stop_times[0].stop_id, t.stop_times[-1].stop_id}
    ]
    assert Counter(t.product for t in levante) == {"AVE": 33, "Avant": 7}
    madrid = {"60000", "17000", "18000"}
    away = [t for t in trips if not madrid & {st.stop_id for st in t.stop_times}]
    assert len(away) == 47
    assert {t.product for t in away} == {"Avant", "AVE"}
    assert sum(t.product == "Avant" for t in away) == 27
    # ningún Media Distancia de la línea convencional de Córdoba a Sevilla: todos paran entre las dos
    assert not any(t.product == "Media Distancia" for t in trips)
    # sin las paradas seguidas, los Avant se quedan fuera
    plain = spec.model_copy(
        update={
            "corridor_filter": spec.corridor_filter.model_copy(update={"consecutive_stop_ids": []})
        }
    )
    assert len(select_trips_for_spec(feed, plain)) == 317 + 20 + 36 + 132 + 40


def test_ouigo_trains_run_only_along_the_high_speed_line(
    ouigo_feed: GtfsFeed, spec: NetworkSpec, conv_spec: NetworkSpec
) -> None:
    """El fichero de Ouigo usa códigos UIC y rotula «TGV 6477»: al leerlo quedan los códigos de
    Adif y el número de tren, y sus viajes por Córdoba y Madrid-Puerta de Atocha entran en la LAV."""
    assert ouigo_feed.agency_name == "OUIGO Espana" and len(ouigo_feed.trips) == 69
    assert ouigo_feed.stops["60000"].name == "Madrid-Puerta de Atocha"
    assert not any(stop_id.startswith("0071") for stop_id in ouigo_feed.stops)
    trips = select_trips_for_spec(ouigo_feed, spec)
    # 8 Madrid–Sevilla, 14 Madrid–Málaga (uno sin parar en Córdoba, que entra por una regla de
    # recorrido) y 4 que enlazan Barcelona con Sevilla o Málaga por Madrid
    assert len(trips) == 26 and len({t.train_number for t in trips}) == 20
    assert all(t.train_number.isdigit() for t in trips)
    ends = Counter(
        " – ".join(
            sorted({_stop_names(ouigo_feed, t.trip_id)[0], _stop_names(ouigo_feed, t.trip_id)[-1]})
        )
        for t in trips
    )
    assert ends == {
        "Madrid-Puerta de Atocha – Sevilla-Santa Justa": 8,
        "Madrid-Puerta de Atocha – Malaga Maria Zambrano": 14,
        "Barcelona-Sants – Sevilla-Santa Justa": 2,
        "Barcelona-Sants – Malaga Maria Zambrano": 2,
    }
    # ninguno para en una estación de la línea convencional
    assert select_trips_for_spec(ouigo_feed, conv_spec) == []
    # y todas sus paradas tienen asignación en la LAV
    for trip in trips:
        assert ouigo_feed.stop_ids_of(trip) <= set(spec.stop_mappings)


def test_stop_names_and_train_numbers_are_normalised() -> None:
    from oniel.gtfs.reader import stop_name, train_number

    assert stop_name("MADRID-PUERTA DE ATOCHA") == "Madrid-Puerta de Atocha"
    assert stop_name("ELCHE AV/ELX AV") == "Elche Av/Elx Av"
    assert stop_name("Córdoba-Julio Anguita") == "Córdoba-Julio Anguita"
    assert train_number("TGV 6477", "TGV") == "6477"
    assert train_number("02070", "AVE") == "02070"
    assert train_number("6477", "") == "6477"


def test_coverage_notice_lists_the_loaded_lines() -> None:
    from oniel.domain.schemas import LineSummary

    def line(id_: str, name: str) -> LineSummary:
        return LineSummary(
            id=id_,
            name=name,
            mode="ferrocarril",
            length_km=1.0,
            status="disponible",
            node_count=0,
            segment_count=0,
        )

    one = coverage_notice([line("a", "Línea de alta velocidad Madrid – Sevilla")])
    assert one.startswith(
        "Esta versión de Oniel carga únicamente la línea de alta velocidad Madrid – Sevilla"
    )
    ramal = line("c", "Ramal de Tortosa a L'Aldea")
    assert "carga únicamente el ramal de Tortosa" in coverage_notice([ramal])
    assert "la línea de Girona y el ramal de Tortosa" in coverage_notice(
        [line("a", "Línea de Girona"), ramal]
    )
    two = coverage_notice(
        [
            line("a", "Línea de alta velocidad Madrid – Sevilla"),
            line("b", "Línea convencional Madrid – Córdoba"),
        ]
    )
    assert (
        "carga la línea de alta velocidad Madrid – Sevilla y la línea convencional Madrid – Córdoba"
        in two
    )


def test_coverage_notice_says_which_timetables_are_unofficial() -> None:
    """Si los trenes de un operador salen de una compilación no oficial, el aviso lo dice."""
    from oniel.domain.schemas import LineSummary, Operator

    line = LineSummary(
        id="a",
        name="Línea de alta velocidad Madrid – Sevilla",
        mode="ferrocarril",
        length_km=1.0,
        status="disponible",
        node_count=0,
        segment_count=0,
    )
    operators = [
        Operator(id="renfe", name="Renfe", role="operador", timetable="cargado"),
        Operator(id="iryo", name="Iryo", role="operador", timetable="no_oficial"),
    ]
    notice = coverage_notice([line], operators)
    assert "con los servicios de Renfe y Iryo que circulan por esta red." in notice
    assert (
        "Los horarios de Iryo salen de una compilación no oficial, que no publica el operador;"
        " los demás son los publicados por Renfe." in notice
    )
    assert "No están los trenes" not in notice
    # sin operadores no oficiales el aviso no cambia
    official = coverage_notice([line], operators[:1])
    assert "Los horarios son los publicados por Renfe y no reflejan interrupciones" in official
