"""Cambios de servicio contrastados con los avisos y horarios de cada edición."""

from __future__ import annotations

import datetime as dt
from collections.abc import Sequence
from dataclasses import replace

from oniel.gtfs.reader import GtfsStopTime, GtfsTrip
from oniel.network.spec import TripChange


def _covers(train: GtfsTrip, connection: GtfsTrip) -> bool:
    """Mismas paradas y horas. Una oferta de enlace puede restringir la subida o la bajada."""
    if len(train.stop_times) != len(connection.stop_times):
        return False
    for actual, offer in zip(train.stop_times, connection.stop_times, strict=True):
        if offer.pickup_type == 1 and actual.pickup_type == 0:
            offer = replace(offer, pickup_type=0)
        if offer.drop_off_type == 1 and actual.drop_off_type == 0:
            offer = replace(offer, drop_off_type=0)
        if offer != actual:
            return False
    return True


def _split_period(
    trips: dict[str, GtfsTrip],
    dates: dict[str, set[dt.date]] | None,
    code: str,
    period: tuple[dt.date, dt.date],
) -> str:
    """Divide solo este viaje, sin tocar el calendario que pueden compartir otros."""
    trip = trips[code]
    if dates is None or not (original := dates.get(trip.service_id)):
        raise ValueError(f"Viaje sin calendario: {code}")
    start, end = period
    affected = {d for d in original if start <= d <= end}
    if not affected:
        raise ValueError(f"El aviso no afecta a ningún día del viaje {code}")
    if affected == original:
        return code
    changed = f"{code}@{start}"
    other = f"{code}@resto"
    if changed in trips or changed in dates or other in dates:
        raise ValueError(f"Identificador repetido al separar los días del viaje {code}")
    trips[changed] = replace(trip, trip_id=changed, service_id=changed)
    dates[changed] = affected
    trip.service_id = other
    dates[other] = original - affected
    return changed


def _extend(trip: GtfsTrip, offer: GtfsTrip, stop: str) -> None:
    """Conserva el tren del horario y solo añade el extremo que falta en el GTFS."""
    calls = trip.stop_times
    extra = offer.stop_times
    points = [s for s in extra if s.stop_id == stop]
    if len(points) != 1:
        raise ValueError(f"Parada de enlace ambigua o ausente en {offer.trip_id}")
    joint = points[0]
    index = extra.index(joint)
    if calls[0].stop_id == stop and calls[0].departure_s == joint.departure_s and index:
        result = extra[: index + 1] + calls[1:]
    elif (
        calls[-1].stop_id == stop
        and calls[-1].arrival_s == joint.arrival_s
        and index < len(extra) - 1
    ):
        result = calls[:-1] + extra[index:]
    else:
        raise ValueError(f"La prolongación no enlaza en lugar y hora con {trip.trip_id}")
    if len({s.stop_id for s in result}) != len(result):
        raise ValueError(f"La prolongación de {trip.trip_id} repite paradas")
    trip.stop_times = [replace(s, seq=i) for i, s in enumerate(result, 1)]


def _retained_calls(trip: GtfsTrip, change: TripChange) -> list[GtfsStopTime]:
    """La carretera se retira de un extremo. Un desvío solo puede omitir una parada interior."""
    calls = trip.stop_times
    stops = [s.stop_id for s in calls]
    if change.skipped_stop:
        stop = change.skipped_stop
        if stops.count(stop) != 1 or stop not in stops[1:-1]:
            raise ValueError(f"Parada del desvío no válida en el viaje {trip.trip_id}")
        return [s for s in calls if s.stop_id != stop]
    ids = change.road
    assert isinstance(ids, list)
    n = len(ids)
    if stops[:n] in (ids, ids[::-1]):
        return calls[n:]
    if stops[-n:] in (ids, ids[::-1]):
        return calls[:-n]
    raise ValueError(f"El autobús no coincide con un extremo del viaje {trip.trip_id}")


def keep_rail(
    trips: dict[str, GtfsTrip],
    changes: Sequence[TripChange],
    dates: dict[str, set[dt.date]] | None = None,
) -> None:
    """Aísla los viajes en tren antes de agrupar por día. No añade días de servicio.

    Primero aplica los recortes de toda la edición y luego los de días concretos.
    Un viaje puede tener un transbordo en cada extremo. Para cada ámbito se
    admite un solo cambio por viaje.
    """
    seen: set[tuple[str, bool]] = set()
    duplicates: dict[str, str] = {}
    extensions: dict[str, tuple[str, str]] = {}
    for change in sorted(changes, key=lambda c: c.period is not None):
        for original in change.trip_ids:
            key = (original, change.period is not None)
            if original not in trips or key in seen:
                raise ValueError(
                    f"Viaje inexistente o repetido en el cambio de servicio: {original}"
                )
            seen.add(key)
            code = (
                _split_period(trips, dates, original, change.period) if change.period else original
            )
            if change.extension_of and change.join_at:
                extensions[code] = (change.extension_of, change.join_at)
                continue
            if change.same_rail_as:
                duplicates[code] = change.same_rail_as
            if change.road == "todo":
                del trips[code]
                continue
            trip = trips[code]
            remaining = _retained_calls(trip, change)
            if len(remaining) < 2:
                raise ValueError(f"El recorte de {code} no deja dos paradas de tren")
            trip.stop_times = [replace(s, seq=i) for i, s in enumerate(remaining, 1)]

    for code, (number, stop) in extensions.items():
        offer = trips[code]
        if dates is None or not (extension_days := dates.get(offer.service_id)):
            raise ValueError(f"No hay calendario de la prolongación {code}")
        matches = [
            t
            for t in trips.values()
            if t.train_number == number
            and dates.get(t.service_id) == extension_days
            and t.trip_id not in extensions
        ]
        if len(matches) != 1:
            raise ValueError(f"Falta un tren único con los mismos días para {code}")
        _extend(matches[0], offer, stop)
        del trips[code]

    # Quito las copias al final para que el resultado no dependa del orden de las reglas.
    for code, number in duplicates.items():
        trip = trips[code]
        if dates is None or not dates.get(trip.service_id) or trip.train_number == number:
            raise ValueError(f"No se puede identificar el tren duplicado de {code}")
        days: set[dt.date] = set()
        for other_id, other in trips.items():
            if other_id not in duplicates and other.train_number == number and _covers(other, trip):
                days.update(dates.get(other.service_id, set()))
        if not dates[trip.service_id].issubset(days):
            raise ValueError(f"El tren de {code} no coincide con {number} en todos sus días")
    for code in duplicates:
        del trips[code]
