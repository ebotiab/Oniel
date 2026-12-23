"""Cambios de servicio contrastados con los avisos y horarios de cada edición."""

from __future__ import annotations

import datetime as dt
from collections.abc import Sequence
from dataclasses import replace

from oniel.gtfs.reader import GtfsFeed, GtfsStopTime, GtfsTrip
from oniel.network.spec import (
    AdditionalCall,
    ConfirmedDeparture,
    RailTerminal,
    SharedSection,
    TripChange,
)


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


def _covers_section(train: GtfsTrip, offer: GtfsTrip, section: SharedSection) -> bool:
    """Un billete puede cubrir solo parte del tren, con sus propias horas de enlace.

    Se exige la salida y la llegada que usa el viajero en los extremos.
    En las paradas intermedias el aviso puede dar solo la hora de salida.
    """
    extra = offer.stop_times
    stops = [s.stop_id for s in train.stop_times]
    if stops.count(extra[0].stop_id) != 1:
        return False
    start = stops.index(extra[0].stop_id)
    size = len(extra) + int(section.train_only_stop is not None)
    part = train.stop_times[start : start + size]
    if section.train_only_stop:
        # El billete de Algeciras omite Puente Genil. El tren mantiene la
        # parada. La excepción no abarca otras paradas, horas ni extremos.
        stop, arrival, departure = section.train_only_stop
        if stops.count(stop) != 1 or any(s.stop_id == stop for s in extra):
            return False
        i = stops.index(stop) - start
        if not 0 < i < len(part) - 1:
            return False
        if (part[i].arrival_s, part[i].departure_s) != (arrival, departure):
            return False
        part = part[:i] + part[i + 1 :]
    if [s.stop_id for s in part] != [s.stop_id for s in extra]:
        return False
    checked = section.difference is None
    for i, (a, b) in enumerate(zip(part, extra, strict=True)):
        if section.difference and b.stop_id == section.difference[0]:
            _, offered, actual = section.difference
            if (
                checked
                or (b.arrival_s, b.departure_s) != offered
                or (a.arrival_s, a.departure_s) != actual
            ):
                return False
            checked = True
            b = replace(b, arrival_s=a.arrival_s, departure_s=a.departure_s)
        if i and (
            (
                a.arrival_s != b.arrival_s
                and not (i < len(extra) - 1 and b.arrival_s == b.departure_s == a.departure_s)
            )
            or (a.drop_off_type == 1 and b.drop_off_type != 1)
        ):
            return False
        if i < len(extra) - 1 and (
            a.departure_s != b.departure_s or (a.pickup_type == 1 and b.pickup_type != 1)
        ):
            return False
    return checked


def _regional_access(
    train: GtfsTrip, offer: GtfsTrip, section: SharedSection
) -> list[GtfsStopTime] | None:
    """Verifica una oferta completa en el extremo de un tren.

    Las bajadas nuevas solo se admiten desde el origen del tren. Las subidas
    nuevas, hasta su destino. Así, un viajero de fuera del tramo no adquiere
    permisos ajenos a la oferta. Se conservan las horas del tren pasante.
    """
    boarding = bool(section.regional_pickups)
    calls = section.regional_pickups or section.regional_drop_offs
    sold = offer.stop_times
    actual = train.stop_times
    codes = tuple(s.stop_id for s in sold)
    if len(sold) < 2 or len(actual) < len(sold):
        return None
    if (codes[:-1] if boarding else codes[1:]) != calls:
        return None
    offset = len(actual) - len(sold) if boarding else 0
    if tuple(s.stop_id for s in actual[offset : offset + len(sold)]) != codes:
        return None
    if any(sum(s.stop_id == code for s in actual) != 1 for code in codes):
        return None
    result = actual.copy()
    for i, ticket in enumerate(sold, offset):
        if ticket.stop_id not in calls:
            continue
        call = actual[i]
        if boarding:
            if (call.pickup_type, ticket.pickup_type) != (1, 0):
                return None
            result[i] = replace(call, pickup_type=0)
        else:
            if (call.drop_off_type, ticket.drop_off_type) != (1, 0):
                return None
            result[i] = replace(call, drop_off_type=0)
    return result if _covers_section(replace(train, stop_times=result), offer, section) else None


def _split_period(
    trips: dict[str, GtfsTrip],
    dates: dict[str, set[dt.date]] | None,
    code: str,
    period: tuple[dt.date, dt.date],
    omit: frozenset[dt.date] = frozenset(),
    *,
    only: tuple[dt.date, ...] | None = None,
) -> str:
    """Divide solo este viaje, sin tocar el calendario que pueden compartir otros."""
    trip = trips[code]
    if dates is None or not (original := dates.get(trip.service_id)):
        raise ValueError(f"Viaje sin calendario: {code}")
    start, end = period
    affected = {d for d in original if start <= d <= end and d not in omit}
    if only is not None:
        if not affected.issuperset(only):
            raise ValueError(f"Día de autobús ajeno al calendario del viaje {code}")
        affected = set(only)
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
        joint = replace(joint, pickup_type=calls[0].pickup_type)
        result = extra[:index] + [joint] + calls[1:]
    elif (
        calls[-1].stop_id == stop
        and calls[-1].arrival_s == joint.arrival_s
        and index < len(extra) - 1
    ):
        joint = replace(joint, drop_off_type=calls[-1].drop_off_type)
        result = calls[:-1] + [joint] + extra[index + 1 :]
    else:
        raise ValueError(f"La prolongación no enlaza en lugar y hora con {trip.trip_id}")
    if len({s.stop_id for s in result}) != len(result):
        raise ValueError(f"La prolongación de {trip.trip_id} repite paradas")
    trip.stop_times = [replace(s, seq=i) for i, s in enumerate(result, 1)]


def _matching_trips(
    offer: GtfsTrip,
    number: str,
    trips: dict[str, GtfsTrip],
    dates: dict[str, set[dt.date]] | None,
) -> list[GtfsTrip]:
    """La otra oferta puede cambiar de horario dentro del periodo de esta."""
    if dates is None or not (days := dates.get(offer.service_id)) or number == offer.train_number:
        raise ValueError(f"No se puede identificar el enlace de {offer.trip_id}")
    variants = [
        t
        for t in trips.values()
        if t.train_number == number and not days.isdisjoint(dates.get(t.service_id, set()))
    ]
    seen: set[dt.date] = set()
    for t in variants:
        calendar = dates[t.service_id] & days
        if not calendar.isdisjoint(seen):
            raise ValueError(f"Enlace con dos trenes el mismo día en {offer.trip_id}")
        seen.update(calendar)
    if days != seen:
        raise ValueError(f"Falta un tren único con los mismos días para {offer.trip_id}")
    return variants


def _transfer(offer: GtfsTrip, onward: list[GtfsTrip], stop: str) -> None:
    """Corta la oferta comercial solo si hay otro tren para todo el segundo trayecto."""
    calls = offer.stop_times
    positions = [i for i, s in enumerate(calls) if s.stop_id == stop]
    if len(positions) != 1 or calls[positions[0]].drop_off_type == 1:
        raise ValueError(f"No hay una única parada de enlace con bajada en {offer.trip_id}")
    i = positions[0]
    if not 0 < i < len(calls) - 1 or any(s.pickup_type != 1 for s in calls[i:]):
        raise ValueError(f"El enlace de {offer.trip_id} admite subidas")
    for train in onward:
        first = train.stop_times[0]
        if (first.stop_id, first.departure_s) != (
            stop,
            calls[i].departure_s,
        ) or first.pickup_type == 1:
            raise ValueError(f"Salida distinta en el enlace de {offer.trip_id}")
        # El tren de continuación puede admitir viajeros en paradas que
        # no vende la oferta combinada. Importa la llegada de cada destino.
        remaining = iter(train.stop_times[1:])
        for call in calls[i + 1 :]:
            if not any(
                (s.stop_id, s.arrival_s) == (call.stop_id, call.arrival_s)
                and (call.drop_off_type == 1 or s.drop_off_type != 1)
                for s in remaining
            ):
                raise ValueError(f"Llegada distinta en el enlace de {offer.trip_id}")
    offer.stop_times = calls[:i] + [replace(calls[i], departure_s=calls[i].arrival_s)]


def _insert_call(trip: GtfsTrip, call: AdditionalCall) -> None:
    stops = trip.stop_times
    indices = [
        i
        for i, (before, after) in enumerate(zip(stops, stops[1:], strict=False), 1)
        if (before.stop_id, after.stop_id) == call.between
        and before.departure_s <= call.arrival_s
        and call.departure_s <= after.arrival_s
    ]
    if len(indices) != 1:
        raise ValueError(f"Falta un intervalo único para la parada adicional de {trip.trip_id}")
    i = indices[0]
    extra = GtfsStopTime(
        i + 1, call.stop_id, call.arrival_s, call.departure_s, call.pickup_type, call.drop_off_type
    )
    trip.stop_times = [replace(s, seq=j) for j, s in enumerate([*stops[:i], extra, *stops[i:]], 1)]


def _confirm_departure(trip: GtfsTrip, departure: ConfirmedDeparture) -> None:
    """Una única llamada con las dos horas originales. El resto del viaje no cambia."""
    calls = trip.stop_times
    matches = [i for i, c in enumerate(calls) if c.stop_id == departure.stop_id]
    if (
        len(matches) != 1
        or matches[0] == len(calls) - 1
        or (matches[0] == 0) != departure.at_origin
    ):
        raise ValueError(f"Revisar la parada de la salida de {trip.trip_id}")
    i = matches[0]
    current = calls[i]
    arrival = departure.confirmed_arrival_s
    if arrival is None:
        arrival = current.arrival_s
    if i and arrival <= calls[i - 1].departure_s:
        raise ValueError(f"Horario incompatible con la parada anterior de {trip.trip_id}")
    if (current.arrival_s, current.departure_s) != (
        departure.arrival_s,
        departure.original_s,
    ) or departure.departure_s >= calls[i + 1].arrival_s:
        raise ValueError(f"Horario incompatible al confirmar la salida de {trip.trip_id}")
    # Al separar el calendario las variantes pueden compartir la lista de paradas.
    trip.stop_times = [
        *calls[:i],
        replace(current, arrival_s=arrival, departure_s=departure.departure_s),
        *calls[i + 1 :],
    ]


def _rail_terminal(calls: list[GtfsStopTime], number: str, terminal: RailTerminal) -> None:
    """En el primer punto solo se sube y en el último solo se baja.

    El billete mixto puede incluir minutos de enlace en ese punto. Exigir la
    hora original de la edición y conservar solo la hora propia del tren.
    """
    if terminal.adjacent_stop_id:
        if number not in terminal.times or any(s.stop_id == terminal.stop_id for s in calls):
            raise ValueError(f"No se puede añadir el transbordo del tren {number}")
        adjacent = terminal.adjacent_stop_id
        starts_at_transfer = calls[0].stop_id == adjacent
        original, value = terminal.times[number]
        if starts_at_transfer == (calls[-1].stop_id == adjacent):
            raise ValueError(f"No se identifica la parada vecina del tren {number}")
        if starts_at_transfer:
            if original != calls[0].arrival_s or not 0 <= value < original:
                raise ValueError(f"Revisar el inicio del tren {number}")
            calls.insert(0, GtfsStopTime(0, terminal.stop_id, value, value, 0, 1))
        else:
            if original != calls[-1].departure_s or value <= original:
                raise ValueError(f"Revisar el fin del tren {number}")
            calls.append(GtfsStopTime(0, terminal.stop_id, value, value, 1, 0))
        return
    starts = calls[0].stop_id == terminal.stop_id
    if starts == (calls[-1].stop_id == terminal.stop_id) or number not in terminal.times:
        raise ValueError(f"No se identifica el extremo del tren {number}")
    original, value = terminal.times[number]
    if starts:
        first = calls[0]
        if (
            original != first.departure_s
            or first.pickup_type == 1
            or not 0 <= value < calls[1].arrival_s
        ):
            raise ValueError(f"Revisar la salida del tren {number}")
        calls[0] = replace(first, arrival_s=value, departure_s=value, drop_off_type=1)
    else:
        last = calls[-1]
        if original != last.arrival_s or last.drop_off_type == 1 or value <= calls[-2].departure_s:
            raise ValueError(f"Revisar la llegada del tren {number}")
        calls[-1] = replace(last, arrival_s=value, departure_s=value, pickup_type=1)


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
    sections: dict[str, SharedSection] = {}
    transfers_at: dict[str, str] = {}
    extensions: dict[str, tuple[str, str]] = {}
    transfers: dict[str, tuple[str, str]] = {}
    for change in sorted(changes, key=lambda c: bool(c.period or c.road_dates)):
        road_days = change.road_dates
        period = (road_days[0], road_days[-1]) if road_days else change.period
        if (
            change.additional_call
            or change.confirmed_departure
            or change.regional_offer
            or change.regional_revision
            or change.regional_seat
        ):
            continue
        updated: set[str] = set()
        for original in change.trip_ids:
            key = (original, period is not None)
            if original not in trips or key in seen:
                raise ValueError(
                    f"Viaje inexistente o repetido en el cambio de servicio: {original}"
                )
            seen.add(key)
            code = (
                _split_period(trips, dates, original, period, only=road_days)
                if period
                else original
            )
            if code != original and original in transfers_at:
                # El plan temporal del otro extremo puede partir un viaje que
                # ya tenía transbordo. Ambas variantes conservan el primero.
                transfers_at[code] = transfers_at[original]
            if change.extension_of and change.join_at:
                extensions[code] = (change.extension_of, change.join_at)
                continue
            if change.transfer_to and change.join_at:
                transfers[code] = change.transfer_to, change.join_at
                if not change.skipped_stop:
                    continue
            if change.same_rail_as:
                duplicates[code] = change.same_rail_as
            if change.transfer_stop:
                transfers_at[code] = change.transfer_stop
            if change.shared_section:
                sections[code] = change.shared_section
                duplicates[code] = change.shared_section.train_number
                if change.road is None:
                    # El billete solo se retira tras cotejar todas las fechas y paradas.
                    continue
            if cancelled := change.cancelled_train:
                # Es una excepción del calendario. No hay transbordo por carretera.
                train = trips[code]
                calls = train.stop_times
                if (
                    train.train_number != cancelled.number
                    or len(calls) < 2
                    or calls[0].stop_id != cancelled.origin
                    or calls[-1].stop_id != cancelled.destination
                    or calls[0].departure_s != cancelled.departure_s
                    or calls[-1].arrival_s != cancelled.arrival_s
                ):
                    raise ValueError(f"El tren no coincide con la supresión publicada: {code}")
                del trips[code]
                continue
            if change.road == "todo":
                del trips[code]
                continue
            trip = trips[code]
            remaining = _retained_calls(trip, change)
            if len(remaining) < 2:
                raise ValueError(f"El recorte de {code} no deja dos paradas de tren")
            if change.terminal:
                _rail_terminal(remaining, trip.train_number, change.terminal)
                updated.add(trip.train_number)
            trip.stop_times = [replace(s, seq=i) for i, s in enumerate(remaining, 1)]
        if change.terminal and updated != set(change.terminal.times):
            raise ValueError("Hay horarios del transbordo sin tren en la edición")

    for code, (number, stop) in extensions.items():
        offer = trips[code]
        for train in _matching_trips(offer, number, trips, dates):
            if (
                dates is None
                or not dates[train.service_id] <= dates[offer.service_id]
                or train.trip_id in extensions
            ):
                raise ValueError(f"La prolongación de {code} no cubre los mismos días")
            _extend(train, offer, stop)
        del trips[code]

    for code, (number, stop) in transfers.items():
        trip = trips[code]
        _transfer(trip, _matching_trips(trip, number, trips, dates), stop)

    # Quito las copias al final para que el resultado no dependa del orden de las reglas.
    permissions: dict[str, tuple[list[GtfsStopTime], set[dt.date]]] = {}
    for code, number in duplicates.items():
        trip = trips[code]
        if dates is None or not dates.get(trip.service_id) or trip.train_number == number:
            raise ValueError(f"No se puede identificar el tren duplicado de {code}")
        days: set[dt.date] = set()
        for other_id, other in trips.items():
            if other_id in duplicates or other.train_number != number:
                continue
            section = sections.get(code)
            if section and (section.regional_pickups or section.regional_drop_offs):
                common = dates[trip.service_id] & dates.get(other.service_id, set())
                if not common:
                    continue
                access_stops = _regional_access(other, trip, section)
                if not access_stops:
                    continue
                stops, valid = permissions.setdefault(other_id, (access_stops, set()))
                if stops != access_stops or valid & common or days & common:
                    raise ValueError(f"Más de una oferta o tren para el acceso regional de {code}")
                valid.update(common)
                days.update(common)
            elif _covers_section(other, trip, section) if section else _covers(other, trip):
                days.update(dates.get(other.service_id, set()))
        if not dates[trip.service_id].issubset(days):
            raise ValueError(f"El tren de {code} no coincide con {number} en todos sus días")
    # Los cambios de billete y de horario no tienen por qué caer el mismo
    # día. Nunca extrapolar el permiso regional al resto del calendario.
    for train_id, (_, valid) in permissions.items():
        if dates is None or valid != dates[trips[train_id].service_id]:
            raise ValueError(f"Faltan días con oferta regional en {train_id}")
    for train_id, (stops, _) in permissions.items():
        trips[train_id].stop_times = stops
    for code in duplicates:
        del trips[code]

    # Las ofertas combinadas indican las dos horas en la parada de enlace.
    # Se cotejan antes de retirar la hora del autobús. El transbordo no
    # concede acceso al tren si el fichero lo prohibía en esta variante.
    for code, stop in transfers_at.items():
        calls = trips[code].stop_times
        if sum(s.stop_id == stop for s in calls) != 1:
            raise ValueError(f"Transbordo ausente o repetido en {code}")
        if calls[0].stop_id == stop:
            calls[0] = replace(calls[0], arrival_s=calls[0].departure_s, drop_off_type=1)
        elif calls[-1].stop_id == stop:
            calls[-1] = replace(calls[-1], departure_s=calls[-1].arrival_s, pickup_type=1)
        else:
            raise ValueError(f"El transbordo no coincide con un extremo de {code}")

    # Las paradas del cuadro regional se cotejan sobre el tren resultante,
    # después de descartar las ofertas duplicadas y de unir las prolongaciones.
    variants: dict[str, set[str]] = {}
    for change in changes:
        if change.additional_call and change.period:
            for original in change.trip_ids:
                if original not in trips:
                    raise ValueError(f"Falta el tren de la parada adicional de {original}")
                code = _split_period(trips, dates, original, change.period)
                _insert_call(trips[code], change.additional_call)
                variants.setdefault(original, {original}).add(code)

    # Una salida confirmada puede caer en la variante que ya lleva una
    # parada adicional. Acotar solo la intersección de los dos calendarios.
    for change in changes:
        if not change.confirmed_departure or not change.period:
            continue
        start, end = change.period
        for original in change.trip_ids:
            if original not in trips or dates is None:
                raise ValueError(f"Falta el viaje o el calendario de {original}")
            updated_trip = False
            for candidate in sorted(variants.get(original, {original})):
                days = dates.get(trips[candidate].service_id, set())
                if any(start <= day <= end for day in days):
                    code = _split_period(trips, dates, candidate, change.period)
                    _confirm_departure(trips[code], change.confirmed_departure)
                    variants.setdefault(original, {original}).add(code)
                    updated_trip = True
            if not updated_trip:
                raise ValueError(f"La salida no afecta a ningún día de {original}")


def _seat_span(train: GtfsTrip, ticket: GtfsTrip) -> tuple[int, int] | None:
    """Índices de la primera y última parada de un único trayecto con esas horas.

    Un billete que empieza o termina a medio camino no informa de la llegada
    a su origen ni de la salida de su destino. Los permisos se leen por billete.
    """
    offered = ticket.stop_times
    if len(offered) < 2:
        return None
    span = None
    for i, stop in enumerate(train.stop_times):
        if stop.stop_id != offered[0].stop_id:
            continue
        part = train.stop_times[i : i + len(offered)]
        if len(part) == len(offered) and all(
            t.stop_id == s.stop_id
            and (j == 0 or t.arrival_s == s.arrival_s)
            and (j == len(part) - 1 or t.departure_s == s.departure_s)
            for j, (t, s) in enumerate(zip(part, offered, strict=True))
        ):
            if span is not None:
                return None
            span = (i, i + len(part) - 1)
    return span


def link_seats(feed: GtfsFeed, changes: Sequence[TripChange]) -> None:
    """Comprueba cada día tras unir los desdoblamientos del mismo número."""
    runs: dict[tuple[str, dt.date], str] = {}
    occupied: dict[tuple[str, dt.date], list[tuple[int, int, str]]] = {}
    for change in changes:
        seat = change.regional_seat
        if not seat:
            continue
        trains = [
            t
            for t in feed.trips.values()
            if t.train_number in seat.train_numbers and t.product == seat.product
        ]
        for code in change.trip_ids:
            ticket = feed.trips.get(code)
            if (
                not ticket
                or ticket.train_number != seat.regional_number
                or ticket.product != seat.ticket_product
                or tuple(s.stop_id for s in ticket.stop_times) != seat.stops
                or not feed.service_dates.get(ticket.service_id)
            ):
                raise ValueError(f"No se reconoce el billete {seat.ticket_product} {code}")
            possible = [(t, span) for t in trains if (span := _seat_span(t, ticket)) is not None]
            for day in feed.service_dates[ticket.service_id]:
                same_day = [
                    (t.trip_id, span)
                    for t, span in possible
                    if day in feed.service_dates[t.service_id]
                ]
                if len(same_day) != 1:
                    raise ValueError(
                        f"El billete {code} no coincide con un único tren entre {seat.train_numbers} el {day}"
                    )
                train_id, (start, end) = same_day[0]
                if (
                    (code, day) in runs
                    or (train_id, day) in runs
                    or (code, day) in occupied
                    or code == train_id
                ):
                    raise ValueError(f"Billete regional repetido o encadenado el {day}: {code}")
                # El destino de un billete puede ser el origen del siguiente.
                # No se admite un trayecto compartido entre ambas ofertas.
                allocated = occupied.setdefault((train_id, day), [])
                if any(
                    start < prev_end and prev_start < end for prev_start, prev_end, _ in allocated
                ):
                    raise ValueError(f"Billetes regionales solapados el {day}: {code}")
                allocated.append((start, end, code))
                runs[code, day] = train_id
    feed.seat_order = {
        (code, day): order
        for (_, day), seats in occupied.items()
        for order, (_, _, code) in enumerate(sorted(seats), start=1)
    }
    feed.shared_runs = runs
    tickets = {code for code, _day in runs}
    for trip in feed.trips.values():
        trip.shared_ticket = trip.trip_id in tickets
