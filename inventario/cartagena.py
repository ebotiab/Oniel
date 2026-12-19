"""Billetes de Proximidad y oferta pasante entre Cartagena y Murcia del Carmen.

Se parte de los calendarios de Renfe y de sus cuadros de Proximidad y de
los trenes comerciales del 11 de noviembre. Los códigos de cada oferta
se conservan hasta contrastar las horas y la venta por sentido y fecha.
"""

from collections import defaultdict
from dataclasses import replace
from datetime import date

REGIONALES = {"38604": "35604", "38302": "14202", "38623": "35623"}
COMERCIALES = {"37460": "01460", "37463": "01463"}
BILLETES = {**REGIONALES, **COMERCIALES}
PARADAS = ("61307", "61304", "61303", "61200")
ANTERIOR = date(2026, 12, 15)


def cotejar(plaza, tren):
    salida = plaza.number not in ("38623", "37463")
    orden = PARADAS if salida else PARADAS[::-1]
    parte = tren.calls[:4] if salida else tren.calls[-4:]
    if plaza.sequence != orden or tuple(p.stop for p in parte) != orden:
        raise ValueError(f"Paradas inesperadas entre Cartagena y Murcia en {plaza.number}")
    if len(tren.calls) <= 4 or tren.sequence[-1 if salida else 0] != "65000":
        raise ValueError(f"Falta el recorrido a València en {tren.number}")
    unidas = []
    for local, larga in zip(plaza.calls, parte, strict=True):
        esperada = larga
        if plaza.number in COMERCIALES and larga.stop != "61307":
            if (larga.boarding, larga.alighting) != (salida, not salida):
                raise ValueError(f"Revisar la venta del Intercity {tren.number}")
            esperada = replace(larga, boarding=True, alighting=True)
        unidas.append(esperada)
        if larga.stop == "61200":
            # En el billete local solo consta la hora que usa el viajero.
            if salida:
                esperada = replace(esperada, departure=larga.arrival, boarding=False)
            else:
                esperada = replace(esperada, arrival=larga.departure, alighting=False)
        if plaza.number == "38623" and local.stop == "61304":
            if (larga.arrival, larga.departure) != (75840, 75900):
                raise ValueError("Revisar la salida del 35623 de Torre-Pacheco")
            esperada = replace(esperada, departure=larga.arrival)
        if esperada != local:
            raise ValueError(f"Hora o permiso distinto en {local.stop} para {plaza.number}")
    return tuple(unidas) + tren.calls[4:] if salida else tren.calls[:-4] + tuple(unidas)


def contrastar(trenes, incidencias):
    """Cuenta el tren una sola vez. El 15 faltan las dos ramas del Intercity."""
    por_dia = defaultdict(dict)
    for tren in trenes:
        if tren.number not in {*BILLETES, *BILLETES.values()} or "61307" not in tren.sequence:
            yield tren
            continue
        for dia in tren.dates:
            if tren.number in por_dia[dia]:
                raise ValueError(f"Dos viajes de {tren.number} el {dia}")
            por_dia[dia][tren.number] = tren

    servicios = defaultdict(set)
    for dia, grupo in sorted(por_dia.items()):
        for numero, base in BILLETES.items():
            plaza, tren = grupo.get(numero), grupo.get(base)
            if not plaza and not tren and numero == "38604":
                continue
            if dia == ANTERIOR and numero in COMERCIALES and plaza and not tren:
                servicios[plaza].add(dia)
                incidencias["billete sin rama de València antes del corte"] += 1
                continue
            if not plaza or not tren:
                raise ValueError(f"Revisar oferta de {numero} y {base} el {dia}")
            paradas = cotejar(plaza, tren)
            servicios[replace(tren, calls=paradas)].add(dia)
            incidencias[f"plazas de {numero} en {base} entre Cartagena y Murcia"] += 1

    for tren, dias in servicios.items():
        yield replace(tren, dates=frozenset(dias))
