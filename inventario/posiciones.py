"""Contraste puntual de la posición publicada por Renfe con la red del gestor."""

from __future__ import annotations

import gzip
import json
from datetime import datetime
from zoneinfo import ZoneInfo

from shapely import Point, STRtree

import hospitalet
from horarios import ROOT
from programa import PAT_DAYS, TRANSFER
from red import TO_GRID, checked_path

REFUERZOS = TRANSFER - {"17041", "18170"}
REAPERTURA = {"08061", "02061", "08260", "08261", "08071", "02067", "02075"}
ENLACES = {"08072", "05871", "13202", "13203", "18031"}
DELICIAS = {"00437", "00438", "00530", "00533", "00562", "00563", "00621", "00622"}
CANFRANC = {"15645", "15640"}
PADRUN = {"04060", "04170", "04110", "04140", "12100"}
VILLALLANA = {"04060", "04080", "04110", "04140", "04170", "04190", "04280"}
LEON = {"00621", "00622", "04088", "04179", "04060", "04161", "12601", "12604", "12613"}
PISUERGA = {
    "00631",
    "00632",
    "00621",
    "00622",
    "04073",
    "04143",
    "04142",
    "04192",
    "04193",
    "04086",
    "04186",
    "04167",
    "18061",
    "18063",
    "18012",
    "18014",
}
VILAFRANCA = {"15032", "15035", "17050", "17056", "17501", "17505", "18093", "18096"}


def positions(model, base=ROOT):
    """Una observación cercana no decide el trazado. Informa también de paralelas a 10 m."""
    sources = json.loads((base / "fuentes.json").read_text())
    sections = [s for s in model.sections.values() if s.path is not None]
    tree = STRtree([s.path for s in sections])
    for key, meta in sorted(sources.items()):
        if not key.startswith(("posiciones-", "incidencias-")):
            continue
        with gzip.open(checked_path(sources, key, base)) as f:
            data = json.load(f)
        stamp = datetime.fromtimestamp(int(data["header"]["timestamp"]), ZoneInfo("Europe/Madrid"))
        for item in data["entity"]:
            update = item.get("vehicle", item.get("tripUpdate", {}))
            trip = update.get("trip", {})
            code = trip.get("tripId", "")
            number = code[:5]
            if (
                number
                not in REFUERZOS
                | VILAFRANCA
                | REAPERTURA
                | ENLACES
                | DELICIAS
                | CANFRANC
                | PISUERGA
                | LEON
                | PADRUN
                | VILLALLANA
            ):
                continue
            row = (meta["consulta"], stamp.isoformat(), key, code)
            if trip.get("scheduleRelationship") == "CANCELED":
                yield *row, "supresión comunicada", "", "", ""
                continue
            if "position" not in update:
                continue
            p = update["position"]
            point = Point(*TO_GRID(p["longitude"], p["latitude"]))
            yield locate(point, row, "posición", sections, tree)
    for key, meta in sorted(sources.items()):
        if not key.startswith("archivo-renfe-"):
            continue
        with gzip.open(checked_path(sources, key, base)) as f:
            capture = json.load(f)
        for train in capture["tr"]:
            stamp = datetime.fromtimestamp(int(train[7]), ZoneInfo("Europe/Madrid"))
            # El archivo usa enteros en cienmilésimas. El día de salida del horario
            # puede ser el anterior al del paso por L’Hospitalet.
            point = Point(*TO_GRID(train[2] / 100_000, train[1] / 100_000))
            row = (meta["consulta"], stamp.isoformat(), key, train[0])
            yield locate(point, row, "posición archivada", sections, tree)

    yield from hospitalet.observaciones(base, sections, tree)


def locate(point, row, state, sections, tree):
    close = sorted(
        (point.distance(sections[i].path), sections[i].key)
        for i in tree.query(point, predicate="dwithin", distance=10)
    )
    if not close:
        return *row, "fuera del margen", "", "", ""
    else:
        distance, first = close[0]
        return *row, state, first, round(distance, 1), " ".join(k for _, k in close[1:])


def supported(pattern):
    """No prolongar el desvío de diciembre a otros números o días con los mismos extremos."""
    if pattern.group != "AV+MD" or set(pattern.sequence) != {"18000", "37200"}:
        return True
    return (
        pattern.operator == "renfe"
        and set(pattern.trains) <= REFUERZOS
        and pattern.dates <= PAT_DAYS
    )
