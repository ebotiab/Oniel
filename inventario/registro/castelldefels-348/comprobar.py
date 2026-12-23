"""Contrasta en toda la red de Adif los regionales de la costa del 22 de diciembre."""

import hashlib
import json
import sys
from collections import Counter, defaultdict
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from shapely import Point, STRtree

AQUI = Path(__file__).resolve().parent
RAIZ = AQUI.parents[1]
sys.path.insert(0, str(RAIZ))
from horarios import read_trains  # noqa: E402
from red import TO_GRID, features, project  # noqa: E402

MADRID = ZoneInfo("Europe/Madrid")
DIA = date(2026, 12, 22)
FRANCA = "79400"
COSTA = ("022000480", "022000490", "022000500", "022000510", "022000520", "022000525")
SITGES, CASTELLDEFELS, PRAT = "71701", "71705", "71707"
PASO = COSTA[3:5]


def lineas():
    fuentes = json.loads((RAIZ / "fuentes.json").read_bytes())
    red = features(fuentes, "tramos", "CODTRAMO")
    for tramo, origen, destino in zip(
        PASO, [SITGES, CASTELLDEFELS], [CASTELLDEFELS, PRAT], strict=True
    ):
        p = red[tramo]["properties"]
        assert p["DEPORIGEN"] == origen and p["DEPDESTINO"] == destino
    tramos = {k: project(v) for k, v in red.items()}
    return list(tramos), STRtree(list(tramos.values()))


def servicio():
    ficha = json.loads((AQUI.parent / "renfe-20261222/fuente.json").read_bytes())
    gtfs = RAIZ / ficha["archivo"]
    assert hashlib.sha256(gtfs.read_bytes()).hexdigest() == ficha["sha256"]
    trenes, _, _ = read_trains("renfe", gtfs)
    return {t.trip: t for t in trenes if DIA in t.dates and t.label == "Regional"}


def comprobar():
    datos = json.loads((AQUI / "renfe.json").read_bytes())["posiciones"]
    claves, arbol = lineas()
    regionales = servicio()
    huellas = set()
    retrasos = []
    posiciones = defaultdict(list)
    descartes = Counter()
    for p in datos:
        tren = regionales[p["viaje"]]
        assert tren.trip.endswith(DIA.isoformat())
        assert len(bytes.fromhex(p["sha256"])) == 32
        fecha = datetime.fromisoformat(p["consulta"]).astimezone(MADRID)
        fuente = datetime.fromtimestamp(int(p["cabecera"]), MADRID)
        assert fuente.date() == DIA and fuente <= fecha
        retrasos.append(int((fecha - fuente).total_seconds()))
        huellas.add((tren.trip, p["sha256"]))
        q = Point(*TO_GRID(p["lon"], p["lat"]))
        cercanas = sorted(
            (q.distance(arbol.geometries[i]), claves[i])
            for i in arbol.query(q, predicate="dwithin", distance=25)
        )
        assert cercanas and cercanas[0][0] < 1 and cercanas[0][1] in COSTA
        if len(cercanas) > 1:
            descartes[tren.number] += 1
            continue
        posiciones[tren].append((fuente, cercanas[0][1]))
    assert len(huellas) == len(datos) == 38
    assert (min(retrasos), max(retrasos)) == (3601, 3616)
    pasos = {}
    for tren, puntos in posiciones.items():
        inicio, fin = tren.public_stops[0], tren.public_stops[-1]
        assert (inicio == FRANCA) != (fin == FRANCA)
        assert len({t for t, k in puntos}) == len(puntos)
        recorrido = [k for t, k in sorted(puntos)]
        assert COSTA[3] in recorrido
        assert recorrido == sorted(set(recorrido), key=COSTA.index, reverse=inicio == FRANCA)
        pasos[tren.number] = {
            "origen": inicio,
            "destino": fin,
            "tramos_inequívocos": recorrido,
            "a_ambos_lados": all(k in recorrido for k in PASO),
            "muestras_ambiguas": descartes[tren.number],
        }
    assert set(pasos) == {"15011", "15012", "15021", "15022", "17050", "17056", "18096"}
    assert {k for k, p in pasos.items() if not p["a_ambos_lados"]} == {"15011"}
    assert Counter(p["destino"] == FRANCA for p in pasos.values() if p["a_ambos_lados"]) == {
        True: 5,
        False: 1,
    }
    return pasos


if __name__ == "__main__":
    print(json.dumps(comprobar(), ensure_ascii=False, indent=2, sort_keys=True))
