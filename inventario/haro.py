"""Cruce independiente de los dos cortes de Haro con las posiciones del 00437 y 00438."""

import json
from collections import defaultdict
from datetime import date, datetime, timedelta
from itertools import pairwise

from shapely import Point

import historial_renfe as archivo
from red import ROOT, TO_GRID, features, project

FECHAS = tuple(date(2026, 11, d) for d in (21, 22, 23, 28, 29)) + tuple(
    date(2026, 12, d) for d in (12, 13, 14)
)
NUMEROS = ("00437", "00438")
FICHERO = "haro-renfe_2026-12-21.csv.gz"
TRAMOS = ("017000080", "017000090", "017000100")
ESTACIONES = ("81100", "81002", "81001", "B8100")
CORTES = (FECHAS[0], FECHAS[1], FECHAS[5], FECHAS[6])
REANUDACIONES = (FECHAS[2], FECHAS[7])


def geometria(base=ROOT):
    fichas = features(json.loads((base / "fuentes.json").read_text()), "tramos", "CODTRAMO", base)
    tramos = {}
    for codigo, (a, b) in zip(TRAMOS, pairwise(ESTACIONES), strict=True):
        f = fichas[codigo]
        p = f["properties"]
        if (p["DEPORIGEN"], p["DEPDESTINO"]) != (a, b) or not p["COD_LINEA"].startswith("700 "):
            raise ValueError(f"Revisar el tramo de la línea 700 {codigo}")
        tramos[codigo] = project(f)
    if any(
        Point(a.coords[-1]).distance(Point(b.coords[0])) > 1 for a, b in pairwise(tramos.values())
    ):
        raise ValueError("Discontinuidad en Haro")
    return tramos


def seleccionar(filas, tramos):
    for recibido, n, fila in filas:
        if not (fila["lat"] and fila["lon"]):
            continue
        lat, lon = float(fila["lat"]), float(fila["lon"])
        if not (-3.1 < lon < -2.4 and 42.37 < lat < 42.75):
            continue
        pt = Point(*TO_GRID(lon, lat))
        for codigo, eje in tramos.items():
            if eje.distance(pt) >= 2:
                continue
            metros = eje.project(pt)
            if min(metros, eje.length - metros) <= 1500:
                continue
            emitido = datetime.fromtimestamp(int(fila["reported_at"]), archivo.ZONA)
            if not timedelta() <= recibido - emitido <= timedelta(seconds=20):
                continue
            dia = recibido.date()
            if dia in CORTES:
                raise ValueError(f"Revisar la posición interior del {dia}")
            # Una posición puede aparecer con varios identificadores de viaje.
            # Un solo identificador por número y fecha basta para el contraste.
            if fila["trip_id"] == n + "1" + dia.isoformat():
                yield (dia, n), codigo, (recibido, emitido, metros, fila)


def comprobar_paso(n, muestras):
    sentido = 1 if n == "00438" else -1
    orden = TRAMOS if sentido == 1 else TRAMOS[::-1]
    testigos = []
    for codigo in orden:
        serie = muestras.get(codigo, [])
        avance = sentido * (serie[-1][2] - serie[0][2]) if len(serie) > 1 else 0
        if avance < dict(zip(TRAMOS, (35000, 1000, 5000), strict=True))[codigo]:
            raise ValueError(f"Distancia insuficiente del {n} en {codigo}")
        if len(serie) < 3 or len({p[1] for p in serie}) < 3:
            raise ValueError("Faltan horas de publicación distintas")
        for recibido, emitido, m, fila in [serie[0], serie[-1]]:
            testigos.append((codigo, recibido, emitido, m, fila))
    if not all(a[1] < b[1] and a[2] < b[2] for a, b in pairwise(testigos)):
        raise ValueError("Falta el orden temporal de los tres tramos")
    if testigos[-1][1] - testigos[0][1] > timedelta(minutes=90):
        raise ValueError("Muestras demasiado separadas")
    return testigos


def cotejar(base=ROOT):
    carpeta = base / "originales" / "posiciones-haro"
    filas = archivo.leer(carpeta, FICHERO, NUMEROS, FECHAS)
    pasos = defaultdict(lambda: defaultdict(list))
    for k, c, p in seleccionar(filas, geometria(base)):
        pasos[k][c].append(p)
    # El sábado y el domingo de noviembre solo se acredita aquí un sentido por día.
    casos = [(dia, n) for dia in REANUDACIONES for n in NUMEROS] + [
        (FECHAS[3], "00438"),
        (FECHAS[4], "00437"),
    ]
    informe = []
    for dia, n in sorted(casos):
        puntos = comprobar_paso(n, pasos[dia, n])
        informe.append(
            {
                "fecha": dia.isoformat(),
                "número": n,
                "sentido": "Miranda de Ebro" if n == "00438" else "Logroño",
                "muestras": [
                    {"tramo": c, "metros_desde_origen": round(m, 1), "posición": f}
                    for c, _, _, m, f in puntos
                ],
            }
        )
    return informe


if __name__ == "__main__":
    print(json.dumps(cotejar(), ensure_ascii=False, indent=2))
