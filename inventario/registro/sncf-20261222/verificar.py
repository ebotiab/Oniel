"""Cruza el GTFS de SNCF del 22 con el del 18 y contrasta Narbonne en SIRI ET."""

import gzip
import hashlib
import json
import xml.etree.ElementTree as ET
from collections import Counter
from datetime import date
from pathlib import Path

from ediciones_sncf import expand

HERE = Path(__file__).resolve().parent
BASE = HERE.parents[1] / "originales" / "sncf_2026-12-18.zip"
CORTE = date(2026, 12, 22)
PORT = "StopPoint:OCETrain TER-71793150"
CERBERE = "StopPoint:OCETrain TER-87785006"


def check_et(raw):
    root = ET.fromstring(raw)

    def val(e, k):
        return e.findtext(f".//{{*}}{k}")

    rows = []
    for journey in root.iter():
        if not journey.tag.endswith("}EstimatedVehicleJourney"):
            continue
        ref = val(journey, "DatedVehicleJourneyRef") or ""
        if val(journey, "DataFrameRef") != str(CORTE) or not ref.startswith(
            "FR:VehicleJourney::86985"
        ):
            continue
        if (
            val(journey, "VehicleMode") != "rail"
            or val(journey, "OriginRef") != "87765008"
            or val(journey, "OriginAimedDepartureTime") != "2026-12-22T11:35:00+01:00"
        ):
            raise ValueError("Revisar el servicio desde Avignon Centre")
        if (
            val(journey, "DestinationRef") != "87781104"
            or val(journey, "DestinationName") != "Narbonne"
            or val(journey, "DestinationAimedArrivalTime") != "2026-12-22T13:53:00+01:00"
        ):
            raise ValueError("Revisar destino del 86985")
        rows.append(
            {
                "tren": "86985",
                "origen": val(journey, "OriginName"),
                "destino": val(journey, "DestinationName"),
                "hora_de_llegada_prevista": val(journey, "DestinationAimedArrivalTime"),
                "registro": val(journey, "RecordedAtTime"),
                "respuesta": val(root, "ResponseTimestamp"),
            }
        )
    [service] = rows
    return service


def check():
    meta = json.loads((HERE / "seleccion.json").read_bytes())
    raw = gzip.decompress((HERE / "previsiones.xml.gz").read_bytes())
    current = HERE / "recorte.zip"
    for b, h in [
        (raw, meta["estimaciones"]["original"]),
        (current.read_bytes(), meta["extract"]["sha256"]),
        (BASE.read_bytes(), "d58b5b4ccf1f0b36f9a4745c13b7e26c998eb3fa0ca82cbabeb703a12143fff3"),
    ]:
        if hashlib.sha256(b).hexdigest() != h:
            raise ValueError("La huella de origen ha cambiado")
    original, stops = expand(BASE)
    update, other = expand(current)
    if stops != other:
        raise ValueError("Cambios en el catálogo de paradas")
    end = min(max(k[0] for k in source) for source in (original, update))
    a, b = ({k: v for k, v in x.items() if CORTE <= k[0] <= end} for x in (original, update))
    bus = json.loads((HERE / "autocar.json").read_bytes())
    [trip] = bus["trips"]
    [route] = bus["routes"]
    [calendar] = bus["calendar_dates"]
    stops = sorted(bus["stop_times"], key=lambda r: int(r["stop_sequence"]))
    if (
        route["route_short_name"] != "K8"
        or trip["route_id"] != route["route_id"]
        or trip["trip_headsign"] != "459994"
        or [trip["trip_id"]] != meta["criterion"]["excluded_coaches"]
        or calendar != {"service_id": trip["service_id"], "date": "20261222", "exception_type": "1"}
        or {r["trip_id"] for r in stops} != {trip["trip_id"]}
        or [(r["stop_id"], r["departure_time"]) for r in stops]
        != [
            ("StopPoint:OCECar TER-71793150", "16:15:00"),
            ("StopPoint:OCECar TER-87785006", "16:35:00"),
        ]
        or (CORTE, "459994") in b
    ):
        raise ValueError("Revisar el autocar de la K8")
    if b.keys() - a.keys():
        raise ValueError("Hay altas sin revisar")
    lost = []
    changed = []
    for day, n in sorted(a):
        key = day, n
        line, _, calls = a[key]
        if key not in b:
            if {calls[0].stop, calls[-1].stop}.isdisjoint({PORT}) or CERBERE not in {
                r.stop for r in calls
            }:
                raise ValueError(f"Revisar la frontera de {key}")
            lost.append(
                {
                    "fecha": str(day),
                    "tren": n,
                    "línea": line,
                    "sentido": "de Portbou" if calls[0].stop == PORT else "a Portbou",
                }
            )
        elif a[key] != b[key]:
            new = b[key][2]
            if [r for r in calls if "-71" in r.stop] != [r for r in new if "-71" in r.stop]:
                raise ValueError("Ha cambiado una parada en España")
            diff = []
            for old, now in zip(calls, new, strict=True):
                if old.stop != now.stop and (str(day), n, old.stop[-8:], now.stop[-8:]) not in {
                    ("2027-05-29", "9711", "87703975", "87775007"),
                    ("2027-05-29", "9711", "87688887", "87773002"),
                }:
                    raise ValueError("Cambio de parada sin revisar")
                if old != now:
                    diff.append(
                        {
                            "parada_anterior": old.stop,
                            "parada_actual": now.stop,
                            "antes": [old.arrival, old.departure],
                            "ahora": [now.arrival, now.departure],
                        }
                    )
            changed.append(
                {"fecha": str(day), "tren": n, "diferencias_en_segundos_desde_medianoche": diff}
            )
    if (
        Counter(r["fecha"] for r in lost) != {"2026-12-22": 2, "2026-12-23": 12}
        or len(changed) != 7
    ):
        raise ValueError("Revisar los días que cambian")
    return {
        "desde": str(CORTE),
        "hasta": str(end),
        "antes": len(a),
        "ahora": len(b),
        "idénticos": len(b) - len(changed),
        "bajas_en_Portbou": lost,
        "cambios_en_Francia": changed,
        "contraste_SIRI": check_et(raw),
    }


if __name__ == "__main__":
    print(json.dumps(check(), ensure_ascii=False, indent=2))
