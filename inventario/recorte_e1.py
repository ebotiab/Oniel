"""Selecciona por cabeceras los servicios interurbanos de la E1. No añade paradas."""

import argparse
import hashlib
import json
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path
from zipfile import ZipFile

from bilbao_pasaia import CLAVES
from contraste_euskotren import clase, epoca, paradas
from contraste_fgv import calendario
from cortos_e1 import SERVICIOS, identificar, revisar
from recortar import rows, write

LINEA = "ES:Euskotren:Line:62:"
FCC = "ES:Euskotren:Line:Inf-56:"
DIRECTO = "ES:Euskotren:Journey:15791310:"
DIA = date(2027, 1, 2)
PROLONGACION = "2610 2665 2625 2612 2654 2632 2636 2589 2649 2582".split()
PARADAS = ["ETS-" + n for n in CLAVES + PROLONGACION]
NUEVA = (date(2026, 12, 22), date(2027, 1, 31))
ENERO = (date(2026, 12, 23), date(2027, 1, 31))
NAVIDAD = (date(2026, 12, 24), date(2027, 1, 31))
CON_DIRECTO = {NUEVA, ENERO, NAVIDAD}
EMPRESA = "ES:Euskotren:Operator:EUS_Tren:"
ORIGEN = "https://api.transitous.org/gtfs/es_Euskotren.gtfs.zip"


def codigo(estacion):
    prefijo = "ES:Euskotren:StopPlace:"
    numero = estacion.removeprefix(prefijo).removesuffix(":")
    if not numero.isdecimal() or estacion != prefijo + numero + ":":
        raise ValueError(f"Estación ajena al catálogo de Euskotren {estacion}")
    return "ETS-" + numero


def internacional(ident, dias, codigos, horas):
    if (ident, dias) != (DIRECTO, {DIA}) or codigos != PARADAS:
        raise ValueError("Revisar el directo de Matiko a Hendaia")
    puntos = {
        0: "17:52:00",
        29: "19:26:00",
        49: "20:58:00",
        50: "21:00:00",
        57: "21:20:00",
        58: "21:22:00",
        59: "21:24:00",
    }
    if any(horas[i] != hora for i, hora in puntos.items()):
        raise ValueError("Revisar las horas del directo a Hendaia")


def vigente(servicio, fin):
    """Un calendario puede pasar de la validez que declara el fichero. Se corta en ella."""
    return servicio | {"end_date": min(servicio["end_date"], fin.strftime("%Y%m%d"))}


def mismas_paradas(antes, ahora):
    """Transitous normaliza campos vacíos y redondea las coordenadas del GTFS."""
    for k in antes.keys() & ahora.keys():
        a, b = antes[k], ahora[k]
        claves = "stop_name parent_station".split()
        if any(a.get(c, "") != b.get(c, "") for c in claves) or (a.get("location_type") or "0") != (
            b.get("location_type") or "0"
        ):
            raise ValueError(f"Ha cambiado la parada de Euskotren {k}")
        if any(abs(float(a[c]) - float(b[c])) > 0.00001 for c in ("stop_lon", "stop_lat")):
            raise ValueError(f"Se ha desplazado la parada de Euskotren {k}")


def seleccionar(original, destino):
    with ZipFile(original) as z:

        def tabla(k):
            return list(rows(z, k))

        (info,) = tabla("feed_info")
        inicio, fin = epoca(info)
        (via,) = [v for v in tabla("routes") if v["route_id"] == LINEA]
        if (via["agency_id"], via["route_type"], via["route_short_name"]) != (EMPRESA, "2", "E1"):
            raise ValueError("Revisar el producto de Euskotren")
        vias = [via]
        if (inicio, fin) in CON_DIRECTO:
            (fcc,) = [v for v in tabla("routes") if v["route_id"] == FCC]
            if (fcc["agency_id"], fcc["route_type"], fcc["route_short_name"]) != (
                EMPRESA,
                "2",
                "FCC",
            ):
                raise ValueError("Revisar el servicio especial de Euskotren")
            vias.append(fcc)
        ids = {v["route_id"] for v in vias}
        (agencia,) = [v for v in tabla("agency") if v["agency_id"] == EMPRESA]
        estaciones = {v["stop_id"]: v for v in tabla("stops")}
        trenes = {v["trip_id"]: v for v in tabla("trips") if v["route_id"] in ids}
        sem = [vigente(r, fin) for r in tabla("calendar")]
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
        calendario_viaje = dias[v["service_id"]]
        if not calendario_viaje or any(d < inicio or d > fin for d in calendario_viaje):
            raise ValueError(f"Fechas fuera de vigencia en {ident}")
        if v["route_id"] == FCC and (p[0][2], p[-1][2]) == ("Matiko-Bilbao", "Hendaia"):
            if v.get("direction_id") != "1":
                raise ValueError("Revisar el sentido a Hendaia")
            internacional(
                ident,
                calendario_viaje,
                [codigo(r[1]) for r in p],
                [r[-1] for r in p],
            )
            tipo = "internacional"
        else:
            producto = "FCC" if v["route_id"] == FCC else "E1"
            tipo, _ = clase(producto, p[0][2], p[-1][2])
            if tipo == "excluido" and producto == "FCC":
                series["Lezama"] += 1
                continue
        if tipo == "revisar":
            identificar([r[2] for r in p], [r[-1][:5] for r in p], calendario_viaje, inicio, fin)
            tipo = "regional"
        series[tipo] += 1
        if tipo not in {"regional", "internacional"}:
            continue
        if any(
            t.get(k, "") not in {"0", ""} for t in tiempos for k in ("pickup_type", "drop_off_type")
        ):
            raise ValueError(f"Revisar los permisos del viaje {ident}")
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
    if (inicio, fin) in CON_DIRECTO and series["internacional"] != 1:
        raise ValueError("Falta la expedición del 2 de enero")
    if not salidas or max(salidas.values()) != 1:
        raise ValueError("Revisar las salidas simultáneas de la E1")
    usadas.update(
        {estaciones[k]["parent_station"] for k in usadas if estaciones[k]["parent_station"]}
    )
    claves = {k: codigo(estaciones[k]["parent_station"] or k) for k in usadas}
    with ZipFile(destino, "w") as out:
        write(out, "agency", [agencia])
        write(out, "feed_info", [info])
        write(
            out, "routes", [{k: v for k, v in ruta.items() if k != "network_id"} for ruta in vias]
        )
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


def comprobar(trains, stops, periodo=(date(2026, 12, 19), date(2027, 1, 24))):
    trains = list(trains)
    circulaciones = set()
    directos = 0
    for tren in trains:
        nombres = [
            stops[stops[t.stop].get("parent_station") or t.stop]["stop_name"]
            for t in (tren.calls[0], tren.calls[-1])
        ]
        if tren.label == "FCC":
            codigos = [codigo(stops[t.stop].get("parent_station") or t.stop) for t in tren.calls]
            horas = [
                f"{t.departure // 3600:02}:{t.departure % 3600 // 60:02}:{t.departure % 60:02}"
                for t in tren.calls
            ]
            if tren.route != FCC or not all(t.boarding and t.alighting for t in tren.calls):
                raise ValueError("Revisar la ruta y los permisos del directo a Hendaia")
            internacional(tren.trip, tren.dates, codigos, horas)
            directos += 1
        elif tren.label != "E1" or (
            clase(tren.label, *nombres)[0] != "regional" and tuple(nombres) not in SERVICIOS
        ):
            raise ValueError(f"Tren ajeno al recorte de la E1 entre {nombres}")
        for dia in tren.dates:
            k = (dia, tren.calls[0].departure)
            if k in circulaciones:
                raise ValueError(f"Revisar salidas simultáneas {k}")
            circulaciones.add(k)
    if directos != int(periodo in CON_DIRECTO):
        raise ValueError("Revisar la edición del directo a Hendaia")
    revisar(trains, stops, *periodo)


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
