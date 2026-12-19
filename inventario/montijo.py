"""Indicios de circulación por las líneas 520 y 026, sin leer la red de Oniel."""

import argparse
import csv
import gzip
import json
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from shapely import Point

from archivo_posiciones import guardar, leer_paquetes
from barrido import samples
from horarios import ROOT
from red import TO_GRID, checked_path, features, project

ZONA = ZoneInfo("Europe/Madrid")
FUENTES = ROOT / "originales" / "posiciones-montijo"
HISTORICO = ROOT / "originales" / "posiciones-perales"
CODIGOS = {
    "026": ("150260110", "150260120", "150260130"),
    "520": ("045200147", "045200148", "045200157"),
}
# Ventanas interiores. Las agujas de los enlaces quedan fuera de la muestra.
VENTANAS = {
    "La Garrovilla – entrada en Montijo": (-6.574, -6.483),
    "Montijo y El Molino": (-6.622, -6.585),
    "Guadiana": (-6.810, -6.650),
}


def intervalo(x, y):
    if 38.90 < y < 38.95:
        return next((name for name, (a, b) in VENTANAS.items() if a < x < b), None)
    return None


def referencia():
    fuentes = json.loads((ROOT / "fuentes.json").read_bytes())
    tramos = features(fuentes, "tramos", "CODTRAMO")
    return {eje: {t: project(tramos[t]) for t in partes} for eje, partes in CODIGOS.items()}


def asignar(p, ejes):
    """Devolver la sección próxima y los dos márgenes, siempre en metros."""
    (a, eje, tramo), (b, _, _) = sorted(
        min((p.distance(via), k, t) for t, via in secciones.items())
        for k, secciones in ejes.items()
    )
    return (eje if a < 3 and b > 7 else "indeterminado"), tramo, round(a, 2), round(b, 2)


def posiciones(data):
    for item in data["entity"]:
        coche = item.get("vehicle", {})
        p = coche.get("position")
        if not p:
            continue
        x, y = p["longitude"], p["latitude"]
        zona = intervalo(x, y)
        if zona is None:
            continue
        n = item["id"].removeprefix("VP_")
        viaje = coche.get("trip", {}).get("tripId", "")
        if not n.isdigit() or not viaje.startswith(n):
            continue
        t = datetime.fromtimestamp(int(coche.get("timestamp", data["header"]["timestamp"])), ZONA)
        yield t, n, viaje, zona, (x, y)


def capturar(carpeta, destino, hasta):
    guardar(carpeta, destino, hasta, posiciones)


def leer():
    archivo = json.loads((HISTORICO / "fuentes.json").read_bytes())
    for clave, info in sorted(archivo.items()):
        with gzip.open(checked_path(archivo, clave, HISTORICO)) as f:
            for (t, n, _, _), xy in samples(json.load(f), info["fecha_utc"]):
                if zona := intervalo(*xy):
                    yield t, str(n), "", zona, xy, clave, info["consulta"]
    yield from leer_paquetes(FUENTES, posiciones)


def medir(filas, ejes):
    vistos = set()
    for t, n, viaje, zona, xy, clave, consulta in filas:
        k = (t.date(), n, xy)
        if k in vistos:
            continue
        vistos.add(k)
        eleccion, tramo, a, b = asignar(Point(*TO_GRID(*xy)), ejes)
        yield (
            str(t.date()),
            n,
            viaje,
            zona,
            eleccion,
            tramo,
            a,
            b,
            *xy,
            t.isoformat(),
            consulta,
            clave,
        )


def escribir(salida):
    salida.mkdir(parents=True, exist_ok=True)
    conteos = defaultdict(lambda: defaultdict(set))
    with (salida / "observaciones.tsv").open("w", newline="") as f:
        w = csv.writer(f, delimiter="\t", lineterminator="\n")
        w.writerow(
            "fecha número viaje ventana indicio tramo_cercano metros otra_vía_m longitud latitud hora_fuente consulta original".split()
        )
        for row in medir(leer(), referencia()):
            w.writerow(row)
            fecha, n, viaje, zona, eje = row[:5]
            conteos[fecha, n, zona][eje].add(row[8:10])
    with (salida / "por-tren.tsv").open("w", newline="") as f:
        w = csv.writer(f, delimiter="\t", lineterminator="\n")
        w.writerow("fecha número ventana 026 520 indeterminados".split())
        for k, d in sorted(conteos.items()):
            w.writerow([*k, *[len(d[e]) for e in ("026", "520", "indeterminado")]])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--salida", type=Path, default=ROOT / "salida" / "montijo")
    parser.add_argument("--capturas", type=Path)
    parser.add_argument("--hasta")
    args = parser.parse_args()
    if args.capturas:
        if not args.hasta or datetime.fromisoformat(args.hasta).tzinfo is None:
            parser.error("Hace falta --hasta con fecha, hora y desplazamiento UTC")
        capturar(
            args.capturas, FUENTES, datetime.fromisoformat(args.hasta).astimezone(ZONA).isoformat()
        )
    escribir(args.salida)
