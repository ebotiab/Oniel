"""Oferta de Renfe en el corte de Algeciras, comprobada el 18 de diciembre.

Los billetes 09331 y 09366 incluyen carretera. Entre Madrid y Córdoba
coinciden con varios AVE. El enlace a Málaga identifica el de cada sentido.
Además, el billete de Ronda enlaza en Antequera-Santa Ana con ese mismo tren.
"""

from collections import defaultdict
from datetime import date

DIRECTO = ("02030", "02003", "55007", "55018", "55020")
CON_PARADAS = (
    "02030",
    "02003",
    "54400",
    "55001",
    "55003",
    "55005",
    "55007",
    "55008",
    "55010",
    "55011",
    "55012",
    "55013",
    "55014",
    "55015",
    "55017",
    "55018",
    "55019",
    "55020",
)
AUTOBUSES = {
    **dict.fromkeys(("13062", "13064", "13076"), DIRECTO),
    **dict.fromkeys(("13063", "13065", "13077"), DIRECTO[::-1]),
    **dict.fromkeys(("35062", "35064"), CON_PARADAS),
    **dict.fromkeys(("35065", "35077"), CON_PARADAS[::-1]),
}
BILLETES = {"09331": "02193", "09366": "02082"}
DE_MADRID = ("60000", "50500", "02003", "55007", "55018", "55020")
INICIO = date(2026, 12, 15)
FIN = date(2027, 1, 24)


def coincide(billete, tren, fecha):
    """Comparar también los trenes de enlace aunque el billete omita Puente Genil."""
    if tren.label != "AVE" or billete.label != "Intercity":
        return False
    if billete.number == "09366":
        if billete.sequence != DE_MADRID or tren.sequence != (*DE_MADRID[:3], "54413"):
            return False
        a, b, enlace = billete.calls[:3]
        x, y, estacion = tren.calls[:3]
        return (a.departure, b.arrival, b.departure, enlace.arrival) == (
            x.departure,
            y.arrival,
            y.departure,
            estacion.arrival,
        )
    if billete.sequence != DE_MADRID[::-1] or tren.sequence != (
        "54413",
        "02003",
        "02002",
        "50500",
        "60000",
    ):
        return False
    enlace, a, b = billete.calls[-3:]
    estacion, puente, x, y = tren.calls[-4:]
    horas = (69960, 70020) if fecha == date(2026, 12, 16) else (70260, 70320)
    return (puente.arrival, puente.departure) == horas and (
        enlace.departure,
        a.arrival,
        a.departure,
        b.arrival,
    ) == (estacion.departure, x.arrival, x.departure, y.arrival)


def contrastar(trenes, incidencias):
    """Excluir solo ofertas cotejadas. El AVE conserva sus horas y paradas."""
    respaldos = defaultdict(list)
    for tren in trenes:
        if tren.number in BILLETES.values():
            for fecha in tren.dates:
                respaldos[tren.number, fecha].append(tren)
    conservados = []
    revisados = set()
    for tren in trenes:
        numero = tren.number
        if numero not in BILLETES and numero not in AUTOBUSES:
            conservados.append(tren)
            continue
        if (
            tren.source != "renfe"
            or not tren.dates
            or not INICIO <= min(tren.dates) <= max(tren.dates) <= FIN
        ):
            raise ValueError(f"Revisar las fechas del plan de Algeciras para {numero}")
        if numero in AUTOBUSES and (tren.label != "Regional" or tren.sequence != AUTOBUSES[numero]):
            raise ValueError(f"Revisar las paradas del autobús de Algeciras {numero}")
        for fecha in tren.dates:
            if (numero, fecha) in revisados:
                raise ValueError(f"Oferta repetida de Algeciras el {fecha}: {numero}")
            revisados.add((numero, fecha))
            if numero in AUTOBUSES:
                incidencias[f"autobús entre Antequera AV y Algeciras {numero}"] += 1
                continue
            ave = BILLETES[numero]
            opciones = respaldos[ave, fecha]
            if len(opciones) != 1 or not coincide(tren, opciones[0], fecha):
                raise ValueError(
                    f"{fecha}: revisar el billete de Algeciras {numero} y el AVE {ave}"
                )
            incidencias[f"billete de Algeciras {numero} con autobús y AVE {ave}"] += 1
    return conservados
