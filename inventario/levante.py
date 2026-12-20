"""Contraste de la 040 por el IGN desde Chamartín al este de Tarancón."""

import gzip
import json

from shapely import LineString, Point
from shapely.ops import linemerge, substring

from albacete import comprobar_ancho
from guadarrama import troncales

LINEA = "lav-madrid-valencia"
CHAMARTIN = "130400015"
TORREJON = "130400035"
TARANCON = "130400070"
TRAMOS = {
    TORREJON: LINEA + ":paso-bajo-atocha:bif-torrejon-de-velasco",
    TARANCON: LINEA + ":tarancon-av:horcajada",
}


def seguir(arcos, via, longitud, limite):
    """Una secuencia troncal sin saltos ni cambios de vía entre extremos."""
    eje = linemerge(arcos)
    if not isinstance(eje, LineString) or not eje.is_simple or abs(eje.length - longitud) > 1:
        raise ValueError("Revisar la continuidad de las vías de Levante")
    if via.project(Point(eje.coords[0])) > via.project(Point(eje.coords[-1])):
        eje = eje.reverse()
    inicio, fin = Point(eje.coords[0]), Point(eje.coords[-1])
    if max(via.distance(inicio), via.distance(fin)) > limite:
        raise ValueError("Los extremos del IGN no coinciden con la 040")
    return eje


def levante(archivo, seccion):
    with gzip.open(archivo("ign-040-anchos")) as f:
        anchos = json.load(f)
    usados = set()

    def vias(zona, numeros):
        provincia = "16" if zona.startswith("tarancon") else "28"
        ids = ["FFCC_TR" + provincia + f"{n:010}" for n in numeros]
        for enlace in ids:
            comprobar_ancho(anchos[enlace], enlace, 1435)
            usados.add(enlace)
        return troncales(archivo("ign-040-" + zona), ids)

    # El origen de V68 cae en el andén, al norte de la parada de la vía 18.
    madrid = seccion(CHAMARTIN)
    anden = seguir(vias("chamartin", [1777, 3245]), madrid, 316, 15)
    if anden.distance(Point(madrid.coords[0])) > 15:
        raise ValueError("Revisar la cabecera de Chamartín")
    # Las vías se abren al salvar la 010. V68 sigue la de poniente.
    sur = seccion(TORREJON)
    oeste = seguir(vias("torrejon", [4342, 4355, 4356, 4353, 4354]), sur, 2281.9, 4)
    este = seguir(vias("torrejon", [4341, 3306, 3307, 3343, 3342, 3341, 3340]), sur, 2647.1, 17)
    inicio, fin = (sur.project(Point(oeste.coords[i])) for i in (0, -1))
    if oeste.hausdorff_distance(substring(sur, inicio, fin)) > 4:
        raise ValueError("El eje de Adif ya no sigue la vía oeste de Torrejón")
    # Se piden las uniones completas en las dos ventanas que las comparten.
    a = vias("tarancon1", [633, 134, 631, 632, 271, 105, 630])
    b = vias("tarancon2", [630, 629, 628])
    c = vias("tarancon3", [628, 249, 626])
    if a[-1] != b[0] or b[-1] != c[0] or usados != anchos.keys():
        raise ValueError("Revisar los enlaces y anchos del IGN en la 040")
    cuenca = seguir(a + b[1:] + c[1:], seccion(TARANCON), 8478.4, 19)
    return {CHAMARTIN: anden, TORREJON: este, TARANCON: cuenca}
