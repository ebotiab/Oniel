"""Desvío de Sagunt hacia los andenes (610) y hacia el sur de la estación (612)."""

import gzip
import json
from functools import lru_cache

import shapely
from shapely import Point
from shapely.ops import linemerge, substring

from albacete import comprobar_ancho
from altsasu import operativa
from guadarrama import troncales

VIAJEROS = "026100150"
MERCANCIAS = "026120020"
LINEA = "zaragoza-teruel-sagunt"
TRAMO = LINEA + ":aguja-sagunt-teruel:sagunt"
ARCOS = ("FFCC_TR460000004856", "FFCC_TR460000002861", "FFCC_TR460000003973")


# Las geometrías de Shapely 2 son inmutables. Al reconstruir la red se
# vuelven a leer y comprobar las fuentes. Solo se reutiliza el resultado de
# este cálculo puro si coinciden ambas geometrías, el orden y la tolerancia.
@lru_cache(maxsize=256)
def seguir(eje, guia, limite):
    # Muestreo cada 25 cm en cada sentido. La proyección debe avanzar
    # siempre hacia la salida comprobada, también al cambiar de arco.
    puntos = shapely.points(shapely.get_coordinates(shapely.segmentize(eje, 0.25)))
    proyecciones = shapely.line_locate_point(guia, puntos)
    return bool(
        (shapely.distance(puntos, guia) <= limite).all()
        and (proyecciones[1:] >= proyecciones[:-1]).all()
    )


def aguja(arcos, adif, alternativa):
    comun, via, ramal = arcos
    punta = Point(comun.coords[-1])
    if via.coords[0] != comun.coords[-1] or ramal.coords[0] != comun.coords[-1]:
        raise ValueError("Aguja de Sagunt sin continuidad en las tres ramas")
    acceso = linemerge([comun, via])
    sur = linemerge([comun, ramal])
    # La sección 612 se digitaliza en sentido contrario a la 610.
    otras = alternativa.reverse()
    if (
        adif.coords[0] != otras.coords[0]
        or not 19 < adif.project(punta) < 21
        or punta.distance(adif) > 2
        or not seguir(substring(adif, 0, 180), acceso, 2)
        or not seguir(substring(otras, 0, 180), sur, 2.5)
        or adif.interpolate(150).distance(sur) < 28
        or otras.interpolate(150).distance(acceso) < 28
    ):
        raise ValueError("Hay que revisar la separación entre la 610 y la 612 de Sagunt")
    return acceso


def contraste(archivo, seccion):
    arcos = troncales(archivo("ign-610-sag-eje"), ARCOS)
    for k in ("anchos", "estados"):
        datos = json.loads(gzip.decompress(archivo("ign-610-sag-" + k).read_bytes()))
        if set(datos) != set(ARCOS):
            raise ValueError("Falta contrastar una de las ramas de Sagunt")
        for a in ARCOS:
            if k == "anchos":
                comprobar_ancho(datos[a], a, 1668)
            else:
                operativa(datos[a], a)
    return aguja(arcos, seccion(VIAJEROS), seccion(MERCANCIAS))


def llegada(tramo, adif, alternativa, eje):
    # Se justifica la aguja a partir de los primeros 180 m de geometría,
    # solapando con la parte separada de la 612, y se exige la llegada a
    # los andenes que distingue a la 610.
    if tramo is None or eje is None or alternativa is None or adif is None:
        return False
    if (
        Point(tramo.coords[0]).distance(Point(adif.coords[0])) > 0.5
        or Point(tramo.coords[-1]).distance(Point(adif.coords[-1])) > 50
        or tramo.length < adif.length
        or tramo.length > adif.length + 50
    ):
        return False
    inicio = substring(tramo, 0, 180)
    return (
        seguir(inicio, eje, 2)
        and seguir(inicio, adif, 0.5)
        and seguir(substring(adif, 0, 180), inicio, 0.5)
        and inicio.interpolate(150).distance(alternativa) > 28
    )


def ampliar(result, part, otra, tramo):
    spans, ids, max_d, ref = result
    if (
        not ref
        or part.start != 0
        or part.end != part.section.length
        or part.section.key != VIAJEROS
        or otra.key != MERCANCIAS
        or ids != [TRAMO]
        or len(spans) != 1
        or spans[0][1] != part.length
        or not 0 < spans[0][0] * part.geometry.length / part.length < 80
        or not llegada(tramo, part.geometry, otra.path, part.section.contraste_ign)
    ):
        return result
    desde = spans[0][0]
    ref = {
        **ref,
        "aguja": {
            "desde_m": 0,
            "hasta_m": desde,
            "fuente": "ign-610-sag-eje",
            "ancho": "ign-610-sag-anchos",
            "estado": "ign-610-sag-estados",
            "tramo": TRAMO,
        },
        "comparación_por_distancia_desde_m": desde,
    }
    return [(0, part.length)], ids, max_d, ref
