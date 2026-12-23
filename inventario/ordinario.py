"""Contrasta las ofertas ordinarias entre Tarragona y Barcelona tras el plan de obras."""

from dataclasses import replace
from datetime import date, timedelta

from castelldefels import HORAS, PLAN
from navidad_r16 import AVISO
from r16 import por_fecha

FECHAS = frozenset(date(2026, 12, 22) + timedelta(days=i) for i in range(31))
COMPLETOS = set(HORAS) - {"18054", "18055"}
VILANOVA = "71700"
FRAGMENTO = "18098"
TREN = "18096"
BARCELONA = {"79400", "71801", "71802"}


def verificar_oferta(nacional, local):
    """El GTFS regional no tiene campos pickup_type ni drop_off_type."""
    numero = nacional.number
    saliente = nacional.sequence[0] == "79400"
    if (
        local.label != ("R17" if numero.startswith("1506") else "R16")
        or nacional.sequence != local.sequence
        or nacional.number != local.number
        or set((local.sequence[0], local.sequence[-1]))
        != {"79400", "65411" if local.label == "R17" else "65400"}
    ):
        raise ValueError(f"Paradas distintas en el {numero}")
    diferencias = 0
    minutos = {
        "71500": 2,
        "71503": 1,
        "65422": 1,
        "65420": 1,
        "65405": 1,
        "65404": 1,
        "65403": 1,
        "65402": 6 if numero == "18124" else 1,
        "65401": 1,
        "71600": 1,
        "71801": 2,
        "71802": 1,
    }
    for i, (a, b) in enumerate(zip(nacional.calls, local.calls, strict=True)):
        if a.departure != b.departure:
            raise ValueError(f"Salida discordante del {numero} en {a.stop}")
        if a.arrival != b.arrival:
            if a.arrival != a.departure or a.arrival - b.arrival != minutos.get(a.stop, 0) * 60:
                raise ValueError(f"Estancia discordante del {numero} en {a.stop}")
            diferencias += 1
        permisos = (
            i != len(nacional.calls) - 1 and (a.stop not in BARCELONA or saliente),
            i != 0 and (a.stop not in BARCELONA or not saliente),
        )
        if (a.boarding, a.alighting) != permisos or not (b.boarding and b.alighting):
            raise ValueError(f"Cambian los permisos comerciales del {numero} en {a.stop}")
    return diferencias


def unir_18098(tren, anterior, segundo):
    """El bloque enlaza en la segunda visita a L’Aldea. La oferta completa da los permisos."""
    if not (
        anterior.block
        and anterior.block == segundo.block
        and anterior.label == segundo.label == "R16"
        and anterior.number == TREN
        and segundo.number == FRAGMENTO
        and tren.number == TREN
        and anterior.calls[-1] == segundo.calls[0]
        and segundo.sequence[0] == "65402"
        and len(segundo.calls) == 14
        and tren.sequence.count("65402") == 2
        and tren.sequence[-14:] == segundo.sequence
        and segundo.sequence.count(VILANOVA) == 1
    ):
        raise ValueError("Cambio de tren o de enlace en L’Aldea")
    llamadas = list(tren.calls)
    for i, b in enumerate(segundo.calls, start=len(llamadas) - 14):
        a = llamadas[i]
        if a.stop == VILANOVA:
            # El cuadro ordinario de la R16 confirma la salida de las 23:02.
            if (a.arrival, a.departure, b.arrival, b.departure) != (82860, 82860, 82860, 82920):
                raise ValueError("Revisar el minuto de la parada de Vilanova")
            llamadas[i] = replace(a, departure=b.departure)
        elif (a.arrival, a.departure) != (b.arrival, b.departure):
            raise ValueError(f"Hora del 18098 distinta en {a.stop}")
        if (a.boarding, a.alighting) != (a.stop not in BARCELONA, True) or not (
            b.alighting and b.boarding
        ):
            raise ValueError(f"Permisos discordantes del 18098 en {a.stop}")
    return tuple(llamadas)


def cotejar(trenes, regionales, issues):
    ofertas = por_fecha(t for t in regionales if t.number in COMPLETOS | {TREN, FRAGMENTO})
    esperados = {(dia, n) for n in COMPLETOS | {TREN, FRAGMENTO} for dia in FECHAS} - AVISO.keys()
    if {k for k in ofertas if k[0] not in PLAN} != esperados or any(
        (d, FRAGMENTO) in ofertas for d in PLAN
    ):
        raise ValueError("Cambió la vigencia del horario ordinario de la R16 o la R17")
    vistos = set()
    resultado = []
    for t in trenes:
        n = t.number
        comunes = t.dates & FECHAS
        if n not in COMPLETOS | {TREN} or not comunes:
            resultado.append(t)
            continue
        llamadas = set()
        for dia in comunes:
            if (dia, n) in vistos:
                raise ValueError(f"Dos trenes principales para el {n} el {dia}")
            vistos.add((dia, n))
            if n == TREN:
                llamadas.add(unir_18098(t, ofertas[dia, n], ofertas[dia, FRAGMENTO]))
                vistos.add((dia, FRAGMENTO))
                issues["18098, continuación del 18096 con salida de Vilanova a las 23:02"] += 1
            else:
                diferencias = verificar_oferta(t, ofertas[dia, n])
                issues["R16 y R17, estancias desglosadas solo en el horario regional"] += (
                    diferencias
                )
                issues["R16 y R17, calendario ordinario con todas las salidas coincidentes"] += 1
        if n == TREN:
            if t.dates - FECHAS:
                resultado.append(replace(t, dates=t.dates - FECHAS))
            (calls,) = llamadas
            resultado.append(replace(t, dates=comunes, calls=calls))
        else:
            resultado.append(t)
    if vistos != esperados:
        raise ValueError("Falta una de las circulaciones nacionales en el horario ordinario")
    return resultado


def resto(trenes):
    for t in trenes:
        fechas = t.dates - FECHAS if t.number in COMPLETOS | {FRAGMENTO} else t.dates
        if fechas:
            yield replace(t, dates=fechas)
