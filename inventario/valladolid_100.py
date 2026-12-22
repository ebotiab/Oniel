"""Paso de la línea 100 por el andén de ancho ibérico de Valladolid."""

from math import ceil

import numpy as np
from shapely import LineString, Point, distance, line_interpolate_point, union_all
from shapely.ops import substring

from eje_atlantico import punto
from orihuela import leer
from pertus import gml_curve, xml

NODO = 5989227950
VIAS = (1284411034, 1284411035)
REGIONALES = (10492086, 14348661, 14348662)
LLEGADA = "madrid-avila-valladolid:viana:valladolid-campo-grande"
SALIDA = "valladolid-burgos:valladolid-campo-grande:valladolid-universidad"


def enlace(datos, numero):
    (ficha,) = [e for e in datos if e["type"] == "relation" and e["id"] == numero]
    tramos = [e["ref"] for e in ficha["members"] if e["type"] == "way"]
    paradas = [e["ref"] for e in ficha["members"] if e["type"] == "node" and e["role"] == "stop"]
    if paradas.count(NODO) != 1 or any(tramos.count(v) != 1 for v in VIAS):
        raise ValueError(f"Revisar el paso del regional {numero} por Campo Grande")
    if tramos.index(VIAS[0]) + 1 != tramos.index(VIAS[1]):
        raise ValueError(f"Revisar el orden de las vías en Campo Grande para {numero}")


def original(archivo):
    def elementos(n):
        return leer(archivo, f"osm-100-valladolid-{n}")["elements"]

    for r in REGIONALES:
        enlace(elementos(r), r)
    partes = []
    nodos = {}
    for via in VIAS:
        datos = elementos(via)
        (w,) = [e for e in datos if e["type"] == "way" and e["id"] == via]
        tags = w["tags"]
        if tags.get("railway") != "rail" or tags.get("gauge") != "1668" or tags.get("service"):
            raise ValueError(f"Comprobar el ancho y la función de la vía {via}")
        for e in datos:
            if e["type"] == "node" and nodos.setdefault(e["id"], e) != e:
                raise ValueError("Dos posiciones distintas para el mismo nodo")
        partes.append(w["nodes"])
    a, b = partes
    if a[-1] != b[0] or nodos[NODO]["tags"].get("public_transport") != "stop_position":
        raise ValueError("Revisar el punto de parada y la unión de las vías de Valladolid")
    cadena = a[a.index(NODO) : -1] + b[: b.index(7118083249) + 1]
    return LineString([punto(nodos[n]) for n in cadena])


def cota(trazado, referencia):
    puntos = line_interpolate_point(
        trazado, np.linspace(0, trazado.length, ceil(2 * trazado.length) + 1)
    )
    # La distancia a la red no puede crecer más que la separación hasta la
    # muestra más próxima. Añadir la mitad del paso acota también los huecos.
    return float(max(distance(puntos, referencia))) + 0.25


def comprobar(archivo, adif):
    # La misma descarga del IGN que permite localizar la 080 contiene
    # también las vías ibéricas, en arcos diferentes.
    claves = {f"FFCC_TR47{n:010}" for n in (447, 403, 807)}
    arcos = {
        x.findtext(".//{*}localId"): gml_curve(x)
        for x in xml(archivo("ign-080-valladolid")).findall(".//{*}RailwayLink")
        if x.findtext(".//{*}localId") in claves
    }
    if arcos.keys() != claves:
        raise ValueError("Revisar la traza de la 100 en el IGN")
    via = original(archivo)
    tope = cota(via, union_all(list(arcos.values())))
    if tope > 1.2:
        raise ValueError("La vía se aleja del trazado del IGN")
    fin = Point(via.coords[-1])
    if not 365 < adif.project(fin) < 366 or adif.distance(fin) > 1.1 or cota(via, adif) > 11:
        raise ValueError("Revisar el empalme con el tramo 011000165 de Adif")
    return via, tope


def comparar(via, llegada, salida):
    parada = Point(via.coords[0])
    a, b = Point(llegada.coords[-1]), Point(salida.coords[0])
    # Comprobar el trazado completo en ambas direcciones para detectar atajos.
    final = salida.project(Point(via.coords[-1]))
    if final < 1:
        raise ValueError("No se reconoce la salida hacia Valladolid-Universidad")
    comienzo = substring(salida, 0, final)
    error = max(cota(via, comienzo), cota(comienzo, via))
    return {
        "salto_m": round(a.distance(b), 3),
        "cota_m": round(error, 3),
        "continuo": a.equals(b) and a.distance(parada) < 0.1 and error < 0.5,
    }
