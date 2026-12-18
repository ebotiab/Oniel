"""El índice de paradas solo acota la búsqueda. El filtro de la línea decide el recorrido."""

import datetime as dt
from dataclasses import replace

import pytest

from oniel.gtfs.reader import GtfsFeed, GtfsStopTime, GtfsTrip
from oniel.gtfs.trips import TripsByStop, select_trips_for_spec
from oniel.network.spec import CorridorFilter, NetworkSpec, ResumedService, RouteOverride


def viaje(numero: str, paradas: str) -> GtfsTrip:
    stops = [GtfsStopTime(i, p, i * 60, i * 60, None, None) for i, p in enumerate(paradas)]
    return GtfsTrip(numero, "r", "s", numero, "Regional", stops)


def test_sin_parada_en_la_linea_en_ambos_sentidos(feed: GtfsFeed, spec: NetworkSpec) -> None:
    filtro = CorridorFilter(
        required_stop_ids=["m", "n"],
        exclude_stop_ids=["x"],
        consecutive_stop_ids=[["a", "b"]],
        resumed_services=[
            ResumedService(product="Regional", stop_ids=["p", "q"], since=feed.feed_start)
        ],
    )
    regla = RouteOverride(
        id="prueba",
        description="Tren que sigue por otra línea",
        consecutive_stop_ids=["x", "y"],
        from_stop_id="x",
        train_numbers=["6"],
    )
    linea = spec.model_copy(update={"corridor_filter": filtro, "route_overrides": [regla]})
    viajes = [
        viaje(str(i), p)
        for i, p in enumerate(("nnm", "ab", "bac", "axbc", "qp", "pqr", "yx", "xy", "z"))
    ]
    horario = replace(feed, trips={t.trip_id: t for t in reversed(viajes)})
    indice = TripsByStop(horario)
    candidatos = indice.candidates(linea)
    assert len(candidatos.trips) < len(viajes)
    assert (
        select_trips_for_spec(candidatos, linea)
        == select_trips_for_spec(horario, linea)
        == [viajes[i] for i in (0, 1, 2, 4, 6)]
    )
    anterior = replace(horario, feed_start=feed.feed_start - dt.timedelta(days=1))
    assert viajes[4] not in select_trips_for_spec(TripsByStop(anterior).candidates(linea), linea)
    assert list(horario.trips.values()) == list(reversed(viajes))


@pytest.mark.parametrize("modo", ["todas", "alguna", "nodos", "solo_exclusion"])
def test_indexar_conserva_el_orden_y_los_filtros_de_corredor(
    feed: GtfsFeed, spec: NetworkSpec, modo: str
) -> None:
    paradas = sorted(spec.node_stop_ids)[:2]
    filtro = {
        "todas": CorridorFilter(required_stop_ids=paradas),
        "alguna": CorridorFilter(any_of_stop_ids=paradas),
        "nodos": CorridorFilter(min_node_stops=2),
        "solo_exclusion": CorridorFilter(exclude_stop_ids=paradas),
    }[modo]
    linea = spec.model_copy(update={"corridor_filter": filtro, "route_overrides": []})
    parte = TripsByStop(feed).candidates(linea)
    if modo == "solo_exclusion":
        assert parte is feed
    assert select_trips_for_spec(parte, linea) == select_trips_for_spec(feed, linea)
