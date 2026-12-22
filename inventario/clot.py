"""Pasos distintos de las líneas 270 y 276 entre El Clot y Sant Andreu."""

from dataclasses import dataclass
from math import ceil

import numpy as np
from shapely import LineString, Point, distance, line_interpolate_point
from shapely.ops import substring

from eje_atlantico import punto
from orihuela import leer

LINEA = "barcelona-girona-portbou"
TRAMO = f"{LINEA}:barcelona-el-clot:barcelona-sant-andreu"
SECCIONES = {
    "022700004": ("79009", "B7900", 600, "022760160"),
    "022700006": ("B7900", "79002", 700, "022760155"),
    "022700008": ("79002", "79004", 1700, None),
}
IDA = (385483971, 38918633, 829719541, 1107829599, 1125709367, 1487228208)
VUELTA = (1487228207, 1125709365, 1107829601, 1107829607, 191144252, 882872036, 385539472)
MATARO = (385539487, 1134144726, 385483986, 882897747)
FUENTES = ("osm-clot-6021916", "osm-clot-6021949", "osm-clot-18371631")


@dataclass(frozen=True)
class Paso:
    ida: LineString
    vuelta: LineString
    mataro: LineString


def cadena(archivo, fuente, vias):
    datos = leer(archivo, fuente)["elements"]
    nodos = {n["id"]: n for n in datos if n["type"] == "node"}
    por_id = {w["id"]: w for w in datos if w["type"] == "way"}
    (rel,) = (r for r in datos if r["type"] == "relation" and str(r["id"]) == fuente.split("-")[-1])
    ids = [r["ref"] for r in rel["members"] if r["type"] == "way"]
    i = ids.index(vias[0])
    if tuple(ids[i : i + len(vias)]) != vias:
        raise ValueError(f"{fuente} ha cambiado de vía")
    orden = []
    for via in vias:
        w = por_id[via]
        t = w["tags"]
        if (
            t.get("railway") != "rail"
            or t.get("gauge") != "1668"
            or t.get("service")
            or t.get("voltage") != "3000"
            or t.get("electrified") != "contact_line"
            or t.get("ref") not in (("276",) if vias == MATARO else ("270", "D4 270", "R2;R2N;R11"))
        ):
            raise ValueError(f"Revisar el ancho o uso en la vía {via}")
        if orden and orden[-1] != w["nodes"][0]:
            raise ValueError("Discontinuidad en el túnel de Aragó")
        orden.extend(w["nodes"][1 if orden else 0 :])
    curva = LineString([punto(nodos[n]) for n in orden])
    if not curva.is_simple or curva.is_empty:
        raise ValueError("Revisar el orden de las vías al norte de El Clot")
    return curva


def entre(linea, extremos):
    i, j = (linea.project(Point(x)) for x in extremos)
    return substring(linea, i, j) if j > i else None


def muestras(linea, n):
    return line_interpolate_point(linea, np.linspace(0, 1, n + 1), normalized=True)


def preparar(archivo, adif):
    ida = cadena(archivo, FUENTES[0], IDA)
    vuelta = cadena(archivo, FUENTES[1], VUELTA).reverse()
    mataro = cadena(archivo, FUENTES[2], MATARO)
    resultado = {}
    anterior = None
    for clave, (_, _, largo, _) in SECCIONES.items():
        g = adif(clave)
        extremos = (g.coords[0], g.coords[-1])
        a = entre(ida, extremos)
        v = entre(vuelta, extremos)
        if a is None or v is None or anterior is not None and anterior != extremos[0]:
            raise ValueError("Revisar los extremos de la 270")
        anterior = extremos[1]
        for linea, otra in ((a, vuelta), (v, ida)):
            puntos = muestras(linea, ceil(2 * linea.length))
            if (
                abs(linea.length - largo) > 85
                or distance(puntos, otra).max() + 0.25 > 21
                or linea.distance(mataro) < 7
                or distance(puntos, g).max() + 0.25 > 49
            ):
                raise ValueError(f"Revisar los dos sentidos y la separación de Mataró en {clave}")
        resultado[clave] = Paso(a, v, mataro)
    return resultado


def comparar(parte, via, alternativa):
    seccion = parte.section
    paso = seccion.clot
    origen, destino, metros, paralela = SECCIONES[seccion.key]
    if (
        paso is None
        or alternativa != paralela
        or parte.start
        or parte.end != metros
        or (seccion.origin, seccion.destination, seccion.length, seccion.gauge)
        != (origen, destino, metros, "I")
    ):
        raise ValueError(f"Revisar la tramificación de {seccion.key}")
    falta = ([], [], None, None)
    if via is None or not via.is_simple or via.is_empty:
        return falta
    curva = paso.ida
    tramo = entre(via, (curva.coords[0], curva.coords[-1]))
    if tramo is None or tramo.distance(paso.mataro) < 7:
        return falta
    # El límite añade la distancia que pueden recorrer ambas curvas desde
    # una muestra hasta el punto más lejano de su intervalo.
    n = ceil(2 * max(tramo.length, curva.length))
    cota = distance(muestras(curva, n), muestras(tramo, n)).max() + (
        tramo.length + curva.length
    ) / (2 * n)
    if cota > 1:
        return falta
    return (
        [(0, metros)],
        [TRAMO],
        round(float(cota), 2),
        {
            "línea": LINEA,
            "tramos": [TRAMO],
            "fuentes": list(FUENTES),
            "contraste": "R11 en los dos sentidos y separación de la línea 276",
            "separación_276_m": round(tramo.distance(paso.mataro), 2),
        },
    )
