"""Cruce auxiliar de secuencias de dependencias, sin inferir paradas ni vías."""

import argparse
import csv
import hashlib
import json
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

URL = "https://tiempo-real.largorecorrido.renfe.com/renfe-visor/trenesConEstacionesLD.json"
MADRID = ZoneInfo("Europe/Madrid")
ACCESOS = {
    "Grisén hacia Cabañas": ("A7070", "70706", "81209"),
    "Grisén hacia Casetas": ("A7070", "70706", "70800"),
    "San Jerónimo sin Los Naranjos": ("37805", "B5073"),
    "Los Naranjos": ("37805", "B5101"),
    "Santa Justa y San Jerónimo": ("51003", "B5119", "B5102", "B5101", "B5073"),
    "Montijo": ("B3760", "A3760", "37603", "B3750"),
    "Directa de Hoya de Huesca": ("B7800", "A7400"),
    "Hoya de Huesca desde Huesca": ("74200", "B7801", "A7400"),
    "Vallecas y el apeadero": ("70001", "70005"),
    "Entrevías y Vallecas": ("70002", "70001"),
}


def sentidos(cadena, patron):
    for sentido, serie in (("ida", patron), ("vuelta", patron[::-1])):
        for j in range(len(cadena) - len(serie) + 1):
            if cadena[j : j + len(serie)] == serie:
                yield sentido
                break


def origenes(directorio, desde, hasta):
    for f in sorted(directorio.glob("pasos-ld-*.json")):
        fecha = datetime.strptime(f.stem[9:], "%Y%m%d-%H%M%S").replace(tzinfo=MADRID)
        if not desde <= fecha <= hasta:
            continue
        meta = json.loads(f.with_suffix(".json.meta").read_bytes())
        if meta["url"] != URL or meta["exit"] or not meta["status"].startswith("200 "):
            raise ValueError(f"Revisar la respuesta {f.name}")
        datos = f.read_bytes()
        huella = hashlib.sha256(datos).hexdigest()
        if huella != meta["sha256"]:
            raise ValueError(f"Ha cambiado {f.name}")
        doc = json.loads(datos)
        yield fecha, doc["fechaActualizacion"], huella, doc["trenes"]


def cruzar(origen):
    fuentes = []
    veces = defaultdict(set)
    for fecha, actualizacion, huella, trenes in origen:
        fuentes.append((fecha.isoformat(), actualizacion, huella))
        for t in trenes:
            n = t["idTren"]
            seq = tuple(p.get("c") for p in t["secuencia"])
            for nombre, patron in ACCESOS.items():
                if nombre == "Montijo" and n != "17031":
                    continue
                if patron[0] in seq and patron[-1] in seq:
                    for sentido in sentidos(seq, patron):
                        veces[nombre, sentido, n, fecha.date()].add(huella)
            if n in {"02384", "17031"}:
                veces["consta el número", "-", n, fecha.date()].add(huella)
    return fuentes, [(k[0], k[1], k[2], k[3], len(v)) for k, v in sorted(veces.items())]


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("datos", type=Path)
    p.add_argument("salida", type=Path)
    p.add_argument("--desde", type=datetime.fromisoformat, required=True)
    p.add_argument("--hasta", type=datetime.fromisoformat, required=True)
    a = p.parse_args()
    fuentes, filas = cruzar(origenes(a.datos, a.desde, a.hasta))
    if not fuentes or not filas:
        raise ValueError("Sin datos para el intervalo")
    print("Consultas", len(fuentes), "respuestas distintas", len({f[-1] for f in fuentes}))
    for nombre, cabecera, contenido in (
        ("referencias", "consulta_madrid actualización_origen sha256", fuentes),
        ("contraste", "dependencias sentido número día_consulta respuestas", filas),
    ):
        with (a.salida / (nombre + ".tsv")).open("w", newline="") as f:
            w = csv.writer(f, delimiter="\t", lineterminator="\n")
            w.writerow(cabecera.split())
            w.writerows(contenido)


if __name__ == "__main__":
    main()
