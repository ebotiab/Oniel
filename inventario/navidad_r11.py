"""Cruce independiente de los cuadros de la R11 y las dos ofertas de Renfe."""

from collections import defaultdict
from dataclasses import replace
from datetime import date, timedelta

from r16 import por_fecha

INICIO, FIN = date(2026, 12, 22), date(2027, 1, 6)
NAVIDAD, VIGILIA = date(2026, 12, 25), date(2026, 12, 24)
FESTIVOS = {NAVIDAD, date(2026, 12, 26), date(2027, 1, 1), FIN}
AVISO = {
    # Nombre comercial, origen, salida, llegada y llamadas del cuadro especial.
    "15770": ("79300", "06:14", "07:40", 8),
    "15862": ("79315", "12:35", "15:10", 27),
    "15866": ("79315", "14:35", "17:10", 27),
    "15868": ("79309", "15:46", "17:40", 10),
}
BAJAS = {
    "15738": ("71801", "20:46", "79309", "22:43"),
    "15850": ("79309", "06:41", "71801", "08:40"),
}


def hora(t):
    if t % 60:
        raise ValueError(f"Segundos en la oferta de la R11: {t}")
    return f"{t // 3600:02}:{t // 60 % 60:02}"


def coinciden(a, b):
    return len(a) == len(b) and all(
        (x.stop, x.departure, x.arrival) == (y.stop, y.departure, y.arrival)
        for x, y in zip(a, b, strict=True)
    )


def navidad_r11(trenes, locales, issues):
    numeros = set(AVISO) | set(BAJAS)
    regional = por_fecha(t for t in locales if t.label == "R11" and t.number in numeros)
    nacional = por_fecha(t for t in trenes if t.number in numeros)
    # El cuadro especial de las páginas 2 y 4 manda sobre el GTFS general.
    # El regional del 23 desplaza la supresión del 15738 al 24. Mantener el
    # desacuerdo hasta poder contrastar su circulación con otra fuente.
    ausentes = {(VIGILIA, "15738"), (NAVIDAD, "15850")}
    for n, esperado in BAJAS.items():
        for d in (VIGILIA, NAVIDAD):
            k = (d, n)
            if (k not in regional) != (k in ausentes) or k not in nacional:
                raise ValueError(f"Revisar el día {d} el tren {n}")
            for t in (nacional[k], regional[k]) if k in regional else (nacional[k],):
                a, b = t.calls[0], t.calls[-1]
                if (a.stop, hora(a.departure), b.stop, hora(b.arrival)) != esperado:
                    raise ValueError(f"Revisar el día {d} el tren {n}")
        issues["R11, retirado expresamente en Navidad"] += 1
    issues["R11, el 15738 falta el 24 en el regional y el 25 en el cuadro de Navidad"] += 1
    cambios = {}
    for i in range((FIN - INICIO).days + 1):
        dia = INICIO + timedelta(days=i)
        for n, esperado in AVISO.items():
            if n in {"15770", "15868"} and (dia.weekday() >= 5 or dia in FESTIVOS):
                continue
            a, b = nacional[dia, n], regional[dia, n]
            propuesta = (
                b.calls[0].stop,
                hora(b.calls[0].departure),
                hora(b.calls[-1].arrival),
                len(b.calls),
            )
            if (
                propuesta != esperado
                or b.calls[-1].stop != "71801"
                or a.sequence[-len(b.calls) :] != b.sequence
            ):
                raise ValueError(f"Revisar {n} el {dia} en el cuadro de Navidad")
            # El fichero regional no contiene instrucciones de venta. Se mantienen
            # las explícitas del nacional e impide bajarse en el nuevo origen.
            cambios[dia, n] = tuple(
                replace(c, boarding=original.boarding, alighting=j > 0 and original.alighting)
                for j, (c, original) in enumerate(
                    zip(b.calls, a.calls[-len(b.calls) :], strict=True)
                )
            )
            issues["R11, horario del cuadro y del GTFS regional"] += 1
    for t in trenes:
        if t.number not in numeros:
            yield t
            continue
        por_horas = defaultdict(set)
        for dia in sorted(t.dates):
            if t.number in BAJAS and dia == NAVIDAD:
                continue
            por_horas[cambios.get((dia, t.number), t.calls)].add(dia)
        for calls, days in por_horas.items():
            yield replace(t, calls=calls, dates=frozenset(days))


def locales_r11(trenes, referencia, issues):
    """No duplicar un viaje con las mismas paradas y horas por omisión de permisos."""

    def en_tramo(n):
        return n.startswith(("157", "158"))

    nacional = por_fecha(t for t in referencia if en_tramo(t.number))
    for t in trenes:
        if t.label != "R11" or not en_tramo(t.number):
            yield t
            continue
        conservar = set()
        for d in t.dates:
            if t.number in BAJAS and d == NAVIDAD:
                continue
            nacional_dia = nacional.get((d, t.number))
            if nacional_dia and coinciden(nacional_dia.calls, t.calls):
                if not all(c.boarding and c.alighting for c in t.calls):
                    raise ValueError(f"Revisar los permisos regionales de {t.number}")
                issues["R11, oferta simultánea con permisos expresos en el nacional"] += 1
            else:
                conservar.add(d)
        if conservar:
            yield replace(t, dates=frozenset(conservar))
