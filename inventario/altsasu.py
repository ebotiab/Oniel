"""La vía de la 712 entre las agujas de la 100 y la 710."""

import gzip
import json
from hashlib import sha256
from xml.etree import ElementTree

from shapely import LineString, Point
from shapely.ops import linemerge, substring

from albacete import comprobar_ancho
from guadarrama import troncales
from pertus import TO_GRID

CLAVE = "017120010"
LINEA = "enlace-altsasu-vitoria"
ENLACE = LINEA + ":bif-km-231-5:bif-altsasu"
OESTE = "vitoria-irun:araia:bif-altsasu"
ESTE = "pamplona-altsasu:altsasu-pueblo:bif-km-231-5"
# Dependencias B1120 y B8000, respectivamente. Hasta la aguja se recorre
# la misma plataforma. Cada catálogo la mide en la escala de su sección.
COMUNES = (
    ("011000370", CLAVE, False, 1499, 1940, 75, 76),
    ("017100010", CLAVE, True, 1446, 1940, 27, 26),
)
ARCOS = (435, 243, 482, 7, 573, 775, 607, 138, 457, 251, 28, 372)
VIA = (
    91904013,
    23360874,
    23487703,
    215377831,
    215377834,
    215377833,
    215377829,
    215377836,
    215377837,
    647901065,
)
B1120, B8000 = 254353875, 254353900
XLINK = "{http://www.w3.org/1999/xlink}href"


def leer_via(archivo, numero):
    parte = json.loads(gzip.decompress(archivo(f"osm-712-{numero}").read_bytes()))
    elementos = parte["elements"]
    (v,) = [t for t in elementos if t["type"] == "way"]
    tags = v["tags"]
    if (
        v["id"] != numero
        or tags.get("railway") != "rail"
        or tags.get("gauge") != "1668"
        or tags.get("service")
    ):
        raise ValueError(f"Vía de Altsasu no identificada: {numero}")
    nodos = {n["id"]: TO_GRID(n["lon"], n["lat"]) for n in elementos if n["type"] == "node"}
    ids = v["nodes"]
    return ids[0], ids[-1], LineString([nodos[i] for i in ids])


def operativa(fila, enlace):
    comprobar_estado(fila, enlace, "functional")


def comprobar_estado(fila, enlace, previsto):
    xml = fila["gml"].encode()
    if sha256(xml).hexdigest() != fila["sha256"]:
        raise ValueError("Ha cambiado la respuesta de estado del IGN")
    root = ElementTree.fromstring(xml)
    ident = "ESTA_FC" + enlace.removeprefix("FFCC_TR")
    estado = root.find(".//{*}currentStatus")
    elemento = root.find(".//{*}element")
    if (
        root.findtext(".//{*}localId") != ident
        or not fila["origen"].endswith("ID=TN_CONDITIONOFFACILITY_" + ident)
        or elemento is None
        or not elemento.get(XLINK, "").endswith("#TN-RA_RAILWAYLINK_" + enlace)
        or estado is None
        or not estado.get(XLINK, "").endswith("/" + previsto)
    ):
        raise ValueError(f"Revisar el estado de {enlace}, se esperaba {previsto}")


def tramo_comun(datos, seccion, punto):
    directa, rama, fin, largo, desvio, m, n = datos
    a, b = seccion(directa), seccion(rama)
    if fin:
        a, b = a.reverse(), b.reverse()
    if (
        max(a.distance(punto), b.distance(punto)) > 2
        or round(largo * a.project(punto) / a.length) != m
        or round(desvio * b.project(punto) / b.length) != n
        or substring(a, 0, a.project(punto)).hausdorff_distance(substring(b, 0, b.project(punto)))
        > 2
    ):
        raise ValueError(f"Revisar el tramo común de {directa} y {rama}")


def altsasu(archivo, seccion):
    estado = json.loads(gzip.decompress(archivo("ign-712-estados").read_bytes()))
    anchos = json.loads(gzip.decompress(archivo("ign-712-anchos").read_bytes()))
    ids = [f"FFCC_TR31{i:010d}" for i in (*ARCOS, 593, 54, 176, 406, 173, 230)]
    if set(estado) != set(anchos) or set(estado) != set(ids):
        raise ValueError("Faltan consultas de los accesos de Altsasu")
    for k in ids:
        comprobar_ancho(anchos[k], k, 1668)
        operativa(estado[k], k)
    arcos = troncales(archivo("ign-712-altsasu"), ids)
    eje = linemerge(arcos[: len(ARCOS)])
    if (
        not isinstance(eje, LineString)
        or not eje.is_simple
        or eje.hausdorff_distance(seccion(CLAVE)) > 3
    ):
        raise ValueError("El eje operativo del IGN no coincide con la 712")
    anterior = B8000
    partes = []
    for k in VIA:
        a, b, via = leer_via(archivo, k)
        if anterior != a:
            raise ValueError(f"Discontinuidad en el enlace de Altsasu en {k}")
        anterior = b
        partes.append(via)
    rama = linemerge(partes)
    if anterior != B1120 or not isinstance(rama, LineString) or not rama.is_simple:
        raise ValueError("La 712 no llega a la aguja de la 100")
    p, q = Point(rama.coords[-1]), Point(rama.coords[0])
    if (
        not 1891 < rama.length < 1892
        or rama.hausdorff_distance(substring(eje, eje.project(p), eje.project(q))) > 6
    ):
        raise ValueError("Revisar el recorrido entre ambas agujas de la 712")
    for k, nodo, punto in [
        (215377839, B1120, p),
        (548471079, B1120, p),
        (676395377, B8000, q),
        (1308754991, B8000, q),
    ]:
        a, b, linea = leer_via(archivo, k)
        if nodo not in (a, b) or Point(linea.coords[0 if nodo == a else -1]).distance(punto) > 0.01:
            raise ValueError(f"La vía {k} no llega a la aguja de Altsasu")
    a, b, via = leer_via(archivo, 554319169)
    cruz = leer_via(archivo, 548471079)
    if a != cruz[1] or Point(via.coords[0]).distance(Point(cruz[2].coords[-1])) > 0.01:
        raise ValueError("No hay continuidad hasta la llegada de Araia")
    for datos, punto in zip(COMUNES, (p, q), strict=True):
        tramo_comun(datos, seccion, punto)
    return rama


def extremos(tramos, original, eje):
    """Acotar el contraste a las dos partes contiguas realmente recorridas."""
    via = tramos.get(ENLACE)
    if via is None or original is None:
        return []
    if via.hausdorff_distance(original) > 0.1 or abs(via.length - original.length) > 0.1:
        return []
    comunes = []
    for nombre, final, inicio, limite, distancia in [(OESTE, -1, 0, 78, 4), (ESTE, 0, -1, 27, 1)]:
        llegada = tramos.get(nombre)
        if llegada is None:
            continue
        p = Point(eje.coords[inicio])
        q = Point(via.coords[final])
        if llegada.distance(p) > distancia or q.distance(Point(llegada.coords[-1])) > distancia:
            continue
        parte = substring(llegada, llegada.project(p), llegada.length)
        referencia = substring(eje, eje.project(p), eje.project(q))
        if abs(parte.length - limite) > 1 or parte.hausdorff_distance(referencia) > distancia:
            continue
        comunes.append((nombre, parte))
    return comunes
