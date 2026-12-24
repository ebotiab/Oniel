"""La parada de Arroa-Zestoa hacia Bilbao, que el fichero de Euskotren omite.

El cuadro de Pasaia a Matiko da un tren cada hora, siempre con parada en Arroa a y 33. El
fichero deja en esos trenes un hueco en la secuencia, entre Zumaia y Deba.
"""

import json
from dataclasses import replace
from datetime import date
from pathlib import Path

from horarios import Call

FICHA = Path(__file__).parent / "registro/e1-20261224/arroa.json"
FESTIVOS = {date(2026, 12, 25), date(2027, 1, 1), date(2027, 1, 6)}
ZUMAIA, ARROA, DEBA = (f"ES:Euskotren:Quay:{n}_Plataforma_Q1:" for n in (2604, 2613, 2633))


def estacion(parada):
    return parada.split(":")[3].split("_")[0]


def tipo(dia):
    return "festivos" if dia.weekday() >= 5 or dia in FESTIVOS else "laborables"


def completar(trenes):
    """Añade la parada con la hora del cuadro. Se detiene si el tren no figura en él."""
    cuadro = json.loads(FICHA.read_text())
    zumaia, arroa, deba = map(estacion, (ZUMAIA, ARROA, DEBA))
    for tren in trenes:
        codigos = [estacion(c.stop) for c in tren.calls]
        if zumaia not in codigos or deba not in codigos:
            yield tren
            continue
        i, j = codigos.index(zumaia), codigos.index(deba)
        if i > j:
            if codigos[j + 1 : i] != [arroa]:
                raise ValueError(f"Falta Arroa hacia Pasaia en {tren.trip}")
            yield tren
            continue
        hora, minuto = divmod(tren.calls[i].departure // 60, 60)
        paso = (hora * 60 + cuadro["minuto"]) * 60
        for dia in tren.dates:
            limites = cuadro[tipo(dia)]
            if minuto != 29 or not limites["primera"] <= hora <= limites["última"]:
                raise ValueError(f"El tren {tren.trip} del {dia} no figura en el cuadro de la E1")
        if codigos[i + 1 : j] == [arroa]:
            if (tren.calls[i + 1].arrival, tren.calls[i + 1].departure) != (paso, paso):
                raise ValueError(f"La hora de Arroa no coincide con el cuadro en {tren.trip}")
            yield tren
            continue
        if j != i + 1 or tren.calls[j].arrival <= paso:
            raise ValueError(f"Revisar el paso por Arroa en {tren.trip}")
        nueva = Call(ARROA, paso, paso, True, True)
        yield replace(tren, calls=(*tren.calls[:j], nueva, *tren.calls[j:]))
