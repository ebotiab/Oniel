"""Cruza cada paso observado con las dos ediciones del horario de Renfe."""

import csv
import gzip
import hashlib
import io
import json
import sys
import zipfile
from collections import defaultdict
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from extraer import DIAS
from verificar import evaluar

MADRID = ZoneInfo("Europe/Madrid")
DIA = date(2026, 12, 21)
NUMEROS = {"04060", "04080", "04110", "04140", "04170", "04190", "37190"}
FICHAS = {"132 hacia Ablaña": "variante-olloniego", "061300170": "villallana-ujo"}
BASE = Path(__file__).parent


def comprobar(condicion, caso):
    if not condicion:
        raise ValueError(f"No se puede identificar el paso. Revisar {caso}")


def tabla(z, nombre):
    with z.open(nombre + ".txt") as f:
        for row in csv.DictReader(io.TextIOWrapper(f, encoding="utf-8-sig")):
            yield {k.strip(): v.strip() for k, v in row.items()}


def calendario(z, dia=DIA):
    fecha = dia.strftime("%Y%m%d")
    semana = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
    activos = {
        r["service_id"]
        for r in tabla(z, "calendar")
        if r["start_date"] <= fecha <= r["end_date"] and r[semana[dia.weekday()]] == "1"
    }
    for r in tabla(z, "calendar_dates"):
        if r["date"] != fecha:
            continue
        comprobar(r["exception_type"] in ("1", "2"), "excepción")
        (activos.add if r["exception_type"] == "1" else activos.discard)(r["service_id"])
    return activos


def servicios(archivo, dia=DIA):
    with zipfile.ZipFile(archivo) as z:
        activos = calendario(z, dia)
        por_viaje = {
            r["trip_id"]: r["trip_short_name"]
            for r in tabla(z, "trips")
            if r["trip_short_name"] in NUMEROS and r["service_id"] in activos
        }
        llamadas = defaultdict(list)
        for r in tabla(z, "stop_times"):
            if r["trip_id"] in por_viaje:
                llamadas[r["trip_id"]].append(
                    (
                        int(r["stop_sequence"]),
                        r["stop_id"],
                        r["arrival_time"],
                        r["departure_time"],
                        r.get("pickup_type", "0"),
                        r.get("drop_off_type", "0"),
                    )
                )
    comprobar(set(llamadas) == set(por_viaje) and set(por_viaje.values()) == NUMEROS, archivo)
    return {
        n: {t: sorted(llamadas[t]) for t in por_viaje if por_viaje[t] == n} for n in sorted(NUMEROS)
    }


def paradas(tren):
    return sorted(tuple(tuple(a[1:]) for a in b) for b in tren.values())


def consecutivas(tren):
    # El segundo identificador del 04190 repite desde León las últimas paradas.
    tramos = sorted(tren.values(), key=len, reverse=True)
    tronco = tramos[0]
    for tramo in tramos[1:]:
        parte = tronco[-len(tramo) :]
        comprobar(
            parte[0][1] == tramo[0][1] == "15100" and parte[0][3] == tramo[0][3],
            tramo[0],
        )
        comprobar(
            [a[1:] for a in parte[1:]] == [b[1:] for b in tramo[1:]],
            "paradas compartidas",
        )
    return [p[1] for p in tronco]


def cargar(registro, dia=DIA, consulta="2026-12-22"):
    datos = json.loads((registro / "fuentes.json").read_bytes())
    comprobar(datos["consulta"] == consulta, "consulta")
    original = gzip.decompress((registro / f"posiciones_{dia}.csv.gz").read_bytes())
    comprobar(hashlib.sha256(original).hexdigest() == datos["sha256_csv"], "extracto")
    posiciones = defaultdict(list)
    for r in csv.DictReader(io.StringIO(original.decode())):
        if r["trip_id"][:5] not in NUMEROS:
            continue
        t = datetime.fromtimestamp(int(r["reported_at"]), MADRID)
        comprobar(
            t.date() == dia
            and datetime.fromtimestamp(int(r["received_at"]), MADRID).date() == dia
            and r["source"] == "renfe_ld",
            t,
        )
        posiciones[t.isoformat(), r["trip_id"][:5]].append(r)
    return posiciones


def identificar(puntos, raw, tren, numero, destino):
    vistos = set()
    for hora, *_ in puntos:
        registros = raw.get((hora, numero), [])
        coordenadas = {(r["lon"], r["lat"]) for r in registros}
        comprobar(len(coordenadas) == 1 and not coordenadas & vistos, (numero, hora))
        vistos.update(coordenadas)
        comprobar({r["trip_id"] for r in registros} == set(tren), (numero, hora, "viaje"))
        comprobar(
            {r["stop_id"] for r in registros} in ({destino}, {"", destino}),
            (numero, hora, "parada"),
        )
    return len(vistos)


def calcular(inventario, registro=BASE):
    return contrastar(inventario, registro, DIA, "2026-12-22", "20261221-0203", 8)


def contrastar(inventario, registro, dia, consulta, edicion, cantidad):
    origen = inventario / "originales/google_transit_av_ld_md_2026-12-19.zip"
    actual = inventario / f"registro/renfe-{edicion}/originales/google_transit_av_ld_md_{dia}.zip"
    a, b = servicios(origen, dia), servicios(actual, dia)
    for n in NUMEROS:
        comprobar(paradas(a[n]) == paradas(b[n]), n)
    # Se comprueba cada rama aunque cambien sus identificadores.
    comprobar(all(not set(a[n]) & set(b[n]) for n in NUMEROS), "identificadores")
    raw = cargar(registro, dia, consulta)
    previos = DIAS[:]
    try:
        DIAS[:] = [dia.strftime("%Y%m%d")]
        control = evaluar(registro, f"posiciones_{dia}.csv.gz")
    finally:
        DIAS[:] = previos
    comprobar(
        json.loads(json.dumps(control)) == json.loads((registro / "contraste.json").read_bytes()),
        "control espacial",
    )
    salida = []
    for c in control["circulaciones"]:
        if c["resultado"] not in FICHAS:
            continue
        n = c["numero"]
        comprobar(c["fecha"] == dia.isoformat(), n)
        sec = consecutivas(a[n])
        i = sec.index("15211")
        if c["resultado"] == "061300170" and sec[i + 1] == "15203":
            i += 1
        o, d = sec[i : i + 2]
        qty = identificar(c["puntos"], raw, b[n], n, d)
        salida.append(
            [
                c["fecha"],
                n,
                FICHAS[c["resultado"]],
                o,
                d,
                qty,
                "+".join(sorted(b[n])),
                "+".join(sorted(a[n])),
            ]
        )
    comprobar(len(salida) == len({(r[1], r[2]) for r in salida}) == cantidad, "circulaciones")
    return sorted(salida)


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit("Indicar el directorio del inventario y el TSV de salida")
    filas = calcular(Path(sys.argv[1]).resolve())
    with Path(sys.argv[2]).open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, delimiter="\t", lineterminator="\n")
        w.writerow(
            [
                "fecha",
                "número",
                "ficha",
                "desde",
                "hasta",
                "puntos",
                "identificador_del_21",
                "identificador_del_19",
            ]
        )
        w.writerows(filas)
    print(len(filas), sum(r[5] for r in filas))
