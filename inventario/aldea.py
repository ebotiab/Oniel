"""Compara la sección de parada en L’Aldea con el encuentro de la 600 y la 620."""

from itertools import pairwise

from shapely import LineString, Point

from eje_atlantico import punto
from orihuela import leer
from pertus import gml_curve, xml

NODO = 2056581884
# Punto, arco del IGN, vía OSM y referencia del andén en el inventario de paradas.
PARADAS = {
    NODO: (632, 1586552350, "65402"),
    3972358578: (1890, 394226847, "3"),
    3972358576: (1893, 1586552368, "4"),
    13323993299: (1891, 96539741, "5"),
}
# Relación, parada y veces que aparece el tramo del andén. La línea 50
# vuelve sobre la misma vía para salir hacia Tortosa o València.
RUTAS = {
    1542805: (13323993299, 1),
    5913127: (13323993299, 1),
    16945412: (3972358578, 2),
    16945629: (3972358576, 2),
    2754418: (3972358576, 1),
    5913126: (3972358578, 1),
}
LLEGADA = "valencia-castello-tarragona:ulldecona-alcanar-la-senia:l-aldea-amposta-tortosa"
SALIDA = "valencia-castello-tarragona:l-aldea-amposta-tortosa:camarles-deltebre"
RAMAL = "tortosa-l-aldea:campredo:l-aldea-amposta-tortosa"


def original(archivo, numero, tipo):
    registros = leer(archivo, f"osm-aldea-{numero}")["elements"]
    (ficha,) = (r for r in registros if r["type"] == tipo and r["id"] == numero)
    return ficha, registros


def recorrido(numero, relacion):
    parada, pasos = RUTAS[numero]
    via = PARADAS[parada][1]
    nodos = [
        m["ref"]
        for m in relacion["members"]
        if m["type"] == "node" and m["role"] == "stop" and m["ref"] in PARADAS
    ]
    vias = [m["ref"] for m in relacion["members"] if m["type"] == "way"]
    if (
        nodos != [parada]
        or vias.count(via) != pasos
        or (pasos == 2 and (via, via) not in pairwise(vias))
    ):
        raise ValueError(f"Revisar el paso por L’Aldea de la relación {numero}")


def via(archivo, numero):
    ficha, registros = original(archivo, numero, "way")
    puntos = {n["id"]: punto(n) for n in registros if n["type"] == "node"}
    if ficha["tags"]["gauge"] != "1668" or ficha["tags"]["railway"] != "rail":
        raise ValueError(f"Revisar el ancho en L’Aldea, vía {numero}")
    return LineString([puntos[n] for n in ficha["nodes"]])


def referencia(archivo, secciones):
    zona, _ = original(archivo, 8053229, "relation")
    miembros = {m["ref"] for m in zona["members"] if m["type"] == "node"}
    if not miembros.issuperset(PARADAS):
        raise ValueError("Revisar el conjunto de paradas de L’Aldea")
    for numero in RUTAS:
        recorrido(numero, original(archivo, numero, "relation")[0])
    arcos = {
        n.findtext(".//{*}localId"): gml_curve(n)
        for n in xml(archivo("ign-aldea")).findall(".//{*}RailwayLink")
    }
    puntos = {}
    for nodo, (arco, tramo, ref) in PARADAS.items():
        ficha, _ = original(archivo, nodo, "node")
        p = punto(ficha)
        if ficha["tags"]["ref"] != ref or p.distance(arcos[f"FFCC_TR43{arco:010}"]) > 1:
            raise ValueError(f"Revisar la parada {ref} de L’Aldea en el IGN")
        if nodo != NODO and via(archivo, tramo).distance(p) > 0.05:
            raise ValueError(f"El punto se separa de la vía {ref}")
        puntos[nodo] = p
    # El eje de la doble vía es único en el mapa. Los puntos de andén han
    # de quedar a la misma altura aunque difieran lateralmente.
    a, b = (via(archivo, t) for t in (394226834, 1586552350))
    if not Point(a.coords[-1]).equals(Point(b.coords[0])):
        raise ValueError("La vía 2 de L’Aldea tiene una discontinuidad")
    eje = LineString([*a.coords, *list(b.coords)[1:]])
    estacion = puntos[NODO]
    posicion = eje.project(estacion)
    if (
        not 1 < posicion < eje.length - 1
        or eje.distance(estacion) > 4
        or any(abs(eje.project(p) - posicion) > 1 or eje.distance(p) > 20 for p in puntos.values())
    ):
        raise ValueError("Revisar la sección de parada de L’Aldea")
    if len(secciones) != 3 or any(
        min(Point(traza.coords[i]).distance(estacion) for i in [0, -1]) > 14 for traza in secciones
    ):
        raise ValueError("Revisar los extremos de la 600 y la 620 en L’Aldea")
    return eje.interpolate(posicion)


def contraste(centro, tramos):
    puntos = [
        Point(tramos[LLEGADA].coords[-1]),
        Point(tramos[SALIDA].coords[0]),
        Point(tramos[RAMAL].coords[-1]),
    ]
    salto = max(a.distance(b) for a in puntos for b in puntos)
    radio = max(centro.distance(p) for p in puntos)
    return {
        "salto_m": round(salto, 3),
        "distancia_eje_m": round(radio, 3),
        "continuo": salto == 0 and radio < 0.5,
    }
