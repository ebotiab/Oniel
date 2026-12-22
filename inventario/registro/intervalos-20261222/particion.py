"""Aísla la parte pendiente de los ejes en estudio sin sumar dos veces un metro."""

import argparse
import csv
import json
from collections import Counter, defaultdict
from itertools import pairwise
from pathlib import Path

from agujas import sin_repetir


def tabla(p):
    with p.open(encoding="utf-8", newline="") as src:
        return list(csv.DictReader(src, delimiter="\t"))


def particion(objetivos, visto, comprobado):
    cortes = defaultdict(set)
    grupos = defaultdict(list)
    for clase, por_eje in enumerate((objetivos, visto, comprobado)):
        for referencia, eje, tramos in por_eje:
            for seccion, a, b in sin_repetir(tramos):
                cortes[seccion].update((a, b))
                grupos[seccion].append((a, b, clase, (eje, referencia)))
    for seccion in sorted(cortes):
        for a, b in pairwise(sorted(cortes[seccion])):
            fuentes = [set(), set(), set()]
            for x, y, f, c in grupos[seccion]:
                if x <= a and b <= y:
                    fuentes[f].add(c)
            if not any(fuentes):
                continue
            if (
                not fuentes[0]
                or not fuentes[2].issubset(fuentes[1])
                or not fuentes[1].issubset(fuentes[0])
            ):
                raise ValueError(f"{seccion}:{a}-{b} no pertenece a la referencia declarada")
            yield seccion, a, b, fuentes


def calcular(esperado, ejes, publicado):
    tramos = tabla(esperado / "tramos.tsv")
    patrones = json.loads((esperado / "patrones.json").read_text())
    pie = defaultdict(set)
    for id_, p in patrones.items():
        for k, d in p["tramos"]:
            pie[k].add((id_, d, p["ámbito"]))
    ambitos = {r["id"]: r["ámbito"].split("+") for r in tabla(ejes)}
    mediciones = json.loads((publicado / "geometría.json").read_text())
    estado = json.loads((publicado / "resumen.json").read_text())
    totales = {}
    pendientes = []
    for grupo in ["AV", "MD", "total"]:

        def incluir(posibles, grupo=grupo):
            return grupo == "total" or grupo in posibles

        objetivos = []
        for t in tramos:
            clave = t["id"]
            seccion = clave.split(":")[0]
            m, n = int(t["desde_m"]), int(t["hasta_m"])
            for eje in t["eje"].split():
                if incluir(ambitos[eje]):
                    objetivos.append((clave, eje, [(seccion, m, n)]))
        visto = []
        comprobado = []
        detectado = Counter()
        for item in mediciones:
            eje = item["eje"]
            if not incluir(ambitos[eje]):
                continue
            t = f"{item['sección']}:{item['desde']}-{item['hasta']}"
            detectado[t, eje] += 1
            if any(
                k != item["sección"] or not item["desde"] <= a < b <= item["hasta"]
                for k, a, b in item["intervalos"]
            ):
                raise ValueError(f"{t} con referencia fuera de límites")
            if sum(b - a for _, a, b in item["intervalos"]) != item["medidos"]:
                raise ValueError(f"{t} con medición incoherente")
            obs = t, eje, item["intervalos"]
            visto.append(obs)
            if item["contrastado"] and incluir(item["contrastado"]):
                comprobado.append(obs)
        if Counter((t, eje) for t, eje, _ in objetivos) != detectado:
            raise ValueError("Hay tramos esperados sin comparar o comparados más de una vez")
        cuenta = Counter()
        for seccion, a, b, (ref, coincide, valido) in particion(objetivos, visto, comprobado):
            situacion = (
                "contrastado" if valido else "por revisar" if coincide else "sin correspondencia"
            )
            cuenta[situacion] += b - a
            if not valido:
                ids = sorted({k for _, k in ref})
                candidatos = {e for k in ids for e in pie[k] if incluir(e[2].split("+"))}
                pendientes.append(
                    (
                        grupo,
                        seccion,
                        a,
                        b,
                        b - a,
                        situacion,
                        " ".join(sorted({e for e, _ in ref})),
                        " ".join(ids),
                        len({id_ for id_, _, _ in candidatos}),
                        " ".join(sorted({str(d) for _, d, _ in candidatos})),
                    )
                )
        base = estado["catálogo_en_estudio"][grupo]
        if (cuenta.total(), cuenta["contrastado"]) != (
            base["metros_de_ejes_en_estudio"],
            base["metros_contrastados"],
        ):
            raise ValueError(f"{grupo} no concuerda con el resumen {cuenta} {base}")
        totales[grupo] = dict(cuenta)
    return estado["commit"], totales, pendientes


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("publicado", type=Path)
    parser.add_argument("destino", type=Path)
    parser.add_argument("--esperado", default=Path("salida/esperado"), type=Path)
    parser.add_argument("--ejes", default=Path("criterios/ejes.tsv"), type=Path)
    args = parser.parse_args()
    sha, cuenta, pendientes = calcular(args.esperado, args.ejes, args.publicado)
    args.destino.mkdir(exist_ok=True, parents=True)
    (args.destino / "metros.json").write_text(
        json.dumps({"commit": sha, "metros_en_estudio": cuenta}, ensure_ascii=False, indent=2)
        + "\n"
    )
    with (args.destino / "pendientes.tsv").open("w", encoding="utf-8", newline="") as f:
        out = csv.writer(f, quoting=csv.QUOTE_NONNUMERIC, delimiter="\t", lineterminator="\n")
        out.writerow(
            "grupo sección desde_m hasta_m longitud_m estado ejes tramos patrones_asignados sentidos".split()
        )
        out.writerows(pendientes)
    print(cuenta["total"], sum(r[0] == "total" for r in pendientes))


if __name__ == "__main__":
    main()
