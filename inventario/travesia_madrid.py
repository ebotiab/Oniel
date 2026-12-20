"""Pasillo Verde y Recoletos. Referencias de las dos vías y sus puntos de paso."""

import gzip
import json

from shapely import LineString, Point

from albacete import comprobar_ancho
from altsasu import operativa
from guadarrama import troncales
from pertus import TO_GRID
from principe_pio import comprobar_vias, recortar, union

PIO, DELICIAS, ATOCHA, RECOLETOS = "019100030", "019100016", "019100006", "039000010"
PASILLO = "enlace-pasillo-verde"
TUNEL = "enlace-atocha-chamartin"
PIRAMIDES = PASILLO + ":madrid-principe-pio:paso-piramides"
LLEGADA = PASILLO + ":bif-santa-catalina-pasillo-verde:madrid-puerta-de-atocha"
SALIDA = TUNEL + ":madrid-puerta-de-atocha:madrid-recoletos"
CHAMARTIN = TUNEL + ":madrid-nuevos-ministerios:madrid-chamartin"
ZONAS = {
    "sur": (2923, 2767, 4029, 4063, 5404, 1623),
    "ato": (190, 178, 2140, 1169, 1813, 1180, 1214, 1750, 2143, 1013, 2428, 2089),
    "rec": (1947, 3273),
    "cha": (1959, 1317, 928, 722, 3598, 3597, 2700, 114),
}


def ejes_ign(archivo):
    arcos = {}
    for zona, numeros in ZONAS.items():
        ids = [f"FFCC_TR28{n:010}" for n in numeros]
        ejes = troncales(archivo("ign-900-" + zona), ids)
        arcos.update(zip(numeros, ejes, strict=True))
    for nombre, revisar, otros in [
        ("estados", operativa, set()),
        ("anchos", lambda fila, k: comprobar_ancho(fila, k, 1668), {114}),
    ]:
        filas = json.loads(gzip.decompress(archivo("ign-900-reg-" + nombre).read_bytes()))
        # 2923 y 4063 ya están contrastados en la cabecera norte de la 910.
        ids = {f"FFCC_TR28{n:010}" for n in set(arcos) - {2923, 4063} - otros}
        if set(filas) != ids:
            raise ValueError(f"Cobertura de {nombre} del IGN en Madrid")
        for k in ids:
            revisar(filas[k], k)
    return arcos


def ramal(arcos, *ids):
    coords = []
    for n in ids:
        puntos = arcos[abs(n)].coords[:: 1 if n > 0 else -1]
        if coords and coords[-1] != puntos[0]:
            raise ValueError(f"Arco discontinuo en Madrid, {n}")
        coords.extend(puntos[1:] if coords else puntos)
    eje = LineString(coords)
    if not eje.is_simple:
        raise ValueError("Revisar el sentido de la vía en Madrid")
    return eje


def via(archivo, n):
    partes = json.loads(gzip.decompress(archivo(f"osm-900-reg-{n}").read_bytes()))["elements"]
    (w,) = [p for p in partes if p["type"] == "way"]
    t = w["tags"]
    if w["id"] != n or t.get("railway") != "rail" or t.get("gauge") != "1668" or t.get("service"):
        raise ValueError(f"Revisar el ancho o uso de la vía {n}")
    puntos = {p["id"]: TO_GRID(p["lon"], p["lat"]) for p in partes if p["type"] == "node"}
    return LineString([puntos[k] for k in w["nodes"]])


def desvio(tramo, eje):
    zona = recortar(eje, Point(tramo.coords[0]), Point(tramo.coords[-1]))
    return tramo.hausdorff_distance(zona)


def travesia(archivo, seccion):
    arcos = ejes_ign(archivo)
    pio = ramal(arcos, 2923, 2767, -5404)
    central = ramal(arcos, -1623, -190, -178)
    llegada = ramal(arcos, -2140, -1169, -1813, -1180, 1214, 1750, 2143, 1013, 2428)
    tunel = ramal(arcos, -1947, -3273, -1959, -1317, -928, -722, -3598, -3597, -2700, 114)
    if pio.coords[-1] != central.coords[0] or central.coords[-1] != llegada.coords[0]:
        raise ValueError("Revisar el empalme en Pirámides o en la bifurcación de Santa Catalina")
    uno, dos = comprobar_vias(archivo)
    este = ramal(arcos, 4029, 4063)
    if (
        not 41 < Point(pio.coords[0]).distance(Point(seccion(PIO).coords[-1])) < 42
        or desvio(arcos[2923], uno) > 3
        or desvio(arcos[4063], dos) > 3
        or desvio(este, seccion(PIO)) > 12
        or desvio(arcos[5404], seccion(PIO)) > 30
        or desvio(central, seccion(DELICIAS)) > 10
    ):
        raise ValueError("Revisar la doble vía entre Príncipe Pío y Delicias")
    contrario = via(archivo, 192560806)
    acceso = union(
        [
            via(archivo, n)
            for n in (
                192684984,
                100118029,
                1132595606,
                550876355,
                1387655365,
                99696175,
                1070059771,
                1037434516,
            )
        ]
    )
    llegada_osm = recortar(acceso, Point(arcos[1214].coords[0]), Point(llegada.coords[-1]))
    if (
        desvio(contrario, seccion(ATOCHA)) > 4
        or desvio(arcos[2089], seccion(ATOCHA)) > 4
        or not 80 < desvio(contrario, llegada) < 84
        or desvio(llegada_osm, llegada) > 8
        or not 99 < llegada.hausdorff_distance(seccion(ATOCHA)) < 101
        or not 28 < Point(llegada.coords[-1]).distance(Point(tunel.coords[0])) < 29
        or not 26 < Point(tunel.coords[0]).distance(acceso) < 27
    ):
        raise ValueError("Separar la vía de llegada a Atocha de la vía de salida")
    # El registro de ancho no devuelve el arco 114. La vía 8 de OSM lo cubre
    # de extremo a extremo y se comprueba por separado la 10 que llega de Atocha.
    ocho = union([via(archivo, n) for n in (339139403, 1387655360, 361572974)])
    diez = union([via(archivo, n) for n in (741727709, 741727700, 1132590446)])
    if (
        desvio(arcos[114], ocho) > 4
        or desvio(arcos[114], seccion(RECOLETOS)) > 0.5
        or desvio(arcos[114], diez) > 23
        or Point(tunel.coords[-1]).distance(Point(seccion(RECOLETOS).coords[-1])) > 0.2
    ):
        raise ValueError("Revisar los andenes de ancho ibérico de Chamartín")
    return {PIO: pio, DELICIAS: central, ATOCHA: llegada, RECOLETOS: tunel}
