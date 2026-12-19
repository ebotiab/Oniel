"""Servicios por Huércal-Viator según el aviso de Renfe y la tabla del 11 de noviembre.

Hasta Almería hay enlace por carretera. Dos números de venta regional
comparten tren con los servicios comerciales por Granada. Se conservan
las paradas del tren y se comprueba el billete regional en cada fecha.
"""

from collections import defaultdict
from dataclasses import replace
from datetime import date

INICIO = date(2026, 12, 15)
FIN = date(2027, 1, 24)
BILLETES = {"37087": "02087", "37366": "02366"}
DIRECTO = ("05000", "56200", "56310", "56312")
CON_PARADAS = ("05000", "57003", "56103", "56200", "56301", "56305", "56308", "56310", "56312")
MADRID = ("60000", "50500", "02030", *DIRECTO)
OFERTA = {
    "13940": DIRECTO,
    "13942": CON_PARADAS,
    "13944": DIRECTO,
    "13946": CON_PARADAS,
    "13951": CON_PARADAS[::-1],
    "13953": DIRECTO[::-1],
    "13955": DIRECTO[::-1],
    "13957": CON_PARADAS[::-1],
    "02087": MADRID[::-1],
    "02366": MADRID,
    "37087": DIRECTO[::-1],
    "37366": DIRECTO,
}


def comparte(billete, tren):
    """Al final del enlace en Granada solo se anuncia la hora del viajero."""
    parte = tren.calls[:4] if billete.number == "37087" else tren.calls[-4:]
    if len(parte) != len(billete.calls):
        return False
    for a, b in zip(parte, billete.calls, strict=True):
        if a.stop == "05000":
            if billete.number == "37087":
                a = replace(a, departure=a.arrival, boarding=False)
            else:
                a = replace(a, arrival=a.departure, alighting=False)
        if a != b:
            return False
    return True


def contrastar(trenes, incidencias):
    """Contrastar los dos números por fecha antes de separar los dos medios."""
    por_dia = defaultdict(dict)
    for t in trenes:
        if t.number not in OFERTA:
            if "56312" in t.sequence:
                raise ValueError(f"Revisar el nuevo servicio de Almería {t.number}")
            continue
        if t.sequence != OFERTA[t.number] or t.source != "renfe":
            raise ValueError(f"Revisar el itinerario por Huércal de {t.number}")
        if not t.dates or min(t.dates) < INICIO or max(t.dates) > FIN:
            raise ValueError(f"Revisar el periodo de Huércal de {t.number}")
        if t.label not in (
            {"Alvia", "Intercity"}
            if t.number in BILLETES.values()
            else {"Regional", "Media Distancia"}
        ):
            raise ValueError(f"Revisar el producto en Huércal de {t.number}")
        for dia in t.dates:
            if dia in por_dia[t.number]:
                raise ValueError(f"Circulación repetida en Huércal {dia} {t.number}")
            por_dia[t.number][dia] = t

    for oferta, real in BILLETES.items():
        if por_dia[oferta].keys() != por_dia[real].keys():
            raise ValueError(f"Fechas distintas en Huércal para {oferta} y {real}")
        for dia, billete in por_dia[oferta].items():
            if not comparte(billete, por_dia[real][dia]):
                raise ValueError(f"Revisar las paradas y horas de {oferta} y {real} el {dia}")
            incidencias[f"billete regional {oferta} en el tren {real} hasta o desde Granada"] += 1

    for t in trenes:
        if t.number not in OFERTA:
            yield t
            continue
        if t.number in BILLETES:
            continue
        if t.sequence[0] == "56312":
            terminal = t.calls[1]
            calls = (replace(terminal, arrival=terminal.departure, alighting=False), *t.calls[2:])
        else:
            terminal = t.calls[-2]
            calls = (*t.calls[:-2], replace(terminal, departure=terminal.arrival, boarding=False))
        incidencias[f"autobús de enlace entre Huércal-Viator y Almería del {t.number}"] += len(
            t.dates
        )
        yield replace(t, calls=calls)
