"""El cuadro ordinario de la R11 decide entre las dos ofertas de Renfe cuando difieren.

Las horas salen siempre de uno de los dos ficheros. El cuadro solo indica cuál de ellos
corresponde al tipo de día. Sin acuerdo con el cuadro se mantiene la discrepancia.
"""

import csv
from collections import defaultdict
from dataclasses import replace
from datetime import date
from pathlib import Path

from navidad_r11 import FESTIVOS, coinciden, hora
from r16 import por_fecha

CUADRO = Path(__file__).parent / "registro/r11-20261224/cuadro.tsv"
VUELTA = ("79315", "79316", "79315")
# En festivo el cuadro numera 15788 el tren que los ficheros llaman 15784.
OTRO_NÚMERO = {("festivos", "15784"): "15788"}
# Los ficheros usan dos números en algunos días para el mismo tren.
REPETIDOS = {"30516": "15816", "30520": "15820"}


def cuadro():
    with CUADRO.open(encoding="utf-8") as f:
        return {
            (r["días"], r["tren"]): tuple(r["salidas"].split())
            for r in csv.DictReader(f, delimiter="\t")
        }


def tipo(dia: date) -> str:
    return "festivos" if dia.weekday() >= 5 or dia in FESTIVOS else "laborables"


def ida(calls):
    """Quita la vuelta desde Cerbère, que el fichero nacional da con otro número."""
    if tuple(c.stop for c in calls[-3:]) == VUELTA:
        return (*calls[:-2], replace(calls[-2], departure=calls[-2].arrival))
    return calls


def concuerda(calls, fila):
    if calls[-1].stop == "79316":
        # El cuadro sigue con la salida de vuelta desde Cerbère. Se compara hasta Portbou.
        return tuple(hora(c.departure) for c in calls[:-1]) == fila[: len(calls) - 1]
    horas = [hora(c.departure) for c in calls[:-1]] + [hora(calls[-1].arrival)]
    return tuple(horas) == fila


def con_permisos(calls, nacional):
    """El regional no declara permisos. Se toman los del nacional si acaba en las mismas paradas."""
    propios = nacional.calls[-len(calls) :]
    if [c.stop for c in propios] != [c.stop for c in calls]:
        return None
    return tuple(
        replace(c, boarding=o.boarding, alighting=j > 0 and o.alighting)
        for j, (c, o) in enumerate(zip(calls, propios, strict=True))
    )


def elegir(nacional, regional, fila, modelo=None):
    """Devuelve las llamadas que respalda el cuadro o None si no resuelve la diferencia."""
    a = nacional.calls
    b = ida(regional.calls) if regional else modelo
    if regional and (a[-1].stop == "79316") != (b[-1].stop == "79316"):
        return None
    si_a, si_b = concuerda(a, fila), b is not None and concuerda(b, fila)
    if si_a and not (si_b and a[-1].arrival != b[-1].arrival):
        return a
    return con_permisos(b, nacional) if si_b else None


def aplicar(trenes, locales, issues):
    """Sustituye el horario nacional los días en que el cuadro respalda el regional."""
    filas = cuadro()
    en_cuadro = {n for _, n in filas if n.startswith(("157", "158", "159"))} | {"15784"}
    trenes = list(trenes)
    regional = por_fecha(t for t in locales if t.label == "R11" and t.number in en_cuadro)
    modelos = {}
    for (dia, n), t in regional.items():
        fila = filas.get((tipo(dia), OTRO_NÚMERO.get((tipo(dia), n), n)))
        if fila and concuerda(ida(t.calls), fila):
            modelos[tipo(dia), n] = ida(t.calls)
    decididos, salida = set(), []
    for t in trenes:
        if t.number not in en_cuadro:
            salida.append(t)
            continue
        por_horas = defaultdict(set)
        for dia in t.dates:
            clase = tipo(dia)
            if t.number == "15710" and clase == "festivos":
                issues["R11, el 15710 es de laborables según el cuadro"] += 1
                continue
            fila = filas.get((clase, OTRO_NÚMERO.get((clase, t.number), t.number)))
            otra = regional.get((dia, t.number))
            calls = fila and elegir(t, otra, fila, modelos.get((clase, t.number)))
            if calls:
                decididos.add((dia, t.number))
                issues["R11, horario confirmado en el cuadro ordinario"] += 1
            por_horas[calls or t.calls].add(dia)
        salida += [replace(t, calls=c, dates=frozenset(d)) for c, d in por_horas.items()]
    # El 15710 circula también las vísperas de festivo. El nacional olvida la del 5 de enero.
    nacional = next((t for t in trenes if t.number == "15710"), None)
    circula = {d for t in salida if t.number == "15710" for d in t.dates}
    for (dia, n), t in regional.items():
        if nacional and n == "15710" and dia not in circula and tipo(dia) == "laborables":
            calls = concuerda(t.calls, filas["laborables", n]) and con_permisos(t.calls, nacional)
            if calls:
                salida.append(replace(nacional, calls=calls, dates=frozenset({dia})))
                decididos.add((dia, n))
                issues["R11, víspera de festivo que falta en el nacional"] += 1
    return salida, frozenset(decididos)


def descontar(trenes, referencia, decididos, issues):
    """Retira del regional los días decididos y los trenes que repiten otro número."""
    nacional = por_fecha(t for t in referencia if t.number in REPETIDOS.values())
    for t in trenes:
        if t.label != "R11":
            yield t
            continue
        quedan = set()
        for dia in t.dates:
            doble = nacional.get((dia, REPETIDOS.get(t.number, "")))
            if doble and coinciden(doble.calls, t.calls):
                issues["R11, mismo tren con dos números"] += 1
            elif (dia, t.number) in decididos and not t.number.startswith("159"):
                issues["R11, regional ya contrastado con el cuadro"] += 1
            else:
                quedan.add(dia)
        if quedan:
            yield replace(t, dates=frozenset(quedan))
