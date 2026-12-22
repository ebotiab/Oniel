"""Selecciona por cabeceras los servicios interurbanos de la E1. No añade paradas."""

import argparse
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path
from zipfile import ZipFile

from contraste_euskotren import clase, epoca, paradas
from contraste_fgv import calendario
from cortos_e1 import SERVICIOS, identificar, revisar
from recortar import rows, write

LINEA = "ES:Euskotren:Line:62:"
EMPRESA = "ES:Euskotren:Operator:EUS_Tren:"
ORIGEN = "https://api.transitous.org/gtfs/es_Euskotren.gtfs.zip"


def codigo(estacion):
    prefijo = "ES:Euskotren:StopPlace:"
    numero = estacion.removeprefix(prefijo).removesuffix(":")
    if not numero.isdecimal() or estacion != prefijo + numero + ":":
        raise ValueError(f"Estación ajena al catálogo de Euskotren {estacion}")
    return "ETS-" + numero


def seleccionar(original, destino):
    with ZipFile(original) as z:

        def tabla(k):
            return list(rows(z, k))

        (info,) = tabla("feed_info")
        inicio, fin = epoca(info)
        (via,) = [v for v in tabla("routes") if v["route_id"] == LINEA]
        if (via["agency_id"], via["route_type"], via["route_short_name"]) != (EMPRESA, "2", "E1"):
            raise ValueError("Revisar el producto de Euskotren")
        (agencia,) = [v for v in tabla("agency") if v["agency_id"] == EMPRESA]
        estaciones = {v["stop_id"]: v for v in tabla("stops")}
        trenes = {v["trip_id"]: v for v in tabla("trips") if v["route_id"] == LINEA}
        sem = tabla("calendar")
        exc = tabla("calendar_dates")
        dias = calendario(sem, exc)
        secuencias = defaultdict(list)
        for t in rows(z, "stop_times"):
            if t["trip_id"] in trenes:
                secuencias[t["trip_id"]].append(t)
    seleccion = []
    horas = []
    servicios = set()
    usadas = set()
    salidas = Counter()
    oferta = Counter()
    series = Counter()
    for ident, v in trenes.items():
        tiempos = secuencias[ident]
        p = paradas(tiempos, estaciones)
        tipo, _ = clase("E1", p[0][2], p[-1][2])
        calendario_viaje = dias[v["service_id"]]
        if not calendario_viaje or any(d < inicio or d > fin for d in calendario_viaje):
            raise ValueError(f"Fechas fuera de vigencia en {ident}")
        if tipo == "revisar":
            identificar([r[2] for r in p], [r[-1][:5] for r in p], calendario_viaje)
            tipo = "regional"
        series[tipo] += 1
        if tipo != "regional":
            continue
        if v.get("trip_short_name"):
            raise ValueError(f"Revisar el número comercial de {ident}")
        for d in calendario_viaje:
            if p[0][-1][-3:] != ":00":
                raise ValueError("Se necesita el segundo de salida para distinguir los trenes")
            salidas[d, p[0][-1]] += 1
            oferta[d] += 1
        seleccion.append({k: s for k, s in v.items() if k != "shape_id"})
        servicios.add(v["service_id"])
        for t in tiempos:
            usadas.add(t["stop_id"])
            horas.append({k: s for k, s in t.items() if k != "shape_dist_traveled"})
    if not salidas or max(salidas.values()) != 1:
        raise ValueError("Revisar las salidas simultáneas de la E1")
    usadas.update(
        {estaciones[k]["parent_station"] for k in usadas if estaciones[k]["parent_station"]}
    )
    claves = {k: codigo(estaciones[k]["parent_station"] or k) for k in usadas}
    with ZipFile(destino, "w") as out:
        write(out, "agency", [agencia])
        write(out, "feed_info", [info])
        write(out, "routes", [{k: v for k, v in via.items() if k != "network_id"}])
        write(out, "trips", seleccion)
        write(
            out,
            "stops",
            [
                {k: v for k, v in r.items() if k != "level_id"}
                for key, r in estaciones.items()
                if key in usadas
            ],
        )
        write(out, "stop_times", horas)
        write(out, "calendar", [r for r in sem if r["service_id"] in servicios])
        write(out, "calendar_dates", [r for r in exc if r["service_id"] in servicios])
    return {
        "original": hashlib.sha256(original.read_bytes()).hexdigest(),
        "extracto": hashlib.sha256(destino.read_bytes()).hexdigest(),
        "edición": info["feed_version"],
        "estaciones": len(set(claves.values())),
        "viajes": dict(series),
        "trenes_día": len(salidas),
        "horas": len(horas),
        "días": {str(k): n for k, n in sorted(oferta.items())},
    }


def comprobar(trains, stops):
    trains = list(trains)
    circulaciones = set()
    for tren in trains:
        nombres = [
            stops[stops[t.stop].get("parent_station") or t.stop]["stop_name"]
            for t in (tren.calls[0], tren.calls[-1])
        ]
        if tren.label != "E1" or (
            clase(tren.label, *nombres)[0] != "regional" and tuple(nombres) not in SERVICIOS
        ):
            raise ValueError(f"Tren ajeno al recorte de la E1 entre {nombres}")
        for dia in tren.dates:
            k = (dia, tren.calls[0].departure)
            if k in circulaciones:
                raise ValueError(f"Revisar salidas simultáneas {k}")
            circulaciones.add(k)
    revisar(trains, stops)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("original", type=Path)
    parser.add_argument("destino", type=Path)
    args = parser.parse_args()
    if args.original.resolve() == args.destino.resolve():
        parser.error("No se puede escribir sobre el original")
    print(json.dumps(seleccionar(args.original, args.destino), indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
