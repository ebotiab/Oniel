"""Comprobación del extremo ferroviario del PAT de Castelldefels en la R16 y R17.

Las horas son las de la columna Sant Vicenç de Calders en los cuadros
del 15 al 21 de diciembre. El 15 no hay días de servicio en el fichero
regional descargado el 16. Ese día se comprueba con el cuadro y la oferta nacional.
"""

from dataclasses import replace
from datetime import date

from horarios import Train

PLAN = frozenset(date(2026, 12, day) for day in range(15, 22))
ENLACE = "71600"
SALIDAS = {
    "18121": "06:49",
    "18123": "08:19",
    "18125": "12:19",
    "18127": "14:19",
    "18129": "15:49",
    "18131": "17:19",
    "18133": "18:49",
    "18055": "20:19",
    "18135": "21:49",
    "15061": "09:19",
    "15063": "11:19",
    "15065": "13:19",
}
LLEGADAS = {
    "18120": "07:22",
    "18054": "08:49",
    "18122": "10:49",
    "18124": "12:49",
    "18126": "14:49",
    "18128": "16:49",
    "18130": "18:19",
    "18132": "19:49",
    "18134": "21:19",
    "15060": "11:50",
    "15062": "13:50",
    "15064": "22:20",
}
HORAS = SALIDAS | LLEGADAS
SALOU = {"15060", "15062", "15064"}
PERMISOS = {"65400", "65411"}


def hora(n):
    h, m = map(int, HORAS[n].split(":"))
    return (h * 60 + m) * 60


def terminal(train: Train):
    n = train.number
    empieza = n in SALIDAS
    if train.sequence.count(ENLACE) != 1 or train.sequence[0 if empieza else -1] != "79400":
        raise ValueError(f"Revisar los extremos del {n}")
    index = train.sequence.index(ENLACE)
    c = train.calls[index]
    plan = hora(n)
    if empieza:
        if not c.boarding or c.departure != plan - 60:
            raise ValueError(f"Cambia la salida del {n}")
        return (
            replace(c, arrival=plan, departure=plan, alighting=False),
            *train.calls[index + 1 :],
        )
    # Desde Salou ambos GTFS dan un minuto menos que el cuadro. No se atribuye
    # una espera del transbordo a la llegada ferroviaria.
    llegada = plan - 60 if n in SALOU else plan
    if not c.alighting or c.arrival != llegada + (60 if n.startswith("181") else 0):
        raise ValueError(f"Cambia la llegada del {n}")
    return (*train.calls[:index], replace(c, arrival=llegada, departure=llegada, boarding=False))


def comparar(calls, regional):
    n = regional.number
    orig = 0 if n in SALIDAS else -1
    c = regional.calls[orig]
    t = calls[orig]
    if (c.stop, c.arrival, c.departure) != (ENLACE, t.arrival, t.departure) or not (
        c.boarding if n in SALIDAS else c.alighting
    ):
        raise ValueError(f"Extremo de Rodalies distinto del cuadro y de la oferta elegida en {n}")
    if n in {"18054", "18055"}:
        # r16.verificar_parcial coteja las dos mitades. El horario nacional
        # prolonga el servicio a Vinaròs y visita dos veces L’Aldea.
        return
    if len(calls) != len(regional.calls):
        raise ValueError(f"Número de paradas distinto para el {n}")
    for i, (a, b) in enumerate(zip(calls, regional.calls, strict=True)):
        if a.stop != b.stop or a.departure != b.departure:
            raise ValueError(f"Parada o salida distinta en {n}, {a.stop}")
        if i in {0, len(calls) - 1}:
            if (
                a.stop not in PERMISOS | {ENLACE}
                or a.arrival != b.arrival
                or not (a.boarding and b.boarding if i == 0 else a.alighting and b.alighting)
            ):
                raise ValueError(f"Extremo incompatible en {n}, {a.stop}")
            continue
        if (a.boarding, a.alighting) != (b.boarding, b.alighting):
            raise ValueError(f"Cambio en los permisos de {n}, {a.stop}")
        if a.arrival == b.arrival:
            continue
        minutos = {
            "71500": 2,
            "71503": 1,
            "65422": 1,
            "65420": 1,
            "65405": 1,
            "65404": 1,
            "65403": 1,
            "65402": 6 if n == "18124" else 1,
            "65401": 1,
        }
        if a.arrival != a.departure or (a.arrival - b.arrival) != 60 * minutos.get(a.stop, 0):
            raise ValueError(f"Cambia la estancia en {a.stop} del {n}")


def ajustar(trenes, regionales, issues):
    idx = {}
    for r in regionales:
        if r.number not in HORAS:
            continue
        for day in r.dates & PLAN:
            if (
                r.label != ("R17" if r.number.startswith("1506") else "R16")
                or (r.number, day) in idx
            ):
                raise ValueError(f"Comprobar la oferta de {r.number} el {day}")
            idx[r.number, day] = r
    seen = set()
    resultado = []
    for tren in trenes:
        n = tren.number
        dias = tren.dates & PLAN
        if n not in HORAS or not dias:
            resultado.append(tren)
            continue
        calls = terminal(tren)
        for day in dias:
            if (n, day) in seen:
                raise ValueError(f"Dos ofertas para {n} el {day}")
            seen.add((n, day))
            if day != min(PLAN):
                if (n, day) not in idx:
                    raise ValueError(f"Falta {n} en el calendario regional el {day}")
                comparar(calls, idx.pop((n, day)))
            issues["extremo ferroviario contrastado en Sant Vicenç, R16 y R17"] += 1
            if n in SALOU:
                issues[
                    "llegada de Salou un minuto antes en el horario de Renfe que en el cartel"
                ] += 1
        if tren.dates - PLAN:
            resultado.append(replace(tren, dates=tren.dates - PLAN))
        resultado.append(replace(tren, calls=calls, dates=dias))
    if idx or seen != {(n, day) for n in HORAS for day in PLAN}:
        raise ValueError("Revisar el calendario del plan de transporte de la R16 y R17")
    return resultado


def descontar(trenes):
    """Descontar solamente las fechas ya verificadas y conservadas en la oferta nacional."""
    for t in trenes:
        fechas = t.dates - PLAN if t.number in HORAS else t.dates
        if fechas:
            yield replace(t, dates=fechas)
