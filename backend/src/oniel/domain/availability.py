"""Vigencia de los horarios. Las fechas proceden de cada calendario, nunca del reloj local."""

from __future__ import annotations

import datetime as dt
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import Literal, TypedDict

from oniel.domain.schemas import CalendarLimit, DatasetOut, LineSummary

_DAY = dt.timedelta(days=1)
# Dos extracciones de la publicación 20261219043158 del CTB.
E1_498 = "9dfa67e18261f0841daa152c05e4417c04a1fc70dbe07a21a18f5c0ce8564b02"
E1_506 = "0c5ac1fa7877f5e1063126291207ea234a09117ca60dd2cdd43ced1d63e3c225"


_TER_PORTBOU = {
    "portbou-estandar",
    "portbou",
    "frontera-portbou-estandar",
    "portbou-estandar:portbou:frontera-portbou-estandar",
}


def _sin_ter_confirmados(current: DatasetOut, day: dt.date, location: str | None) -> bool:
    # Se anuló el único TER del calendario. Las fuentes discrepan sobre el 86967.
    # El aviso se limita al paso de Portbou y conserva la oferta de TGV del Pertús.
    return (
        location in _TER_PORTBOU
        and day == dt.date(2026, 12, 23)
        and current.source_id == "sncf-horarios-abiertos"
        and current.sha256 == "6cd7e8048dc242151ce1023f9454aba8cd189edb7a9bbcbf7972d2bc9b91a636"
    )


def calendar_limits(
    source: str, start: dt.date, end: dt.date, daily: Mapping[dt.date, int]
) -> tuple[CalendarLimit, ...]:
    """Lagunas de la E1 y escasez en el fichero diario de ámbito nacional de Renfe.

    No se puede deducir una suspensión ni generalizar a otros horarios como los de temporada.
    El máximo se mide sobre la misma edición antes de filtrar por el mapa.
    """
    e1 = source == "euskotren-e1-gtfs"
    if not e1 and (source != "renfe-gtfs-av-ld-md" or not daily):
        return ()
    peak = max(daily.values(), default=0)
    limits: list[CalendarLimit] = []
    for offset in range((end - start).days + 1):
        day = start + offset * _DAY
        count = daily.get(day, 0)
        if count and (e1 or peak < 100 or 10 * count >= peak):
            continue
        kind: Literal["partial", "unavailable"] = "partial" if count else "unavailable"
        previous = limits[-1] if limits else None
        if previous and previous.kind == kind and previous.end + _DAY == day:
            limits[-1] = CalendarLimit(
                start=previous.start,
                end=day,
                kind=kind,
                min_numbers=min(previous.min_numbers, count),
                max_numbers=max(previous.max_numbers, count),
            )
        else:
            limits.append(
                CalendarLimit(start=day, end=day, kind=kind, min_numbers=count, max_numbers=count)
            )
    return tuple(limits)


@dataclass(frozen=True)
class Period:
    start: dt.date
    end: dt.date
    retrieved: dt.date
    limits: tuple[CalendarLimit, ...] = ()


def reference_period(periods: Sequence[Period]) -> Period | None:
    """Intersección de las fuentes no caducadas cuando se obtuvo la última descarga.

    No se selecciona una unión ni se descarta un horario que empieza más tarde. Una
    incompatibilidad entre calendarios aún vigentes requiere revisar las fuentes.
    """
    if not periods:
        return None
    cutoff = max(p.retrieved for p in periods)
    current = [p for p in periods if p.end >= cutoff]
    if not current:
        return None
    start = max(p.start for p in current)
    end = min(p.end for p in current)
    if len(current) < len(periods):
        start = max(start, cutoff)
    # Tomar el primer intervalo continuo que alcance la descarga o empiece después.
    # No unir dos tramos a través de una laguna de cualquiera de las fuentes.
    for limit in sorted((item for p in current for item in p.limits), key=lambda x: x.start):
        if limit.end < start or limit.start > end:
            continue
        if limit.start > max(start, cutoff):
            end = limit.start - _DAY
            break
        start = limit.end + _DAY
    return Period(start, end, cutoff) if start <= end else None


class OperatorWarnings(TypedDict):
    missing_operator_ids: list[str]
    partial_operator_ids: list[str]


@dataclass(frozen=True)
class Availability:
    missing: list[DatasetOut]
    partial: list[DatasetOut]

    def warnings(self, operators: Iterable[str]) -> OperatorWarnings:
        scope = set(operators)
        return OperatorWarnings(
            missing_operator_ids=missing_ids(self.missing, scope),
            partial_operator_ids=missing_ids(self.partial, scope),
        )


# El fichero nacional anuncia el viaje combinado de Lleida.
# Desde el 28/07/2026 se cambia al autobús en Les Borges y al tren en La Plana.
# El horario del 17/12 recupera las lanzaderas el 15 de enero. El del 18 confirma también el 16.
# Las ediciones nacionales del 19 y 22 usan el mismo calendario regional del 18.
# Las fechas se contrastan contra el ZIP en test_valls_reus. Una edición nueva
# necesita su propio cotejo, igual que los recortes de los viajes combinados.
_VALLS = "lleida-valls-sant-vicenc"
_LANZADERAS = {
    "puigverd-de-lleida-artesa",
    "juneda",
    "les-borges-blanques",
    f"{_VALLS}:lleida-pirineus:puigverd-de-lleida-artesa",
    f"{_VALLS}:puigverd-de-lleida-artesa:juneda",
    f"{_VALLS}:juneda:les-borges-blanques",
}
_ENLACES = {"lleida-pirineus", _VALLS}
_EDICIONES = {
    f"renfe-gtfs-av-ld-md-2026-{day}"
    for day in ("11-08", "11-12", "11-17", "12-16", "12-17", "12-18", "12-19", "12-22", "12-23")
}


# El 17501 y el 17050 por Caspe y los regionales de Móra (15308, 15309,
# 15311) dejan de figurar desde el 7 de enero. El horario regional se queda
# en Quinto y para una salida ofrece dos versiones. Fuentes y Val de Pilas
# solo tienen los trenes de Móra. El mismo día falta la continuación del
# 17052 y el 17503, por Monzón y Binéfar. No consta un cese de servicio.
# El ramal de Huesca no se ve afectado, aunque comparte Tardienta.
_SOLO_MORA = {"fuentes-de-ebro", "val-de-pilas"}
_EJES_ZARAGOZA = {
    "zaragoza-delicias-miraflores",
    "miraflores-caspe-reus",
    "miraflores-tardienta-lleida",
    "reus-bif-vila-seca",
    "tarragona-barcelona",
    "barcelona-sants-franca",
}
_PARADAS_ZARAGOZA = {
    "zaragoza-delicias",
    "zaragoza-portillo",
    "zaragoza-goya",
    "zaragoza-miraflores",
    "villanueva-de-gallego",
    "tardienta",
    "granen",
    "sarinena",
    "monzon-rio-cinca",
    "binefar",
    "lleida-pirineus",
    "quinto",
    "la-zaida-sastago",
    "la-puebla-de-hijar",
    "samper",
    "caspe",
    "fabara",
    "nonaspe",
    "faio-la-pobla-de-massaluca",
    "riba-roja-d-ebre",
    "flix",
    "asco",
    "mora-la-nova",
    "capcanes",
    "marca-falset",
    "les-borges-del-camp",
    "reus",
    "vila-seca",
    "tarragona",
    "altafulla-tamarit",
    "torredembarra",
    "sant-vicenc-de-calders",
    "vilanova-i-la-geltru",
    "barcelona-sants",
    "barcelona-passeig-de-gracia",
    "barcelona-estacio-de-franca",
}


def _sin_regionales_zaragoza(dataset_id: str, day: dt.date) -> bool:
    return day >= dt.date(2027, 1, 7) and dataset_id in {
        "renfe-gtfs-av-ld-md-2026-12-23",
        "renfe-gtfs-av-ld-md-2026-12-16",
        "renfe-gtfs-av-ld-md-2026-12-17",
        "renfe-gtfs-av-ld-md-2026-12-18",
        "renfe-gtfs-av-ld-md-2026-12-19",
        "renfe-gtfs-av-ld-md-2026-12-22",
    }


def _faltan_regionales_de_zaragoza(dataset: DatasetOut, day: dt.date, location: str | None) -> bool:
    if not location or not _sin_regionales_zaragoza(dataset.id, day):
        return False
    # La línea de la costa empieza en La Feredat. Los regionales de Caspe se
    # incorporan en la bifurcación de Vila-seca y no pasan por ese primer tramo.
    return (
        location in _SOLO_MORA
        or location in _PARADAS_ZARAGOZA
        or (
            location.partition(":")[0] in _EJES_ZARAGOZA
            and location != "tarragona-barcelona:bif-la-feredat:bif-vila-seca"
        )
    )


def _sin_lanzaderas(dataset_id: str, retrieved: dt.date, day: dt.date) -> bool:
    if dataset_id == "renfe-gtfs-av-ld-md-2026-12-23":
        # El cuadro de Renfe del 23 ya incluye el 24 de diciembre y los seis
        # primeros días de enero. El día 21 termina la ventana de Rodalies.
        return not (
            dt.date(2026, 12, 23) <= day <= dt.date(2027, 1, 6)
            or dt.date(2027, 1, 15) <= day <= dt.date(2027, 1, 17)
            or day == dt.date(2027, 1, 21)
        )
    if day == dt.date(2027, 1, 16) and dataset_id in {
        "renfe-gtfs-av-ld-md-2026-12-18",
        "renfe-gtfs-av-ld-md-2026-12-19",
        "renfe-gtfs-av-ld-md-2026-12-22",
    }:
        return False
    if day == dt.date(2027, 1, 15) and dataset_id in {
        "renfe-gtfs-av-ld-md-2026-12-17",
        "renfe-gtfs-av-ld-md-2026-12-18",
        "renfe-gtfs-av-ld-md-2026-12-19",
        "renfe-gtfs-av-ld-md-2026-12-22",
    }:
        return False
    return dataset_id in _EDICIONES and not (
        retrieved >= dt.date(2026, 12, 16)
        and dt.date(2026, 12, 16) <= day <= dt.date(2026, 12, 31)
        and day != dt.date(2026, 12, 24)
    )


def reference_day(ranked: Sequence[dt.date], editions: Sequence[tuple[str, dt.date]]) -> dt.date:
    """Prefiere el laborable más concurrido sin lagunas regionales conocidas.

    Se conserva el orden de tráfico y fecha si todas las opciones tienen carencias.
    La selección no cambia ningún calendario ni la disponibilidad de cada consulta.
    """
    for day in ranked:
        if not any(
            _sin_regionales_zaragoza(dataset_id, day) or _sin_lanzaderas(dataset_id, retrieved, day)
            for dataset_id, retrieved in editions
        ):
            return day
    return ranked[0]


def _navidad_raiano(dataset: DatasetOut, day: dt.date) -> bool:
    # El cuadro de la Linha do Leste ofrece cuatro trenes. En el GTFS del 19/12
    # faltan el 481 y el 482 solo en Navidad. Otra edición requiere su propio cotejo.
    return (
        day == dt.date(2026, 12, 25)
        and dataset.source_id == "cp-raiano"
        and dataset.sha256 == "ba13af42909adf89f7043842d9b0005edf553b7a1af78e4b7c9af8c3948552f1"
    )


def availability(
    datasets: Sequence[DatasetOut], day: dt.date | None, *, location: str | None = None
) -> Availability:
    """Misma preferencia por edición que active_ids_sql, también dentro de una laguna."""
    if day is None:
        return Availability([], [])
    latest: dict[str, DatasetOut] = {}
    active: dict[str, DatasetOut] = {}
    for d in sorted(datasets, key=lambda x: (x.retrieved_on, x.valid_to, x.id)):
        latest[d.source_id] = d
        if d.valid_from <= day <= d.valid_to:
            active[d.source_id] = d
    missing: list[DatasetOut] = []
    partial: list[DatasetOut] = []
    for key in sorted(latest):
        if key not in active:
            missing.append(latest[key])
            continue
        current = active[key]
        regionales = _faltan_regionales_de_zaragoza(current, day, location)
        if (
            (location in _LANZADERAS and _sin_lanzaderas(current.id, current.retrieved_on, day))
            or (regionales and location in _SOLO_MORA)
            or _sin_ter_confirmados(current, day, location)
        ):
            missing.append(current)
            continue
        for limit in current.calendar_limits:
            if limit.start <= day <= limit.end:
                (partial if limit.kind == "partial" else missing).append(current)
                break
        else:
            if (
                (location in _ENLACES and _sin_lanzaderas(current.id, current.retrieved_on, day))
                or regionales
                or _navidad_raiano(current, day)
                # Hay oferta, pero el fichero omite paradas de Arroa que sí
                # figuran en el cuadro de Euskotren. Los huecos de enero se
                # resuelven antes con calendar_limits.
                or (current.source_id == "euskotren-e1-gtfs" and current.sha256 in {E1_498, E1_506})
            ):
                partial.append(current)
    return Availability(missing, partial)


def unavailable(datasets: Sequence[DatasetOut], day: dt.date) -> list[DatasetOut]:
    """Fuentes sin cobertura en el calendario activo para la fecha."""
    return availability(datasets, day).missing


def missing_ids(gaps: Iterable[DatasetOut], operators: Iterable[str]) -> list[str]:
    """Operadores del ámbito consultado con algún horario sin cobertura."""
    return sorted(set(operators).intersection(d.operator_id for d in gaps if d.operator_id))


def segment_operators(lines: Sequence[LineSummary], line_id: str, segment_id: str) -> set[str]:
    """Incluye las líneas que comparten el tramo con su propietaria."""
    return {
        op
        for line in lines
        if line.id == line_id or segment_id in line.shared_segment_ids
        for op in line.operator_ids
    }


def node_operators(lines: Sequence[LineSummary], memberships: Iterable[str]) -> set[str]:
    """En una estación de enlace cuentan todas sus líneas."""
    ids = set(memberships)
    return {op for line in lines if line.id in ids for op in line.operator_ids}
