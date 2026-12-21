"""Desglosa por sección los metros que faltan del catálogo provisional de ejes."""

import argparse
import csv
import json
import sys
from collections import defaultdict
from pathlib import Path

from agujas import sin_repetir


def intervalos(filas):
    catalogo = defaultdict(list)
    for fila in filas:
        eje = fila["eje"]
        original = (fila["sección"], fila["desde"], fila["hasta"])
        for k, a, b in sin_repetir([original]):
            catalogo[k].append((a, b, eje, "objetivo"))
        if fila["contrastado"]:
            for k, a, b in sin_repetir(fila["intervalos"]):
                catalogo[k].append((a, b, eje, "contrastado"))
    for seccion, piezas in sorted(catalogo.items()):
        cortes = sorted({v for a, b, _, _ in piezas for v in (a, b)})
        for ini, fin in zip(cortes, cortes[1:], strict=False):
            activos = {(eje, tipo) for a, b, eje, tipo in piezas if a <= ini and b >= fin}
            if not activos:
                continue
            ejes = sorted(k for k, t in activos if t == "objetivo")
            comprobados = sorted(k for k, t in activos if t == "contrastado")
            if not ejes:
                raise ValueError(f"{seccion} contiene metros ajenos al catálogo")
            yield seccion, ini, fin, fin - ini, " ".join(ejes), " ".join(comprobados)


def principal():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("salida", type=Path)
    p.add_argument("--todos", action="store_true")
    args = p.parse_args()
    base = json.loads((args.salida / "resumen.json").read_bytes())["catálogo_en_estudio"]["total"]
    tramos = list(intervalos(json.loads((args.salida / "geometría.json").read_bytes())))
    total = sum(t[3] for t in tramos)
    cubierto = sum(t[3] for t in tramos if t[-1])
    if (total, cubierto) != (base["metros_de_ejes_en_estudio"], base["metros_contrastados"]):
        raise SystemExit(f"El desglose da {cubierto} de {total} y difiere del resumen")
    writer = csv.writer(sys.stdout, delimiter="\t", lineterminator="\n")
    writer.writerow(["sección", "desde_m", "hasta_m", "metros", "ejes", "ejes_contraste"])
    writer.writerows((*t[:-1], t[-1] or "-") for t in tramos if args.todos or not t[-1])


if __name__ == "__main__":
    principal()
