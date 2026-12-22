"""Cruce por código. No transforma fichas administrativas en servicios."""

from __future__ import annotations

import argparse
import csv
import gzip
import hashlib
import json
import re
from collections import Counter
from pathlib import Path

CARPETA = Path(__file__).resolve().parent
RAIZ = CARPETA.parents[1]


def carga(archivo):
    filas = json.loads(archivo.read_text())["results"]["bindings"]
    if not filas or len(filas) >= 2000:
        raise ValueError("Revisar el límite de la consulta")
    por_codigo = {}
    for fila in filas:
        codigo = fila["codigo"]["value"]
        if not re.fullmatch(r"[0-9]{3}", codigo) or codigo in por_codigo:
            raise ValueError(f"Revisar el identificador {codigo!r}")
        tramos, unicos, ejes = (int(fila[k]["value"]) for k in ("tramos", "n", "ejes"))
        if tramos != unicos or not tramos >= ejes > 0:
            raise ValueError(f"Revisar la identidad de las secciones de {codigo}")
        por_codigo[codigo] = (tramos, ejes)
    return por_codigo


def tabla(datos):
    gestor = Counter()
    with gzip.open(RAIZ / "originales/tramos_2026-12-16.geojson.gz") as f:
        for elemento in json.load(f)["features"]:
            clave = elemento["properties"]["CODTRAMO"]
            if not re.fullmatch(r"[0-9]{9}", clave):
                raise ValueError(clave)
            gestor[clave[2:5]] += 1
    with (RAIZ / "registro/revision-127/catálogo.tsv").open() as f:
        entradas = list(csv.DictReader(f, delimiter="\t"))
    catalogo = {}
    for fila in entradas:
        codigo = fila["línea"]
        if not codigo:
            continue
        if codigo in catalogo:
            raise ValueError(f"Más de una entrada para {codigo}")
        catalogo[codigo] = fila
    for codigo in sorted(datos.keys() | gestor.keys() | catalogo.keys()):
        local = catalogo.get(codigo, {})
        legal = bool(local.get("referencia_legal"))
        tramos, ejes = datos.get(codigo, (0, 0))
        uso = local.get("ejes", "")
        if tramos and not gestor[codigo]:
            criterio = "revisar equivalencia RINF"
        elif not tramos and gestor[codigo]:
            criterio = "revisar equivalencia del gestor"
        elif not tramos:
            criterio = "solo catálogo"
        elif not uso:
            criterio = "contrastar uso de viajeros"
        else:
            criterio = "cruzar extremos y servicios"
        yield (codigo, tramos, ejes, gestor[codigo], int(legal), uso, criterio)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("fuente", type=Path, help="Respuesta JSON a totales.rq")
    p.add_argument("destino", type=Path, help="Tabla TSV a generar")
    a = p.parse_args()
    datos = carga(a.fuente)
    filas = list(tabla(datos))
    with a.destino.open("w", newline="") as f:
        w = csv.writer(f, delimiter="\t", lineterminator="\n")
        w.writerow(
            (
                "código",
                "secciones_rinf",
                "sistemas_lineales",
                "tramos_gestor",
                "catálogo",
                "ejes_revisión_127",
                "siguiente_contraste",
            )
        )
        w.writerows(filas)
    print("SHA-256 de la respuesta", hashlib.sha256(a.fuente.read_bytes()).hexdigest())
    print(len(filas), "códigos en el cruce")
    print(len(datos), "códigos RINF", sum(t for t, _ in datos.values()), "secciones")
    print(sum(bool(f[3]) for f in filas), "códigos del gestor", sum(f[3] for f in filas), "tramos")
    print(Counter(f[-1] for f in filas))


if __name__ == "__main__":
    main()
