"""Contraste independiente de los dos túneles de ancho ibérico de Madrid."""

import csv
import json
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from shapely import Point
from shapely.ops import linemerge

from albacete import comprobar_ancho
from altsasu import comprobar_estado
from archivo_posiciones import leer_paquetes
from guadarrama import troncales
from horarios import ROOT
from orihuela import leer
from red import TO_GRID, checked_path, features, project

ZONA = ZoneInfo("Europe/Madrid")
ORIGINALES = ROOT / "originales" / "posiciones-sol"
SOL, RECOLETOS = "033000010", "039000010"


def referencias():
    fuentes = json.loads((ROOT / "fuentes.json").read_bytes())

    def archivo(k):
        return checked_path(fuentes, k)

    adif = features(fuentes, "tramos", "CODTRAMO")
    sol, otro = (project(adif[k]) for k in (SOL, RECOLETOS))
    codigos = [f"FFCC_TR28{x:010}" for x in [280, 16, 1845, 2347, 1849, 1894, 83, 435]]
    anchos = leer(archivo, "ign-300-reg-anchos")
    estados = leer(archivo, "ign-300-reg-estados")
    if set(codigos) != anchos.keys() or estados.keys() != anchos.keys():
        raise ValueError("Revisar el catálogo del túnel de Sol")
    for k in codigos:
        comprobar_estado(estados[k], k, "functional")
        comprobar_ancho(anchos[k], k, 1668)
    ign = linemerge(
        troncales(archivo("ign-300-rio"), codigos[:5])
        + troncales(archivo("ign-300-sol"), codigos[5:])
    )
    if (
        ign.geom_type != "LineString"
        or sol.hausdorff_distance(ign) > 5
        or otro.hausdorff_distance(ign) < 500
    ):
        raise ValueError("Revisar la continuidad de la 300 y su separación de la 900")
    return sol, otro


def comprobar_vias():
    fuentes = json.loads((ROOT / "fuentes.json").read_bytes())

    def archivo(k):
        return checked_path(fuentes, k)

    velocidades = {}
    for k in fuentes:
        if not k.startswith("osm-300-reg-"):
            continue
        i = int(k.split("-")[-1])
        (e,) = (q for q in leer(archivo, k)["elements"] if q["id"] == i and q["type"] == "way")
        tags = e["tags"]
        if tags.get("ref") == "102" and i in {741727697, 741727696}:
            continue
        if [
            tags.get(a) for a in ("railway", "ref", "voltage", "frequency", "gauge", "electrified")
        ] != ["rail", "300", "3000", "0", "1668", "contact_line"]:
            raise ValueError(f"Revisar ancho o tensión de la vía {i}")
        velocidades[i] = int(tags["maxspeed"])
    return velocidades


def posiciones(datos):
    t = datetime.fromtimestamp(int(datos["header"]["timestamp"]), ZONA)
    for e in datos["entity"]:
        v = e.get("vehicle", {})
        p = v.get("position")
        n = e.get("id", "").removeprefix("VP_")
        viaje = v.get("trip", {}).get("tripId", "")
        if not p or not viaje.startswith(n):
            continue
        x, y = p["longitude"], p["latitude"]
        if -3.73 < x < -3.66 and 40.41 < y < 40.47:
            yield t, n, viaje, x, y


def medir():
    sol, otro = referencias()
    visto = set()
    for t, n, viaje, x, y, clave, consulta in leer_paquetes(ORIGINALES, posiciones):
        p = Point(*TO_GRID(x, y))
        d, r = sol.distance(p), otro.distance(p)
        fecha = datetime.fromisoformat(consulta)
        # La hora de la cabecera se conserva por separado de la de consulta.
        # Una variante del horario puede repetir la misma posición.
        key = n, fecha.date(), x, y
        if key in visto or d >= 5 or r <= 100:
            continue
        visto.add(key)
        yield fecha.date(), n, viaje, x, y, round(d, 2), round(r, 2), t.isoformat(), consulta, clave


if __name__ == "__main__":
    destino = Path("salida/sol")
    destino.mkdir(exist_ok=True, parents=True)
    with (destino / "posiciones.tsv").open("w", encoding="utf-8", newline="") as f:
        out = csv.writer(f, delimiter="\t", lineterminator="\n")
        out.writerow(
            [
                "día",
                "tren",
                "viaje",
                "lon",
                "lat",
                "distancia_300_m",
                "distancia_900_m",
                "cabecera",
                "consulta",
                "fuente",
            ]
        )
        out.writerows(sorted(medir()))
