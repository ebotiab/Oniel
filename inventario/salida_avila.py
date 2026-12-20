"""Una salida compartida en Ávila y una llegada compartida en Salamanca."""

import gzip
import json

from shapely import LineString, Point
from shapely.ops import substring

from albacete import comprobar_ancho
from altsasu import operativa
from guadarrama import troncales
from pertus import TO_GRID
from principe_pio import union
from travesia_madrid import desvio, ramal

LLEGADA, NORTE = "011000100", "011000110"
AVILA, ALAMEDILLA = "011220010", "011200040"
LINEA = "avila-salamanca"
TRONCO = "madrid-avila-valladolid"
COMUN = TRONCO + ":avila:bif-avila-salamanca"
ESCAPE = LINEA + ":bif-avila-salamanca:salida-avila-penaranda"
RAMA = LINEA + ":salida-avila-penaranda:cardenosa-de-avila"
DESVIO = LINEA + ":desvio-acceso-salamanca:bif-acceso-salamanca"
ACCESO = LINEA + ":bif-acceso-salamanca:salamanca"
FINAL = LINEA + ":salamanca:salamanca-la-alamedilla"
MEDINA = "medina-del-campo-salamanca:moriscos:bif-acceso-salamanca"


def intervalo_100(inicio, fin):
    """Proyectar la parte compartida de la 122 a la escala de la 100.

    Los límites de la estación no coinciden. Hay 44 m anteriores al punto
    10400 y 494 m desde él a la aguja de Cardeñosa, 486 m en la 100.
    """
    if not 0 <= inicio < fin <= 36100:
        raise ValueError("Intervalo fuera de la primera sección de la 122")
    if inicio < 44:
        yield LLEGADA, 22784 + inicio, 22784 + min(fin, 44)
    if inicio < 538 and fin > 44:
        a = round((max(inicio, 44) - 44) * 486 / 494)
        b = round((min(fin, 538) - 44) * 486 / 494)
        if b > a:
            yield NORTE, a, b
    if fin > 538:
        yield AVILA, max(inicio, 538), fin


def ign(archivo, zona, provincia, numeros):
    prefijo = "ign-122-" + zona
    claves = [f"FFCC_TR{provincia}{n:010}" for n in numeros]
    arcos = troncales(archivo(prefijo), claves)
    for nombre, revisar in [
        ("estados", operativa),
        ("anchos", lambda fila, k: comprobar_ancho(fila, k, 1668)),
    ]:
        filas = json.loads(gzip.decompress(archivo(prefijo + "-" + nombre).read_bytes()))
        if set(filas) != set(claves):
            raise ValueError(f"Revisar los {nombre} de {prefijo}")
        for k in claves:
            revisar(filas[k], k)
    return dict(zip(numeros, arcos, strict=True))


def via(archivo, n):
    bruto = json.loads(gzip.decompress(archivo(f"osm-122-reg-{n}").read_bytes()))
    (w,) = [p for p in bruto["elements"] if p["type"] == "way"]
    tags = w["tags"]
    servicio = "crossover" if n in (400877193, 400830393) else None
    if (
        w["id"] != n
        or tags.get("railway") != "rail"
        or tags.get("gauge") != "1668"
        or tags.get("service") != servicio
    ):
        raise ValueError(f"Revisar la vía {n} de Ávila o Salamanca")
    nodos = {p["id"]: p for p in bruto["elements"] if p["type"] == "node"}
    if n == 23564572 and (
        tags.get("ref") != "122"
        or w["nodes"][0] != 2055712107
        or nodos[2055712107]["tags"].get("railway") != "switch"
    ):
        raise ValueError("Aguja de salida hacia Peñaranda")
    return LineString([TO_GRID(nodos[i]["lon"], nodos[i]["lat"]) for i in w["nodes"]])


def avila(archivo, seccion):
    entrada = seccion(LLEGADA)
    directa = seccion(NORTE)
    salida = seccion(AVILA)
    arcos = ign(archivo, "avi", 5, (383, 245, 37, 372, 64, 50))
    cien = ramal(arcos, 383, 245, 37)
    penaranda = ramal(arcos, 372, 64, 50)
    osm = {
        n: via(archivo, n)
        for n in (195074098, 195074104, 299011171, 400877193, 400877194, 1181174205, 23564572)
    }
    rama = ramal(osm, -195074104, 400877193, 400877194, 23564572)
    recta = ramal(osm, 195074098, 400877194, 1181174205)
    otra = ramal(osm, -195074104, -299011171)
    aguja = Point(osm[23564572].coords[0])
    if (
        entrada.coords[-1] != directa.coords[0]
        or desvio(cien, directa) > 1
        or desvio(penaranda, salida) > 2
        or desvio(rama, salida) > 7
        or desvio(recta, directa) > 2
        or desvio(otra, directa) > 5
        or desvio(substring(salida, 0, 538), union([entrada, directa])) > 2.3
        or max(directa.distance(aguja), salida.distance(aguja)) > 3
        or round(entrada.project(Point(salida.coords[0])) * 22828 / entrada.length) != 22784
        or round(salida.project(Point(directa.coords[0])) * 36100 / salida.length) != 44
        or round(salida.project(aguja) * 36100 / salida.length) != 538
        or round(directa.project(aguja) * 50345 / directa.length) != 486
    ):
        raise ValueError("Revisar los límites compartidos de las líneas 100 y 122 en Ávila")
    return rama


def salamanca(archivo, seccion):
    numeros = (699, 106, 304, 79, 145, 709, 325, 169, 329)
    arcos = ign(archivo, "sal", 37, numeros)
    final = ramal(arcos, *numeros[1:])
    tramo = seccion(ALAMEDILLA)
    via_unica = (
        1513727190,
        463078624,
        400830385,
        400830386,
        23511251,
        400830384,
        46951240,
        47091988,
        39706653,
        39706654,
    )
    osm = {
        n: via(archivo, n)
        for n in (*via_unica, 42998322, 400830393, 463078623, 648242614, 400830396)
    }
    salida = ramal(osm, *via_unica)
    if (
        arcos[699].coords[-1] != final.coords[0]
        or desvio(final, tramo) > 0.7
        or desvio(tramo, salida) > 1.2
        or osm[42998322].coords[-1] != salida.coords[0]
        or osm[400830393].coords[-1] != salida.coords[0]
        or osm[400830393].coords[0] != osm[463078623].coords[-1]
        or osm[648242614].coords[0] != osm[463078623].coords[-1]
        or osm[400830396].coords[0] != osm[23511251].coords[-1]
        or not 87 < osm[400830393].length < 88
    ):
        raise ValueError("Separar la llegada de Peñaranda de la de Medina en Salamanca")
    return salida
