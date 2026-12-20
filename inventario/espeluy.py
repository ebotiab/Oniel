"""Cruce de Adif, IGN y OpenStreetMap en las tres agujas de Espelúy."""

from shapely import LineString, Point

from albacete import comprobar_ancho
from altsasu import operativa
from eje_atlantico import punto
from guadarrama import troncales
from orihuela import leer

DIRECTO = "044040010"
BASE = "044000080"
ESTACION = "044020010"
CODIGOS = {"A5030": 524201279, "A5031": 524201282, "A0300": 1554768144}


def ramal(archivo, numero, linea, origen, destino):
    datos = leer(archivo, f"osm-404-reg-{numero}")["elements"]
    (via,) = [x for x in datos if x["type"] == "way" and x["id"] == numero]
    t = via["tags"]
    if (t.get("railway"), t.get("ref"), t.get("service"), t.get("gauge"), t.get("voltage")) != (
        "rail",
        linea,
        None,
        "1668",
        "3000",
    ):
        raise ValueError(f"Vía, ancho o tensión distintos en Espelúy, vía {numero}")
    nodos = {n["id"]: punto(n) for n in datos if n["type"] == "node"}
    ids = via["nodes"]
    a, b = ids.index(CODIGOS[origen]), ids.index(CODIGOS[destino])
    serie = ids[a : b + 1] if a < b else ids[b : a + 1][::-1]
    return LineString([nodos[i] for i in serie])


def verificar(caminos):
    base, estacion, directo = caminos[BASE], caminos[ESTACION], caminos[DIRECTO]
    if not (
        base.coords[0] == directo.coords[0]
        and base.coords[-1] == estacion.coords[0]
        and estacion.coords[-1] == directo.coords[-1]
    ):
        raise ValueError("Las tres agujas de Espelúy deben coincidir")
    for lado in (base, estacion, directo):
        if not lado.is_simple or lado.length < 900:
            raise ValueError("Ramal incompleto o con retroceso en Espelúy")
    if any(
        a.intersection(b).length > 0
        for a, b in [(base, estacion), (base, directo), (estacion, directo)]
    ):
        raise ValueError("Solapamiento en el triángulo de Espelúy")


def contrastar(archivo, seccion):
    ancho = leer(archivo, "ign-404-espeluy-anchos")
    estado = leer(archivo, "ign-404-espeluy-estados")
    ids = [289, 373, 382, 472, 473, 239, 265, 22, 86]
    claves = [f"FFCC_TR23{i:010}" for i in ids]
    vias = troncales(archivo("ign-404-espeluy"), claves)
    for k in claves:
        operativa(estado[k], k)
        comprobar_ancho(ancho[k], k, 1668)
    ign = dict(zip(ids, vias, strict=True))
    for a, b in [(289, 373), (373, 382), (382, 472), (382, 473), (472, 239), (473, 239), (22, 86)]:
        if ign[a].coords[-1] != ign[b].coords[0]:
            raise ValueError(f"Discontinuidad en Espelúy entre {a} y {b}")
    cat = {BASE: ign[382], ESTACION: ign[265].reverse(), DIRECTO: ign[22]}
    real = {
        BASE: ramal(archivo, 261727964, "400", "A5030", "A5031"),
        ESTACION: ramal(archivo, 1232689474, "402", "A5031", "A0300"),
        DIRECTO: ramal(archivo, 142051723, "404", "A5030", "A0300"),
    }
    for conjunto in (cat, real):
        verificar(conjunto)
    # Se mantienen los metros publicados por Adif. Las agujas de OSM están
    # a unos 20 m de los extremos de la representación generalizada.
    for k, brazo in real.items():
        adif = seccion(k)
        if max(adif.hausdorff_distance(brazo), cat[k].hausdorff_distance(brazo)) > 25:
            raise ValueError(f"Revisar el trazado de {k} en Espelúy")
        if any(Point(adif.coords[i]).distance(Point(brazo.coords[i])) > 25 for i in (0, -1)):
            raise ValueError(f"Revisar las agujas de {k} en Espelúy")
    return real
