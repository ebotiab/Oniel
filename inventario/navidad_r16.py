"""Excepciones sin transbordo que excluye el cuadro de Navidad de la R16."""

from dataclasses import replace
from datetime import date

from r16 import por_fecha

AVISO = {
    (date(2026, 12, 24), "18135"): ("79400", 74700, "65400", 84720),
    (date(2026, 12, 25), "18120"): ("65400", 20640, "79400", 30420),
}


def navidad(trenes, locales, issues):
    """El regional del 23 confirma las dos supresiones del cuadro. El nacional sigue ofertándolas."""
    numeros = {n for _, n in AVISO}
    oferta = por_fecha(t for t in locales if t.label == "R16" and t.number in numeros)
    nacional = por_fecha(t for t in trenes if t.number in numeros)
    for k, referencia in AVISO.items():
        if k not in nacional or k in oferta:
            raise ValueError(f"Ha cambiado el calendario de Navidad de la R16 para {k}")
        tren = nacional[k]
        a, b = tren.calls[0], tren.calls[-1]
        if (a.stop, a.departure, b.stop, b.arrival) != referencia:
            raise ValueError(f"Ha cambiado el recorrido de Navidad de la R16 para {k}")
        issues["R16, trenes excluidos expresamente en Nochebuena o Navidad"] += 1
    resultado = []
    for tren in trenes:
        if tren.number not in numeros:
            resultado.append(tren)
            continue
        conservar = tren.dates - {dia for dia, n in AVISO if n == tren.number}
        if conservar:
            resultado.append(replace(tren, dates=conservar))
    return resultado
