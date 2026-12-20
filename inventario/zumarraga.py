"""Curva de la 100 en servicio al salir de Zumarraga hacia Ormaiztegi."""

import gzip
import json

from shapely import LineString, Point
from shapely.ops import substring

from albacete import comprobar_ancho
from altsasu import comprobar_estado
from guadarrama import troncales
from pertus import TO_GRID

TUNEL, SALIDA, OBRAS = ("FFCC_TR200000000694", "FFCC_TR200000000780", "FFCC_TR200000000771")


def via(archivo, numero, tunel):
    with gzip.open(archivo(f"osm-100-zum-{numero}")) as f:
        elementos = json.load(f)["elements"]
    (tramo,) = [t for t in elementos if t["type"] == "way"]
    tags = tramo["tags"]
    if (
        tramo["id"] != numero
        or tags.get("ref") != "100"
        or tags.get("railway") != "rail"
        or tags.get("gauge") != "1668"
        or tags.get("service")
        or (tags.get("tunnel") == "yes") != tunel
    ):
        raise ValueError(f"Vía de Zumarraga no identificada: {numero}")
    puntos = {n["id"]: TO_GRID(n["lon"], n["lat"]) for n in elementos if n["type"] == "node"}
    ids = tramo["nodes"]
    return ids[0], ids[-1], LineString([puntos[i] for i in ids])


def eje_contrastado(seccion, tunel, salida):
    if tunel.coords[-1] != salida.coords[0]:
        raise ValueError("Se ha abierto la vía a Ormaiztegi")
    for arco in (tunel, salida):
        a, b = (seccion.project(Point(arco.coords[i])) for i in (0, -1))
        if a >= b or arco.hausdorff_distance(substring(seccion, a, b)) > 0.3:
            raise ValueError("Revisar la curva de la 100 entre Zumarraga y Ormaiztegi")
    return tunel


def zumarraga(archivo, seccion):
    claves = (TUNEL, SALIDA, OBRAS)
    anchos, estados = (
        json.loads(gzip.decompress(archivo("ign-100-zum-" + nombre).read_bytes()))
        for nombre in ("anchos", "estados")
    )
    if set(anchos) != set(claves) or set(estados) != set(claves):
        raise ValueError("Faltan consultas de ancho o estado en Zumarraga")
    for k in claves:
        comprobar_ancho(anchos[k], k, 1435 if k == OBRAS else 1668)
        comprobar_estado(estados[k], k, "underConstruction" if k == OBRAS else "functional")
    tunel, salida, _ = troncales(archivo("ign-100-zum-eje"), claves)
    # Las dos vías de la plataforma sirven para identificar las bocas.
    # Entre ellas la curva se obtiene del IGN y se verifica contra Adif V68.
    for entrada, paso, fin, inversa in (
        (554319159, 157720731, 648066231, False),
        (648066233, 28027771, 554319160, True),
    ):
        _, a, _ = via(archivo, entrada, False)
        inicio, final, eje = via(archivo, paso, True)
        b, _, _ = via(archivo, fin, False)
        if (a, b) != (inicio, final):
            raise ValueError(f"Acceso discontinuo al túnel de Zumarraga por {paso}")
        if inversa:
            eje = eje.reverse()
        if any(Point(eje.coords[i]).distance(Point(tunel.coords[i])) > 7 for i in (0, -1)):
            raise ValueError("Revisar las bocas del túnel de Zumarraga")
    return eje_contrastado(seccion, tunel, salida)
