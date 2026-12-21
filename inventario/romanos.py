"""Separación de la 026 y la 518 entre la aguja de Cáceres y Los Romanos."""

from math import ceil

import numpy as np
from shapely import LineString, Point, distance, line_interpolate_point
from shapely.ops import substring

from eje_atlantico import punto
from orihuela import leer

DIRECTA = "150260050"
ANTIGUA = "055180030"
VIA = "lav-plasencia-badajoz:caceres:bif-la-aldihuela"
VIAS = (1073097170, 757073065, 757073064, 863791524, 863791523, 1079702421)


def cadena(archivo):
    puntos = []
    anterior = 1860129115
    for via in VIAS:
        datos = leer(archivo, f"osm-romanos-{via}")["elements"]
        (w,) = [e for e in datos if e["type"] == "way" and e["id"] == via]
        if w["nodes"][0] != anterior:
            raise ValueError(f"Vía inconexa en la salida de Cáceres: {via}")
        tags = w["tags"]
        if [
            tags.get(k) for k in ("ref", "railway", "gauge", "electrified", "voltage", "usage")
        ] != ["026", "rail", "1668", "contact_line", "25000", "main"]:
            raise ValueError(f"Revisar las características de {via} al sur de Cáceres")
        nodos = {n["id"]: punto(n) for n in datos if n["type"] == "node"}
        tramo = [nodos[n] for n in w["nodes"]]
        if puntos and puntos[-1].distance(tramo[0]) > 0.01:
            raise ValueError("Desplazamiento en la unión de las vías de Los Romanos")
        puntos.extend(tramo[1:] if puntos else tramo)
        anterior = w["nodes"][-1]
    if anterior != 11099998201:
        raise ValueError("Revisar el enlace con La Aldihuela")
    return LineString(puntos)


def verificar(eje, otra, via):
    """Comprueba el trazado entero, en orden, incluidas las dos aproximaciones."""
    if via is None or via.is_empty or not via.is_simple or eje is None or otra is None:
        return None
    origen, fin = Point(eje.coords[0]), Point(eje.coords[-1])
    if (
        origen.distance(Point(otra.coords[0])) > 1
        or fin.distance(Point(otra.coords[-1])) > 1
        or max(via.distance(origen), via.distance(fin)) > 1
    ):
        return None
    a, b = via.project(origen), via.project(fin)
    if a >= b or abs(b - a - eje.length) > 4:
        return None
    publicada = substring(via, a, b)
    # Puntos homólogos cada medio metro como máximo. Entre muestras, la suma
    # de los dos desplazamientos hasta el punto más cercano acota el error.
    n = ceil(max(eje.length, publicada.length) * 2)
    fracciones = np.linspace(0, 1, n + 1)
    ref = line_interpolate_point(eje, fracciones, normalized=True)
    red = line_interpolate_point(publicada, fracciones, normalized=True)
    cota = float(distance(ref, red).max()) + (eje.length + publicada.length) / (2 * n)
    if cota > 5:
        return None
    # La 518 comparte ambas agujas. Se exige una separación en el interior
    # además de la continuidad y el ajuste completo a la 026.
    separacion = float(
        distance(line_interpolate_point(otra, fracciones[::20], normalized=True), publicada).max()
    )
    if separacion < 1000:
        return None
    return {
        "cota_de_distancia_m": round(cota, 2),
        "separación_interior_518_m": round(separacion, 1),
    }


def exigir(archivo, v68):
    resultado = verificar(v68(DIRECTA), v68(ANTIGUA), cadena(archivo))
    if not resultado:
        raise ValueError("Revisar la continuidad de la 026 y la 518 al sur de Cáceres")


def comparar(part, alternativa, vias):
    if (
        part.start != 0
        or part.end != 2892
        or part.section.key != DIRECTA
        or alternativa.key != ANTIGUA
        or alternativa.length != 4190
        or alternativa.gauge != "I"
    ):
        raise ValueError("Revisar los extremos de la 026 y la 518")
    resultado = verificar(part.geometry, alternativa.path, vias.get(VIA))
    if not resultado:
        return [], [], None, None
    return (
        [(0, part.length)],
        [VIA],
        resultado["cota_de_distancia_m"],
        {
            "línea": VIA.split(":")[0],
            "tramos": [VIA],
            "fuentes": [f"osm-romanos-{n}" for n in VIAS],
            "contraste": "Adif V68 y seis vías consecutivas de la 026 en OSM",
            **resultado,
        },
    )
