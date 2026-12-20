"""Una sola medida para la entrada común a Miranda y la salida de viajeros hacia Bilbao."""

from hashlib import sha256
from itertools import pairwise
from xml.etree import ElementTree

from shapely import LineString, Point
from shapely.ops import linemerge, substring

from albacete import comprobar_ancho
from altsasu import XLINK, operativa
from eje_atlantico import punto
from guadarrama import troncales
from orihuela import leer
from pertus import gml_curve, xml

TRONCO = "011000310"
ENTRADA = "017000110"
SALIDA = "017000120"
AGUJA = "aguja-haro-miranda"
PUENTE = (647047853, 647516811, 648516379, 202809775, 648516380, 116315771, 116315774)
SIN_ANCHO = "FFCC_TR90000001197"


def via(archivo, numero):
    elementos = leer(archivo, f"osm-700-reg-{numero}")["elements"]
    (v,) = [x for x in elementos if x["type"] == "way" and x["id"] == numero]
    t = v["tags"]
    if (t.get("railway"), t.get("ref"), t.get("service"), t.get("gauge")) != (
        "rail",
        "700",
        None,
        "1668",
    ):
        raise ValueError(f"Revisar la vía {numero} de la línea 700")
    nodos = {x["id"]: x for x in elementos if x["type"] == "node"}
    if numero == 469939539:
        parada = nodos[4641951442]["tags"]
        if (
            v["nodes"][0] != 4641951442
            or parada.get("public_transport") != "stop_position"
            or parada.get("train") != "yes"
        ):
            raise ValueError("Revisar el final de la vía de Bilbao-Abando")
    if numero == 40388339 and t.get("tunnel") != "yes":
        raise ValueError("Revisar el túnel de El Cortijo")
    return LineString([punto(nodos[n]) for n in v["nodes"]])


def sin_ancho(fila):
    # El conector entre los ejes virtuales es un enlace de vía física.
    # El IGN da el estado pero deja el ancho nominal sin rellenar.
    data = fila["gml"].encode()
    root = ElementTree.fromstring(data)
    mm = root.find(".//{*}nominalGauge")
    ident = "ANCH_FC90000001197"
    if (
        sha256(data).hexdigest() != fila["sha256"]
        or root.findtext(".//{*}localId") != ident
        or not fila["origen"].endswith("ID=TN-RA_NOMINALTRACKGAUGE_" + ident)
        or not root.find(".//{*}element").get(XLINK, "").endswith("#TN-RA_RAILWAYLINK_" + SIN_ANCHO)
        or mm is None
        or mm.text
        or mm.get("nilReason") != "unknown"
    ):
        raise ValueError("Revisar el ancho ausente en la salida de Miranda")


def coser(arcos):
    if any(a.coords[-1] != b.coords[0] for a, b in pairwise(arcos)):
        raise ValueError("Trazado de Miranda discontinuo")
    curva = linemerge(arcos)
    if (
        not isinstance(curva, LineString)
        or not curva.is_simple
        or curva.coords[0] != arcos[0].coords[0]
    ):
        raise ValueError("Retroceso en la salida hacia Bilbao")
    return curva


def parte(via, tramo):
    a, b = (via.project(Point(tramo.coords[i])) for i in [0, -1])
    if a >= b:
        raise ValueError("Cambió el sentido de la línea 700")
    return substring(via, a, b)


def contrastar(archivo, seccion):
    ancho = leer(archivo, "ign-700-anchos")
    estado = leer(archivo, "ign-700-estados")
    codigos = [980, 586, 341, 680, 1198, 409, 398]
    claves = [f"FFCC_TR90{n:09}" for n in codigos]
    c = "FFCC_TR260000000309"
    b = "FFCC_TR480000001006"
    for k in [*claves, c, b, SIN_ANCHO]:
        operativa(estado[k], k)
        if k == SIN_ANCHO:
            sin_ancho(ancho[k])
        else:
            comprobar_ancho(ancho[k], k, 1668)
    f = archivo("ign-700-miranda")
    aguja, entrada, anden, salida, antes, puente, despues = troncales(f, claves)
    (conector,) = [
        x
        for x in xml(f).findall(".//{*}RailwayLink")
        if x.findtext(".//{*}localId") == SIN_ANCHO and x.findtext(".//{*}fictitious") == "false"
    ]
    rama = coser([salida, gml_curve(conector), antes, puente, despues])
    referencia = linemerge([via(archivo, n) for n in PUENTE])
    if not isinstance(referencia, LineString) or not referencia.is_simple:
        raise ValueError("Revisar la continuidad de las vías de viajeros hacia Bilbao")
    if rama.hausdorff_distance(referencia) > 17:
        raise ValueError("El cruce del Bayas no coincide con la ruta de pasajeros de la 700")
    (tunel,) = troncales(archivo("ign-700-cortijo"), [c])
    (final,) = troncales(archivo("ign-700-abando"), [b])
    osm = via(archivo, 40388339)
    parada = Point(via(archivo, 469939539).coords[0])
    if (
        not 1002 < tunel.length < 1005
        or tunel.hausdorff_distance(parte(seccion("017000080"), tunel)) > 1
        or any(Point(tunel.coords[i]).distance(Point(osm.coords[i])) > 8 for i in [0, -1])
    ):
        raise ValueError("Revisar las dos bocas de El Cortijo y la curva del IGN")
    if (
        final.hausdorff_distance(parte(seccion("017000180"), final)) > 1
        or Point(final.coords[-1]).distance(parada) > 15
    ):
        raise ValueError("La vía no acaba en el andén de Bilbao-Abando")
    return delimitar(seccion, aguja, coser([entrada, anden]), rama)


def delimitar(seccion, aguja, comun, rama):
    tronco = seccion(TRONCO)
    estacion = Point(tronco.coords[-1])
    cambio = Point(aguja.coords[-1])
    entrada = seccion(ENTRADA)
    salida = seccion(SALIDA)
    llegada = substring(entrada, 0, entrada.project(cambio))
    if (
        llegada.hausdorff_distance(aguja) > 1
        or tronco.distance(cambio) > 3
        or comun.hausdorff_distance(substring(tronco, tronco.project(cambio), tronco.length)) > 3
    ):
        raise ValueError("La aguja de Haro ya no enlaza con la 100 en Miranda")
    # El origen de los dos recorridos se mide a la altura de 11200 en la
    # 100. Entre grupos de andenes no se inventa una vía transversal.
    sur = substring(rama, rama.project(estacion), rama.length)
    salida_comun = Point(sur.coords[-1])
    hasta = salida.project(salida_comun)
    if (
        not 1839 < sur.length < 1842
        or salida.distance(salida_comun) > 0.1
        or not 1449 < hasta < 1452
    ):
        raise ValueError("Revisar la salida sur de Miranda y su encuentro con V68")
    tramo = substring(salida, hasta, salida.length)
    via_bilbao = LineString([*sur.coords, *list(tramo.coords)[1:]])
    if not via_bilbao.is_simple or abs(via_bilbao.length - tramo.length - sur.length) > 0.1:
        raise ValueError("Discontinuidad en el enlace con la 700 hacia Orduña")
    return {ENTRADA: llegada, SALIDA: via_bilbao}, cambio, round(sur.length - hasta)
