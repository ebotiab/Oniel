"""Cruza los días vigentes con las comprobaciones publicadas de una revisión."""

import argparse
import csv
import json
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path


def leer(path):
    with path.open(encoding="utf-8", newline="") as fuente:
        return list(csv.DictReader(fuente, delimiter="\t"))


def por_patron(filas):
    indice = {f["patrón"]: f for f in filas}
    if not indice or len(indice) != len(filas):
        raise ValueError("Faltan patrones o hay identificadores repetidos")
    return indice


def comprobar(servicios, local, consultas, aplazar, dia):
    esperado = por_patron(servicios)
    cotejo = por_patron(local)
    if esperado.keys() != cotejo.keys():
        raise ValueError("El cotejo y los servicios deben corresponder a la misma revisión")
    numeros = defaultdict(set)
    for c in consultas:
        k = c["patrón"]
        if c["comprobación"] != "coincide" or esperado[k]["operador"] != c["operador"]:
            raise ValueError("Revisar el operador o el resultado de la comprobación")
        numeros[k].add(c["número"])
    if numeros.keys() != {
        k for k, r in cotejo.items() if r["estado"] == "pendiente de comprobar en producción"
    }:
        raise ValueError("Faltan comprobaciones de producción o hay consultas ajenas al cotejo")
    motivos = {}
    for fila in aplazar:
        k = fila["patrón"]
        if not fila["referencia"] or k in motivos or fila["número"] not in numeros.get(k, set()):
            raise ValueError(f"Revisar el aplazamiento de {k}")
        motivos[k] = fila["referencia"]
    historico = []
    grupos = Counter()
    pendientes = {}
    for k in sorted(numeros):
        p = esperado[k]
        desde, hasta = map(date.fromisoformat, (p["desde"], p["hasta"]))
        if desde > hasta or p["ámbito"] not in {"AV", "MD", "AV+MD"} or int(p["días"]) <= 0:
            raise ValueError(f"Calendario o ámbito incorrecto en {k}")
        if hasta < dia:
            historico.append(
                {
                    "patrón": k,
                    "último_día": p["hasta"],
                    "operador": p["operador"],
                    "ámbito": p["ámbito"],
                    "origen": p["origen"],
                    "destino": p["destino"],
                    "números": sorted(numeros[k]),
                }
            )
        elif k in motivos:
            pendientes[k] = motivos[k]
        else:
            grupos[p["ámbito"]] += 1
    return {
        "día": dia.isoformat(),
        "patrones_con_consultas_conformes": len(numeros),
        "solo_histórico": historico,
        "incidencias": pendientes,
        "vigentes": {
            "AV": grupos["AV"] + grupos["AV+MD"],
            "MD": grupos["MD"] + grupos["AV+MD"],
            "ambas": grupos["AV+MD"],
            "total": sum(grupos.values()),
        },
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dia", type=date.fromisoformat, required=True)
    parser.add_argument("--revision", type=Path, required=True)
    parser.add_argument("--entrega", type=Path, required=True)
    parser.add_argument("--aplazar", type=Path, required=True)
    args = parser.parse_args()
    res = comprobar(
        leer(args.revision / "servicios.tsv"),
        leer(args.entrega / "cotejo-local.tsv"),
        leer(args.entrega / "consultas.tsv"),
        leer(args.aplazar),
        args.dia,
    )
    print(json.dumps(res, ensure_ascii=False, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
