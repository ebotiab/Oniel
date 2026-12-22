"""Cruza la anulación de las paradas con el recorte de SNCF en ambos sentidos."""

import gzip
import hashlib
import json
import xml.etree.ElementTree as ET
from pathlib import Path

HERE = Path(__file__).resolve().parent
DAY = "2026-12-22"
AFTERNOON = "f34010793de22ae596318e8d7bfb336fa1f335b6328f075c5089f26922f87c75"


def read_journey(data, expected, number):
    if hashlib.sha256(data).hexdigest() != expected:
        raise ValueError(f"Ha cambiado la fuente del {number}")
    root = ET.fromstring(data)
    [train] = [
        e
        for e in root.findall(".//{*}EstimatedVehicleJourney")
        if e.findtext(".//{*}DataFrameRef") == DAY
        and e.findtext(".//{*}DatedVehicleJourneyRef", "").startswith(
            "FR:VehicleJourney::" + number
        )
        and e.findtext("{*}VehicleMode") == "rail"
    ]
    return root.findtext(".//{*}ResponseTimestamp"), train


def inspect(train, number):
    incoming = number == "86985"
    endpoint = "Destination" if incoming else "Origin"
    if train.findtext("{*}" + endpoint + "Ref") != "87781104":
        raise ValueError("Revisar el límite de Narbonne")
    calls = [
        c
        for c in train.iter()
        if c.tag.rpartition("}")[-1] in {"EstimatedCall", "RecordedCall"}
        and c.findtext("{*}StopPointRef", "").split(":")[-1] in {"87781104", "87785006", "87785956"}
    ]
    expected = ["Narbonne", "Cerbère", "Port-Bou"]
    if [c.findtext("{*}StopPointName") for c in calls] != (
        expected if incoming else expected[::-1]
    ):
        raise ValueError("El orden de las dependencias no coincide")
    rows = []
    for c in calls:
        place = c.findtext("{*}StopPointName")
        cancelled = c.findtext("{*}Cancellation", "false")
        if cancelled != ("false" if place == "Narbonne" else "true"):
            raise ValueError(f"Revisar la anulación del {number} en {place}")
        instant = c.findtext("{*}AimedArrivalTime" if incoming else "{*}AimedDepartureTime")
        if not instant or not instant.startswith(DAY + "T"):
            raise ValueError("Falta la hora de la parada")
        if place == "Port-Bou" and instant[11:16] != ("15:47" if incoming else "16:02"):
            raise ValueError("Hora distinta en Portbou")
        rows.append(
            {
                "parada": place,
                "hora_programada": instant,
                "anulada": cancelled == "true",
                "mensaje": c.tag.rpartition("}")[-1],
            }
        )
    return rows


def check():
    meta = json.loads((HERE / "seleccion.json").read_bytes())
    summary = json.loads((HERE / "resultado.json").read_bytes())
    missing = {r["tren"] for r in summary["bajas_en_Portbou"] if r["fecha"] == DAY}
    if missing != {"86985", "86994"}:
        raise ValueError("Revisar las bajas del día 22 en el GTFS")
    results = []
    for number, name, digest in [
        ("86985", "previsiones.xml.gz", meta["estimaciones"]["original"]),
        ("86994", "tarde.xml.gz", AFTERNOON),
    ]:
        stamp, train = read_journey(gzip.decompress((HERE / name).read_bytes()), digest, number)
        results.append(
            {
                "tren": number,
                "respuesta": stamp,
                "paradas": inspect(train, number),
            }
        )
    return results


if __name__ == "__main__":
    print(json.dumps(check(), indent=2, ensure_ascii=False))
