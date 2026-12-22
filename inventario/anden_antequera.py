"""Extremo regional de la estación 02030. La 036 tiene otros andenes."""

from shapely import LineString, Point

from eje_atlantico import punto
from orihuela import leer
from pertus import gml_curve, xml

SECCION = "044680020"
LINEA = "antequera-av-las-maravillas"
ACCESO = f"{LINEA}:bif-la-veronica:antequera-av"
PARADA = 13926894318


def contrastar(archivo, seccion):
    def elementos(relacion):
        return {
            (e["type"], e["id"]): e for e in leer(archivo, f"osm-antequera-{relacion}")["elements"]
        }

    estacion = elementos(20332963)
    area = estacion["relation", 20332963]
    nodo = estacion["node", PARADA]
    if (
        area["tags"]["ref"] != "02030"
        or area["tags"]["public_transport"] != "stop_area"
        or not any(m["ref"] == PARADA and m["type"] == "node" for m in area["members"])
        or nodo["tags"]["public_transport"] != "stop_position"
        or nodo["tags"]["local_ref"] != "11"
    ):
        raise ValueError("Revisar el andén regional de Antequera AV")

    acceso = elementos(20962535)
    linea = acceso["relation", 20962535]
    via = acceso["way", 958176877]
    ids = via["nodes"]
    if (
        linea["tags"]["ref"] != "468"
        or linea["members"][-1]["ref"] != via["id"]
        or via["tags"]["gauge"] != "1668"
        or via["tags"]["railway:track_ref"] != "11"
        or ids[-2] != PARADA
        or acceso["node", ids[-1]]["tags"]["railway"] != "buffer_stop"
        or punto(acceso["node", PARADA]) != punto(nodo)
    ):
        raise ValueError("Comprobar el final de la 468 antes de la topera")
    eje = LineString([punto(acceso["node", n]) for n in ids])
    anden = punto(nodo)
    centro = punto(estacion["node", 11135074555])
    if not (
        84 < eje.project(anden) - eje.project(centro) < 86
        and 61 < eje.length - eje.project(anden) < 63
    ):
        raise ValueError("Revisar el extremo de la vía 11 de Antequera")
    arcos = xml(archivo("ign-antequera-andenes")).findall(".//{*}RailwayLink")
    (haz,) = [gml_curve(x) for x in arcos if x.findtext(".//{*}localId") == "FFCC_TR290000001131"]
    # El IGN sirve de contraste del haz, no para asignar el número de vía.
    if (
        haz.distance(anden) > 15
        or seccion.distance(anden) > 10
        or Point(seccion.coords[-1]).distance(anden) > 30
    ):
        raise ValueError("Revisar los extremos de la 468 en Adif V68 y el IGN")
    return anden


def comprobar_extremo(anden, segmentos):
    pieza = segmentos.get(ACCESO)
    if pieza is None or Point(pieza.coords[-1]).distance(anden) > 1:
        raise ValueError("La 468 debe terminar en el andén de ancho ibérico de Antequera AV")
