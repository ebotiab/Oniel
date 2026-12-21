"""Anota qué pasos del archivo se pueden comprobar con el horario de la versión de referencia."""

import csv
import json
import sys
from collections import defaultdict
from datetime import date

from verificar import BASE

from horarios import inputs

FICHAS = {"061300170": "villallana-ujo", "132 hacia Ablaña": "variante-olloniego"}
INICIO = date(2026, 12, 15)


def comparar(salida):
    vistos = set()
    for nombre in FICHAS.values():
        ficha = BASE.parents[2] / "backend" / "data" / "curated" / f"{nombre}.json"
        datos = json.loads(ficha.read_bytes())
        for desvio in datos["route_overrides"]:
            for r in desvio.get("observations", []):
                vistos.add((nombre, r["date"], r["train_number"]))
    horarios = defaultdict(set)
    viajes = next(trenes for fuente, (trenes, _, _) in inputs() if fuente == "renfe")
    for t in viajes:
        salida_oviedo = "15211"
        if salida_oviedo not in t.sequence:
            continue
        pos = t.sequence.index(salida_oviedo)
        for nombre in FICHAS.values():
            i = pos
            if nombre == "villallana-ujo" and t.sequence[i + 1 : i + 2] == ("15203",):
                i += 1
            if i + 1 >= len(t.sequence) or t.sequence[i + 1] not in {"15203", "15122", "15100"}:
                continue
            for dia in t.dates:
                horarios[nombre, dia.isoformat(), t.number].add(tuple(t.sequence[i : i + 2]))
    filas = json.loads((BASE / "contraste.json").read_bytes())["circulaciones"]
    w = csv.writer(salida, delimiter="\t", lineterminator="\n")
    w.writerow(["fecha", "tren", "ficha", "puntos", "entre_paradas", "control"])
    for r in filas:
        if date.fromisoformat(r["fecha"]) < INICIO or r["resultado"] not in FICHAS:
            continue
        clave = FICHAS[r["resultado"]], r["fecha"], r["numero"]
        trayectos = horarios.get(clave, set())
        if len(trayectos) > 1:
            raise ValueError(f"Más de una pareja de paradas para {clave}")
        control = (
            "ya registrado" if clave in vistos else ("candidato" if trayectos else "sin horario")
        )
        w.writerow(
            [
                r["fecha"],
                r["numero"],
                clave[0],
                len(r["puntos"]),
                " ".join(next(iter(trayectos))) if trayectos else "-",
                control,
            ]
        )


if __name__ == "__main__":
    comparar(sys.stdout)
