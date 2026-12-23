"""Intercity de Barcelona en la línea 100 entre Tolosa e Irún, diciembre de 2026."""

import json
from collections import defaultdict
from datetime import date, timedelta
from functools import lru_cache

from shapely import Point, STRtree

import historial_renfe
from horarios import ROOT
from red import TO_GRID, features, project

NUMEROS = ("00530", "00533")
TRAMOS = ("011000410", "011000415", "011000425", "011000430", "011000440")
FECHAS = tuple(date(2026, 12, d) for d in range(16, 21))
NOMBRE = "irun-renfe_2026-12-21.csv.gz"
ORIGINAL = ROOT / "originales" / "posiciones-irun"


def extraer(ruta, destino):
    historial_renfe.extraer(ruta, destino, NOMBRE, NUMEROS, FECHAS, "2026-12-21")


def recorrido(puntos, numero):
    """Una emisión, cinco secciones consecutivas y avance por la última de la frontera."""
    if numero not in NUMEROS:
        raise ValueError(numero)
    sentido = 1 if numero == "00530" else -1
    orden = TRAMOS[::sentido]
    instantes = []
    for tramo in orden:
        paso = sorted({hora for hora, seccion, _ in puntos if seccion == tramo})
        if not paso or (instantes and min(paso) <= instantes[-1]):
            return False
        instantes.append(max(paso))
    if max(h for h, *_ in puntos) - min(h for h, *_ in puntos) > timedelta(hours=2):
        return False

    # Solo se utiliza el movimiento hacia o desde Irún, sin exigir la posición del andén.
    extremo = sorted((hora, x) for hora, tramo, x in puntos if tramo == TRAMOS[-1])
    return (
        len({round(x) for _, x in extremo}) >= 3
        and (extremo[-1][1] - extremo[0][1]) * sentido >= 6000
    )


def verificar(directorio=ORIGINAL):
    fuentes = json.loads((ROOT / "fuentes.json").read_bytes())
    trazados = {k: project(v) for k, v in features(fuentes, "tramos", "CODTRAMO").items()}
    claves = list(trazados)
    arbol = STRtree(list(trazados.values()))
    registros = defaultdict(list)
    for hora, numero, fila in historial_renfe.leer(directorio, NOMBRE, NUMEROS, FECHAS):
        x, y = float(fila["lon"]), float(fila["lat"])
        if not (-2.2 <= x <= -1.76 and 43.08 <= y <= 43.4):
            continue
        p = Point(*TO_GRID(x, y))
        # Puntos a menos de cinco metros del eje y sin alternativa en 80 m.
        indices = arbol.query(p, predicate="dwithin", distance=80)
        if len(indices) != 1:
            continue
        tramo = claves[indices[0]]
        via = trazados[tramo]
        if tramo in TRAMOS and p.distance(via) < 5:
            registros[hora.date(), numero, fila["trip_id"]].append((hora, tramo, via.project(p)))

    # Renfe puede publicar la misma circulación con dos identificadores de viaje.
    completas = {
        (dia, numero) for (dia, numero, _), puntos in registros.items() if recorrido(puntos, numero)
    }
    return sorted(completas)


@lru_cache(maxsize=1)
def contraste_vigente():
    # Hay dos jornadas con los cinco tramos ordenados hacia Irún y cuatro desde allí.
    # No se extrapola ninguna hora real desde la secuencia de posiciones.
    return set(verificar()) == {
        (date(2026, 12, dia), numero)
        for numero, dias in [("00530", [16, 17]), ("00533", [16, 18, 19, 20])]
        for dia in dias
    }


if __name__ == "__main__":
    for dia, numero in verificar():
        print(dia, numero)
