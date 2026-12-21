"""Una parada común para las líneas de vía métrica 740 y 762 en Pravia."""

from math import ceil

import numpy as np
from shapely import LineString, Point, distance, line_interpolate_point, union_all
from shapely.ops import substring

from eje_atlantico import punto
from orihuela import leer
from pertus import gml_curve, xml

FERROL = "087400110"
TRUBIA = "087620010"
PARADA = 3649543198
VIAS = (1208798759, 360407500, 360407490, 507098345, 232313654)
NUDOS = (11200051986, 3649544049, 3649544041, 3649544040, PARADA, 3649544028)


def recorrido(elementos, relacion, orden):
    (ficha,) = [e for e in elementos if e["type"] == "relation" and e["id"] == relacion]
    pasos = [m["ref"] for m in ficha["members"] if m["type"] == "way"]
    paradas = [m["ref"] for m in ficha["members"] if m["type"] == "node" and m["role"] == "stop"]
    if paradas.count(PARADA) != 1 or pasos.count(orden[0]) != 1:
        raise ValueError(f"Revisar el paso del regional por Pravia en {relacion}")
    i = pasos.index(orden[0])
    if tuple(pasos[i : i + len(orden)]) != orden:
        raise ValueError(f"Revisar el enlace 740–762 en {relacion}")


def itinerario(archivo):
    def elementos(n):
        return leer(archivo, f"osm-pravia-{n}")["elements"]

    for rel, orden in ((2063423, VIAS), (5363066, VIAS[::-1])):
        recorrido(elementos(rel), rel, orden)
    puntos = []
    for via, a, b in zip(VIAS, NUDOS[:-1], NUDOS[1:], strict=True):
        datos = elementos(via)
        nodos = {e["id"]: e for e in datos if e["type"] == "node"}
        (w,) = [e for e in datos if e["type"] == "way" and e["id"] == via]
        tags = w["tags"]
        if (tags.get("railway"), tags.get("gauge")) != ("narrow_gauge", "1000"):
            raise ValueError(f"Cambio de ancho en Pravia en {via}")
        ids = w["nodes"]
        i, j = ids.index(a), ids.index(b)
        if i > j:
            ids = ids[j : i + 1][::-1]
        else:
            ids = ids[i : j + 1]
        if PARADA in ids and nodos[PARADA]["tags"].get("public_transport") != "stop_position":
            raise ValueError("Revisar el punto de parada en Pravia")
        tramo = [punto(nodos[n]) for n in ids]
        if via == VIAS[-1]:
            if puntos[-1] != tramo[0]:
                raise ValueError("Los dos accesos de Pravia terminan en puntos distintos")
            return LineString(puntos), LineString(tramo[::-1])
        if puntos and puntos[-1] != tramo[0]:
            raise ValueError(f"Vías inconexas en Pravia en {a}")
        puntos.extend(tramo[1:] if puntos else tramo)
    raise ValueError("Falta la vía de Trubia en Pravia")


def comprobar_ign(archivo, caminos):
    # La IGR incluye ejes representativos y vías individuales. Se usa solo
    # para corroborar la plataforma, sin deducir una vía fija de andén.
    claves = {f"FFCC_TR33{n:010}" for n in (2406, 2405, 1460, 416, 1122, 1777, 1795, 2786)}
    referencias = {
        x.findtext(".//{*}localId"): gml_curve(x)
        for x in xml(archivo("ign-pravia")).findall(".//{*}RailwayLink")
        if x.findtext(".//{*}localId") in claves
    }
    if referencias.keys() != claves:
        raise ValueError("Revisar la referencia del IGN en Pravia")
    plataforma = union_all(list(referencias.values()))
    for via in caminos:
        muestras = line_interpolate_point(via, np.linspace(0, via.length, ceil(2 * via.length) + 1))
        if max(distance(plataforma, muestras)) > 2:
            raise ValueError("El acceso a Pravia se sale de la plataforma del IGN")


def empalmar(eje, via, esperado):
    junta = Point(via.coords[0])
    corte = eje.project(junta)
    if junta.distance(eje) > 1 or abs(eje.length - corte - esperado) > 2:
        raise ValueError("Revisar la unión con V68 en Pravia")
    return LineString([*substring(eje, 0, corte).coords[:-1], *via.coords])


def contrastar(archivo, seccion, estacion):
    a, b = itinerario(archivo)
    comprobar_ign(archivo, (a, b))
    parada = Point(a.coords[-1])
    if parada.distance(estacion) > 50:
        raise ValueError("Revisar la dependencia 05325 de Pravia")
    return {
        FERROL: empalmar(seccion(FERROL), a, 452),
        TRUBIA: empalmar(seccion(TRUBIA), b, 97),
    }, parada
