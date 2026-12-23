"""Pasos por la 276 en ambos sentidos contrastados con el archivo de Renfe conservado por Valfiguer."""

from collections import defaultdict
from datetime import date, datetime, timedelta
from itertools import chain, pairwise

from shapely import Point

import historial_renfe
from red import TO_GRID

FICHERO = "hospitalet-renfe_2026-12-21.csv.gz"
NUMEROS = ("15032", "17050", "17056", "18096")
DIAS = tuple(date(2026, 12, d) for d in (16, 19, 20))
DIA_21 = date(2026, 12, 21)
FICHERO_21 = "hospitalet-renfe_2026-12-22.csv.gz"
NUMEROS_21 = ("15032", "17050", "17056", "18093", "18096")
DESDE_SANTS = ("18093", DIA_21)
SALIDAS = {
    # El sufijo del viaje de Renfe no siempre coincide con la fecha comercial.
    ("15032", DIA_21): ("1503212026-12-20", 9),
    ("17050", DIA_21): ("1705012026-12-20", 12),
    ("17056", DIA_21): ("1705612026-12-20", 10),
    DESDE_SANTS: ("1809312026-12-20", 5),
    ("18096", DIA_21): ("1809612026-12-22", 5),
    ("15032", date(2026, 12, 16)): ("1503212026-12-15", 2),
    ("17050", date(2026, 12, 19)): ("1705012026-12-18", 9),
    ("17056", date(2026, 12, 19)): ("1705612026-12-18", 10),
    ("18096", date(2026, 12, 19)): ("1809612026-12-18", 7),
}
TRAMO = "022760200"
ESTADO = "posición de Valfiguer"
PREFIJO = "valfiguer-276-"


def identificar(recibido, numero, fila):
    """El 18096 llega a Sants de madrugada. El 17056 también puede hacerlo con retraso."""
    salida = recibido.date()
    if numero in ("18096", "17056") and recibido.hour < 3:
        salida -= timedelta(days=1)
    if (numero, salida) not in SALIDAS:
        return None
    viaje, _ = SALIDAS[numero, salida]
    # El 18096 del 21 cambia de identificador al pasar la medianoche.
    # El fichero conserva hasta las 00:00:01 la edición previa, fuera de la 276.
    if (numero, salida) == ("18096", DIA_21) and (
        recibido.date() == DIA_21 or (recibido.hour, recibido.minute, recibido.second) <= (0, 0, 1)
    ):
        viaje = "1809612026-12-20"
    if fila["trip_id"] != viaje:
        raise ValueError(f"Otra edición de {viaje}")
    return numero, salida


def comprobar_serie(muestras, cantidad, *, desde_sants=False):
    signo = -1 if desde_sants else 1
    if len(muestras) != cantidad:
        raise ValueError("Número de posiciones distinto al de la serie contrastada")
    for a, b in pairwise(muestras):
        if not (a[0] < b[0] <= a[0] + timedelta(seconds=45) and a[1] < b[1]):
            raise ValueError("Marcas temporales incompatibles")
        if signo * (a[2] - b[2]) <= 30:
            raise ValueError("Posiciones repetidas o sentido de marcha incorrecto")
    if signo * (muestras[0][2] - muestras[-1][2]) < 100:
        raise ValueError("Desplazamiento insuficiente en la 276")


def pasos(filas, sections, tree):
    tramo = next(s for s in sections if s.key == TRAMO)
    if {tramo.origin, tramo.destination} != {"72305", "71801"}:
        raise ValueError("Extremos de la 276 distintos de L’Hospitalet y Sants")
    muestras = defaultdict(list)
    for recibido, numero, fila in filas:
        clave = identificar(recibido, numero, fila)
        if clave is None or not fila["lon"] or not fila["lat"]:
            continue
        p = Point(*TO_GRID(float(fila["lon"]), float(fila["lat"])))
        d = p.distance(tramo.path)
        if d >= 1 or len(tree.query(p, predicate="dwithin", distance=10)) != 1:
            continue
        # Se conservan ambos relojes. El archivo ya corrigió la hora de cabecera.
        cabecera = datetime.fromtimestamp(int(fila["reported_at"]), historial_renfe.ZONA)
        if not timedelta() <= recibido - cabecera <= timedelta(seconds=20):
            raise ValueError("Desfase de la cabecera de Renfe")
        a_sants = tramo.path.project(p)
        if tramo.origin != "71801":
            a_sants = tramo.path.length - a_sants
        fuente = f"{PREFIJO}{numero}-{fila['received_at']}"
        item = (
            recibido.isoformat(),
            cabecera.isoformat(),
            fuente,
            fila["trip_id"],
            ESTADO,
            TRAMO,
            round(d, 2),
            "",
        )
        muestras[clave].append((recibido, cabecera, a_sants, item, fila))

    for clave, (_, cantidad) in SALIDAS.items():
        serie = muestras[clave]
        comprobar_serie(serie, cantidad, desde_sants=clave == DESDE_SANTS)
        for _, _, _, item, fila in serie:
            yield clave, item, fila


def filas_archivadas(base):
    filas = historial_renfe.leer(
        base / "originales" / "posiciones-hospitalet", FICHERO, NUMEROS, DIAS
    )
    dia_21 = historial_renfe.leer(
        base / "originales" / "posiciones-hospitalet-21",
        FICHERO_21,
        NUMEROS_21,
        [DIA_21],
        dias_utc=True,
    )
    return chain(filas, dia_21)


def observaciones(base, sections, tree):
    for _, item, _ in pasos(filas_archivadas(base), sections, tree):
        yield item
