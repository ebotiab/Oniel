"""Dos vías de paso de la 910 y accesos al andén regional de Príncipe Pío."""

import gzip
import json

from shapely import LineString, Point
from shapely.ops import linemerge, substring

from albacete import comprobar_ancho
from altsasu import operativa
from guadarrama import troncales
from pertus import TO_GRID

CLAVE = "019100040"
LINEA = "enlace-principe-pio-pinar"
SALIDA = LINEA + ":madrid-principe-pio:aravaca"
ARCOS = (2767, 2923, 568, 1085, 169, 4060, 4061, 4063)


def union(partes):
    resultado = linemerge(partes)
    if not isinstance(resultado, LineString) or not resultado.is_simple:
        raise ValueError("Vías de Príncipe Pío sin continuidad")
    return resultado


def comprobar_vias(archivo):
    """En las vías con topera solo interesa el camino desde la parada a la aguja."""
    puntos = {}

    def tramo(numero, desde, hasta, andén=None):
        d = json.loads(gzip.decompress(archivo(f"osm-910-{numero}").read_bytes()))
        (w,) = [e for e in d["elements"] if e["type"] == "way"]
        t = w["tags"]
        if (
            w["id"] != numero
            or t.get("railway") != "rail"
            or t.get("gauge") != "1668"
            or t.get("service") != ("siding" if andén is not None else None)
            or (andén and t.get("railway:track_ref") != andén)
        ):
            raise ValueError(f"Vía o ancho por revisar en Príncipe Pío, {numero}")
        for e in d["elements"]:
            if e["type"] != "node":
                continue
            k = e["id"]
            xy = TO_GRID(e["lon"], e["lat"])
            if puntos.setdefault(k, xy) != xy:
                raise ValueError(f"Posiciones distintas para la aguja {k}")
            if k in (9727929638, 9727929637) and (
                e.get("tags", {}).get("railway") != "stop" or e["tags"].get("ref") != andén
            ):
                raise ValueError("Revisar el andén regional de Príncipe Pío")
        nodos = w["nodes"]
        if nodos.index(desde) > nodos.index(hasta):
            nodos = nodos[::-1]
        return LineString([puntos[i] for i in nodos[nodos.index(desde) : nodos.index(hasta) + 1]])

    uno = union(
        [
            tramo(1058216793, 9723720792, 9735845289),
            tramo(28998741, 9735845289, 26080643),
            tramo(1067764157, 26080643, 26080642),
            tramo(101623396, 26080642, 1688850506),
            tramo(1054029153, 1688850506, 1915008155),
            tramo(1132593955, 1915008155, 10560495406),
        ]
    )
    dos = union(
        [
            tramo(1054025308, 5489440063, 1173366765),
            tramo(156650824, 1173366765, 1493565879),
            tramo(741727698, 1493565879, 11380488059),
            tramo(1310921897, 11380488059, 26080639),
            tramo(1132593956, 26080639, 10560495407),
        ]
    )
    cuatro = union(
        [
            tramo(119181131, 9727929638, 1339844586, "4"),
            tramo(685948588, 1339844586, 1339844632, ""),
        ]
    )
    seis = union(
        [
            tramo(119181155, 9727929637, 1339844328, "6"),
            tramo(119181079, 1339844328, 1339844632, "7"),
        ]
    )
    comun = union(
        [
            tramo(119181079, 1339844632, 1339844418, "7"),
            tramo(136113074, 1339844418, 1339844769, ""),
        ]
    )
    hacia_uno = tramo(181048802, 1339844769, 1915008155, "")
    hacia_dos = tramo(136113074, 1339844769, 26080639, "")
    for andén in (cuatro, seis):
        for via, acceso, aguja in ((uno, hacia_uno, 1915008155), (dos, hacia_dos, 26080639)):
            llegada = union([andén, comun, acceso])
            if not 592 < llegada.length < 627 or via.distance(Point(puntos[aguja])) > 0.01:
                raise ValueError("Revisar el acceso de la 910 al andén regional")
            extremos = [via.project(Point(llegada.coords[k])) for k in (0, -1)]
            if llegada.hausdorff_distance(substring(via, *extremos)) > 28:
                raise ValueError("Los accesos al andén regional se separan de la 910")
    return uno, dos


def recortar(via, ini, fin):
    return substring(via, via.project(ini), via.project(fin))


def salida_pio(archivo, adif):
    """En la cabecera norte Adif sigue la vía 2. Oniel dibuja la vía 1."""
    ids = [f"FFCC_TR28{x:010}" for x in ARCOS]
    for nombre, validar in [
        ("estados", operativa),
        ("anchos", lambda fila, k: comprobar_ancho(fila, k, 1668)),
    ]:
        respuestas = json.loads(gzip.decompress(archivo("ign-910-" + nombre).read_bytes()))
        if set(respuestas) != set(ids):
            raise ValueError("Faltan consultas de la 910")
        for k in ids:
            validar(respuestas[k], k)
    a, b, c, d, e, f, g, h = troncales(archivo("ign-910-principe-pio"), ids)
    oeste, este = union([a, b, c, d, e]), union([f, g, h])
    t = Point(c.coords[-1])
    p = Point(adif.coords[0])
    q = Point(f.coords[0])
    uno, dos = comprobar_vias(archivo)
    lado = recortar(oeste, t, q)
    base = recortar(este, p, q)
    if (
        p.distance(este) > 0.5
        or q.distance(oeste) > 0.01
        or q.distance(adif) > 0.5
        or not 41 < t.distance(p) < 42
        or not 773 < lado.length < 775
        # Hasta el final del arco 4061 los ejes coinciden a menos de 2 m.
        # En el 4060 se juntan las vías y Adif pasa entre ambas.
        or g.hausdorff_distance(recortar(adif, p, Point(g.coords[-1]))) > 2
        or base.hausdorff_distance(recortar(adif, p, q)) > 4.1
        or base.hausdorff_distance(recortar(dos, p, q)) > 2
        or lado.hausdorff_distance(recortar(uno, t, q)) > 3
    ):
        raise ValueError("Revisar las dos vías principales de Príncipe Pío")
    return lado


def representada(tramo, ejes):
    """Solo aplicar la vía 1 a su propia traza y en la salida de la estación."""
    if tramo is None or ejes is None:
        return False
    inicio, fin = (Point(ejes.coords[k]) for k in (0, -1))
    a, b = tramo.project(inicio), tramo.project(fin)
    if not 106 < a < 109 or a >= b:
        return False
    parte = substring(tramo, a, b)
    return abs(parte.length - ejes.length) < 4 and parte.hausdorff_distance(ejes) < 3
