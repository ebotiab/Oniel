"""Contrasta los regionales gallegos con la C1 de Ferrol, sin importar sus horarios."""

import argparse
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path
from zipfile import ZipFile

from horarios import ROOT, calendars, read_trains, seconds
from recortar import rows

NUMEROS = frozenset("71800 71801 71802 71803 71811 71813 71830 71832".split())


def c1(cercanias: Path):
    ofertas = {}
    with ZipFile(cercanias) as z:
        calendario = calendars(rows(z, "calendar"), rows(z, "calendar_dates"))
        lineas = {
            r["route_id"]
            for r in rows(z, "routes")
            if r["route_id"].startswith("46") and r["route_short_name"] == "C1"
        }
        viajes = {
            r["trip_id"]: r["service_id"]
            for r in rows(z, "trips")
            if r["route_id"] in lineas and r["trip_id"][-7:-2] in NUMEROS
        }
        paradas = defaultdict(list)
        for r in rows(z, "stop_times"):
            if r["trip_id"] in viajes:
                paradas[r["trip_id"]].append(
                    (
                        int(r["stop_sequence"]),
                        r["stop_id"],
                        seconds(r["arrival_time"]),
                        seconds(r["departure_time"]),
                    )
                )
        for clave, servicio in viajes.items():
            secuencia = sorted(paradas[clave])
            if len(secuencia) != 24 or {secuencia[0][1], secuencia[-1][1]} != {"21010", "05139"}:
                raise ValueError(f"Revisar el tramo de la C1 en {clave}")
            for dia in calendario[servicio]:
                par = (clave[-7:-2], dia)
                if par in ofertas:
                    raise ValueError(f"Dos ofertas de la C1 para {par}")
                ofertas[par] = secuencia
    return ofertas


def cotejo(cercanias: Path, regionales: Path):
    ofertas = c1(cercanias)
    primero = min(d for n, d in ofertas)
    ultimo = max(d for n, d in ofertas)
    locales = []
    compartidos = Counter()
    diferencias = Counter()
    for tren in read_trains("renfe", regionales)[0]:
        if tren.number not in NUMEROS:
            continue
        for dia in tren.dates:
            if not primero <= dia <= ultimo:
                continue
            clave = (tren.number, dia)
            secuencia = ofertas.pop(clave)
            tramo = tren.calls[:24] if tren.sequence[0] == "21010" else tren.calls[-24:]
            if tuple(r[1] for r in secuencia) != tuple(c.stop for c in tramo):
                raise ValueError(f"Revisar paradas y sentido de {clave}")
            for (_, estacion, llegada, salida), parada in zip(secuencia, tramo, strict=True):
                if llegada != parada.arrival:
                    raise ValueError(f"Revisar la llegada de {clave} a {estacion}")
                if salida != parada.departure:
                    diferencias[f"{tren.number} {estacion} {salida - parada.departure} s"] += 1
            if len(tren.calls) == 24:
                if secuencia[0][0] != 1 or any(
                    c.departure != r[3] for c, r in zip(tramo, secuencia, strict=True)
                ):
                    raise ValueError(f"Las dos ofertas de {clave} no coinciden por completo")
                locales.append([tren.number, dia.isoformat(), tren.trip])
            elif "05193" in tren.sequence:
                compartidos[tren.number] += 1
            else:
                raise ValueError(f"Verificar la continuación de {clave}")
    return dict(
        fuente_c1="https://ssl.renfe.com/ftransit/Fichero_CER_FOMENTO/fomento_transit.zip",
        huella_c1=hashlib.sha256(cercanias.read_bytes()).hexdigest(),
        huella_regionales=hashlib.sha256(regionales.read_bytes()).hexdigest(),
        desde=primero.isoformat(),
        hasta=ultimo.isoformat(),
        solo_c1=sorted([n, d.isoformat()] for n, d in ofertas),
        coincidencias_completas=sorted(locales),
        regionales_hasta_ribadeo_o_mas=dict(sorted(compartidos.items())),
        diferencias_en_salidas_de_la_oferta_local=dict(sorted(diferencias.items())),
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cercanias", type=Path)
    parser.add_argument(
        "--renfe", type=Path, default=ROOT / "originales/google_transit_av_ld_md_2026-12-18.zip"
    )
    args = parser.parse_args()
    print(json.dumps(cotejo(args.cercanias, args.renfe), ensure_ascii=False, indent=2))
