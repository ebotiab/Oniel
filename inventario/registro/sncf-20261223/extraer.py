"""Seleccionar anuncios y previsiones de SNCF, sin inferir un cruce de frontera."""

from __future__ import annotations

import gzip
import hashlib
import json
import re
import sys
from datetime import datetime
from pathlib import Path
from xml.etree import ElementTree as ET
from zoneinfo import ZoneInfo

from google.transit.gtfs_realtime_pb2 import FeedMessage, TripDescriptor, TripUpdate

ZONA = ZoneInfo("Europe/Madrid")
OBJETIVOS = {"86967", "86969", "86979", "86983"}
PUERTOS = {"71793150", "87785956"}
NOMBRE = re.compile(r"(?<![0-9])(?:86967|86969|86979|86983)(?![0-9])|port[- ]?bou", re.IGNORECASE)


def instante(t):
    return datetime.fromtimestamp(t, ZONA).isoformat() if t else None


def texto(n, k):
    return n.findtext(".//{*}" + k)


def codigo(s):
    return (s or "")[-8:]


def siri(datos):
    t = ET.fromstring(datos)
    trenes = []
    for z in t.findall(".//{*}EstimatedVehicleJourney"):
        ref = texto(z, "VehicleJourneyRef") or ""
        m = re.search(r"VehicleJourney::(\d{5})", ref)
        llamadas = []
        for x in z.iter():
            tipo = x.tag.rpartition("}")[-1]
            if tipo not in ("EstimatedCall", "RecordedCall"):
                continue
            llamadas.append(
                {
                    "punto": codigo(texto(x, "StopPointRef")),
                    "nombre": texto(x, "StopPointName"),
                    "tipo": tipo,
                    "orden": texto(x, "Order"),
                    "anulada": texto(x, "Cancellation"),
                    **{
                        k: texto(x, k)
                        for k in (
                            "AimedArrivalTime",
                            "ExpectedArrivalTime",
                            "ActualArrivalTime",
                            "AimedDepartureTime",
                            "ExpectedDepartureTime",
                            "ActualDepartureTime",
                        )
                        if texto(x, k)
                    },
                }
            )
        if not (
            (m and m[1] in OBJETIVOS)
            or any(x["punto"] in PUERTOS for x in llamadas)
            or codigo(texto(z, "DestinationRef")) in PUERTOS
            or codigo(texto(z, "OriginRef")) in PUERTOS
        ):
            continue
        trenes.append(
            {
                "referencia": ref,
                "registro": texto(z, "RecordedAtTime"),
                "origen": texto(z, "OriginName"),
                "destino": texto(z, "DestinationName"),
                "anulada": z.findtext("{*}Cancellation"),
                "paradas": llamadas,
            }
        )
    return {"respuesta": texto(t, "ResponseTimestamp"), "trenes": trenes}


def avisos(m):
    resultado = []
    for e in m.entity:
        if not e.HasField("alert"):
            continue
        a = e.alert
        directos = [
            s
            for s in a.informed_entity
            if codigo(s.stop_id) in PUERTOS or NOMBRE.search(s.trip.trip_id)
        ]
        mencion = any(
            NOMBRE.search(x.text)
            for campo in (a.header_text, a.description_text)
            for x in campo.translation
        )
        if directos or mencion:
            resultado.append(
                {
                    "id": e.id,
                    "efecto": a.effect,
                    "por_texto": mencion,
                    "entidades": [[s.trip.trip_id, s.stop_id] for s in directos],
                }
            )
    return resultado


def rt(datos, alertas):
    m = FeedMessage()
    m.ParseFromString(datos)
    if not m.IsInitialized():
        raise ValueError("GTFS-RT incompleto")
    respuesta = instante(m.header.timestamp)
    if alertas:
        return {"respuesta": respuesta, "avisos": avisos(m)}
    trenes = []
    for e in m.entity:
        if not e.HasField("trip_update"):
            continue
        t = e.trip_update
        if not (
            NOMBRE.search(t.trip.trip_id)
            or any(codigo(s.stop_id) in PUERTOS for s in t.stop_time_update)
        ):
            continue
        trenes.append(
            {
                "referencia": t.trip.trip_id,
                "registro": instante(t.timestamp),
                "fecha": t.trip.start_date,
                "estado": TripDescriptor.ScheduleRelationship.Name(t.trip.schedule_relationship),
                "paradas": [
                    {
                        "punto": s.stop_id,
                        "estado": TripUpdate.StopTimeUpdate.ScheduleRelationship.Name(
                            s.schedule_relationship
                        ),
                        "llegada": instante(s.arrival.time),
                        "salida": instante(s.departure.time),
                    }
                    for s in t.stop_time_update
                ],
            }
        )
    return {"respuesta": respuesta, "trenes": trenes}


def leer(carpeta, hora):
    if not re.fullmatch(r"[0-2]\d[0-5]\d", hora):
        raise ValueError(hora)
    seleccion = {}
    for tipo, ext in [
        ("SIRI", "siri.xml"),
        ("trenes", "gtfs-rt-trip-updates"),
        ("avisos", "gtfs-rt-service-alerts"),
    ]:
        ruta = carpeta / f"sncf-20261223-{hora}-{ext}.gz"
        datos = gzip.decompress(ruta.read_bytes())
        parcial = siri(datos) if tipo == "SIRI" else rt(datos, tipo == "avisos")
        seleccion[tipo] = {"sha256": hashlib.sha256(datos).hexdigest(), **parcial}
    return seleccion


if __name__ == "__main__":
    print(
        json.dumps(
            {h: leer(Path(sys.argv[1]), h) for h in sys.argv[2:]},
            ensure_ascii=False,
            indent=2,
            sort_keys=True,
        )
    )
