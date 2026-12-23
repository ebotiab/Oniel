"""Extrae las posiciones de un día y comprueba su correspondencia con los horarios."""

import argparse
import csv
import gzip
import json
from datetime import date
from pathlib import Path

from cruce import FICHAS, comprobar, contrastar
from extraer import DIAS, capturar
from verificar import evaluar


def guardar(archivo, datos):
    archivo.write_text(json.dumps(datos, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def preparar(inv, origen, destino, dia, consulta, edicion, cantidad):
    archivo = f"posiciones_{dia}.csv.gz"
    anteriores = DIAS[:]
    try:
        DIAS[:] = [dia.strftime("%Y%m%d")]
        info, filas = capturar(origen)
        comprobar(consulta > dia, "consulta")
        info["consulta"] = str(consulta)
        guardar(destino / "fuentes.json", info)
        (destino / archivo).write_bytes(gzip.compress(filas, mtime=0))
        c = evaluar(destino, archivo)
        comprobar(
            {r["fecha"] for r in c["circulaciones"]} == {str(dia)},
            "fechas de las posiciones",
        )
        guardar(destino / "contraste.json", c)
        asturias = [r for r in c["circulaciones"] if r["lugar"] in ("Padrún", "Villallana")]
        for fila in asturias:
            print(fila["lugar"], fila["numero"], fila["resultado"], len(fila["puntos"]))
        if cantidad is None:
            print("Pasos identificables", sum(r["resultado"] in FICHAS for r in asturias))
            return
        resultados = contrastar(inv, destino, dia, str(consulta), edicion, cantidad)
    finally:
        DIAS[:] = anteriores
    with (destino / "cruce.tsv").open("w", encoding="utf-8", newline="") as f:
        salida = csv.writer(f, delimiter="\t", lineterminator="\n")
        salida.writerow(
            [
                "fecha",
                "número",
                "ficha",
                "desde",
                "hasta",
                "puntos",
                f"identificador_del_{dia.day}",
                "identificador_del_19",
            ]
        )
        salida.writerows(resultados)
    print("Cotejados", len(resultados), sum(t[5] for t in resultados))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("originales", type=Path)
    p.add_argument("destino", type=Path)
    p.add_argument("fecha", type=date.fromisoformat)
    p.add_argument("consulta", type=date.fromisoformat)
    p.add_argument("edicion")
    p.add_argument("--pasos", type=int)
    args = p.parse_args()
    preparar(
        Path.cwd(),
        args.originales,
        args.destino,
        args.fecha,
        args.consulta,
        args.edicion,
        args.pasos,
    )
