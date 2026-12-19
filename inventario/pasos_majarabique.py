"""Pasos del cambiador y sus salidas. Las coordenadas de Oniel no se usan aquí."""

import argparse
import csv
import json
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from shapely import LineString, Point, union_all

from archivo_posiciones import guardar, leer_paquetes
from horarios import ROOT
from lugo import elements, point, way
from red import TO_GRID, checked_path, features, project

ZONA = ZoneInfo("Europe/Madrid")
ORIGINALES = ROOT / "originales" / "posiciones-majarabique"
NUMEROS = frozenset(
    "02074 02075 02124 02135 02164 02165 02175 02285 02365 02375 02384 02494".split()
)


def posiciones(data):
    for item in data["entity"]:
        n = item.get("id", "").removeprefix("VP_")
        if n not in NUMEROS:
            continue
        v = item.get("vehicle", {})
        p = v.get("position")
        trip = v.get("trip", {}).get("tripId", "")
        if not p or not trip.startswith(n):
            continue
        x, y = p["longitude"], p["latitude"]
        if not (-5.984 < x < -5.951 and 37.438 < y < 37.461):
            continue
        t = datetime.fromtimestamp(int(v.get("timestamp", data["header"]["timestamp"])), ZONA)
        yield t, n, trip, "Majarabique", (x, y)


def referencia():
    fuentes = json.loads((ROOT / "fuentes.json").read_bytes())
    d = elements(checked_path(fuentes, "osm-majarabique"))
    tramos = features(fuentes, "tramos", "CODTRAMO")

    def traza(nodes):
        return LineString([point(d, i, TO_GRID) for i in nodes])

    u1, u2 = (d["way", i]["nodes"] for i in (216210349, 1049891841))
    i1, i2 = (way(d, i, "442")[::-1] for i in (1049891840, 22742083))
    h = way(d, 22747879, "454")
    for v in (1050053778, 1050053777):
        rama = way(d, v, "454")
        if rama[0] != h[-1]:
            raise ValueError("Revisar el recorrido hacia San Jerónimo")
        h = h + rama[1:]
    i = i1 + i2[1:]
    corte = i.index(244072650)
    if i[corte] != h[0] or u2[-1] != i[0] or u1[-1] != u2[0] or i1[-1] != i2[0]:
        raise ValueError("Revisar la continuidad del cambiador")
    # San Jerónimo es también extremo de la 440. Incluirla como candidata
    # evita atribuir al enlace una posición ya en la línea de Huelva.
    return {
        "016": traza(u1 + u2[1:]),
        "442 común": traza(i[: corte + 1]),
        "442": traza(i[corte:]),
        "454": traza(h),
        "010": project(tramos["140100180"]),
        "400": project(tramos["044000210"]),
        "440": union_all([project(tramos["044400005"]), project(tramos["044400020"])]),
    }


def identificar(p, ejes):
    (a, via), (b, otra) = sorted((s.distance(p), k) for k, s in ejes.items())[:2]
    return (via if a < 15 and b - a > 8 else "indeterminado", via, round(a, 2), otra, round(b, 2))


def medir(filas, ejes):
    vistos = set()
    for t, n, trip, _, xy, k, fecha in filas:
        clave = (t.date(), n, xy)
        if clave in vistos:
            continue
        vistos.add(clave)
        yield (n, trip, t.isoformat(), *xy, *identificar(Point(TO_GRID(*xy)), ejes), k, fecha)


def escribir(destino):
    filas = list(medir(leer_paquetes(ORIGINALES, posiciones), referencia()))
    dias = sorted({(n, trip[-10:]) for n, trip, *_ in filas})
    destino.mkdir(parents=True, exist_ok=True)
    with (destino / "observaciones.tsv").open("w") as f:
        out = csv.writer(f, delimiter="\t", lineterminator="\n")
        out.writerow(
            "número viaje fecha longitud latitud vía más_próxima distancia_m siguiente otra_distancia_m fuente consulta".split()
        )
        out.writerows(filas)
    with (destino / "por-tren.tsv").open("w") as f:
        out = csv.writer(f, delimiter="\t", lineterminator="\n")
        ejes = ("016", "442 común", "442", "454", "010", "400", "440", "indeterminado")
        out.writerow(["número", "día", *ejes])
        for n, d in dias:
            pasos = [fila[5] for fila in filas if fila[0] == n and fila[1].endswith(d)]
            out.writerow([n, d, *(pasos.count(eje) for eje in ejes)])


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--capturas", type=Path)
    p.add_argument("--hasta")
    p.add_argument("--salida", type=Path, default=ROOT / "salida" / "majarabique")
    args = p.parse_args()
    if args.capturas:
        if not args.hasta or datetime.fromisoformat(args.hasta).tzinfo is None:
            p.error("Indicar el corte con zona horaria en --hasta")
        guardar(
            args.capturas,
            ORIGINALES,
            datetime.fromisoformat(args.hasta).astimezone(ZONA).isoformat(),
            posiciones,
        )
    escribir(args.salida)
