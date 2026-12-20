"""Extremos de la 052 y la 282 en Plasencia de Jalón, en ambos anchos."""

from shapely import LineString, Point
from shapely.ops import substring

from albacete import comprobar_ancho
from altsasu import operativa
from eje_atlantico import punto
from guadarrama import troncales
from orihuela import leer

ESTANDAR = "120520010"
IBERICA = "022820010"
CALATAYUD, ZARAGOZA = "120500070", "120500080"
RICLA, GRISEN = "022000210", "022000220"
ENLACE = "enlace-cambiador-plasencia-de-jalon"
BIF = "bif-plasencia-de-jalon"
AGUJA = "aguja-plasencia-de-jalon"


def cadena(*partes):
    coords = []
    for via in partes:
        if coords and coords[-1] != via.coords[0]:
            raise ValueError("Discontinuidad en el cambiador de Plasencia")
        coords.extend(via.coords[bool(coords) :])
    resultado = LineString(coords)
    if not resultado.is_simple:
        raise ValueError("Vuelta atrás en el Jalón")
    return resultado


def infraestructura(archivo):
    anchos = leer(archivo, "ign-052-plasencia-anchos")
    estados = leer(archivo, "ign-052-plasencia-estados")
    arcos = {}
    for linea, indices in (("052", [647, 2513, 228, 69]), ("282", [1105, 2264, 2266, 2287, 886])):
        claves = [f"FFCC_TR50{n:010}" for n in indices]
        tramos = troncales(archivo(f"ign-{linea}-plasencia"), claves)
        for n, k, arco in zip(indices, claves, tramos, strict=True):
            operativa(estados[k], k)
            comprobar_ancho(anchos[k], k, 1668 if n in (69, 2266, 2287, 886) else 1435)
            arcos[n] = arco
    return arcos


def tramo(archivo, id_via, origen, destino, ancho, *, escape=False):
    items = leer(archivo, f"osm-052-reg-{id_via}")["elements"]
    (via,) = [item for item in items if item["type"] == "way" and item["id"] == id_via]
    t = via["tags"]
    if (
        t.get("railway"),
        t.get("service"),
        t.get("gauge"),
        t.get("electrified"),
        t.get("voltage"),
        t.get("frequency"),
    ) != (
        "rail",
        "siding" if escape else None,
        str(ancho),
        "contact_line",
        "25000" if ancho == 1435 else "3000",
        "50" if ancho == 1435 else "0",
    ):
        raise ValueError(f"Revisar vía y alimentación en {id_via}")
    nodos = {x["id"]: punto(x) for x in items if x["type"] == "node"}
    ids = via["nodes"]
    a, b = ids.index(origen), ids.index(destino)
    puntos = ids[a : b + 1] if a < b else ids[b : a + 1][::-1]
    return LineString([nodos[k] for k in puntos])


def extremos(eje, lado, cambio, total):
    """Desplaza el límite entre dos tramos de la principal sin cambiar la suma."""
    corte = eje.project(cambio)
    ultimo = substring(eje, corte, eje.length)
    if eje.distance(cambio) > 3 or Point(eje.coords[-1]).distance(Point(lado.coords[0])) > 1:
        raise ValueError("La aguja ha dejado de estar en la vía general")
    metros = total - round(total * corte / eje.length)
    # El segundo tramo conserva los vértices del primero a partir del desvío.
    junto = LineString([*ultimo.coords, *list(lado.coords)[1:]])
    if not junto.is_simple:
        raise ValueError("La vía debe continuar por la plataforma principal")
    return substring(eje, 0, corte), junto, metros


def trazados(archivo, seccion):
    ign = infraestructura(archivo)
    directo = tramo(archivo, 75916844, 12550879189, 1518381008, 1435)
    paralelo = tramo(archivo, 138477723, 12550934411, 1518381008, 1435)
    final = tramo(archivo, 138477723, 1518381008, 2144710455, 1435)
    uic = cadena(directo, final)
    ancho_ib = cadena(
        tramo(archivo, 1221613439, 2689827825, 2144710460, 1668),
        tramo(archivo, 204467779, 2144710460, 2144710455, 1668),
    )
    # La cabecera IGN se sitúa aproximadamente 99 m después de las dos agujas.
    izda = cadena(ign[2513].reverse(), ign[228].reverse(), ign[1105], ign[2264])
    dcha = cadena(ign[647], ign[1105], ign[2264])
    for eje, via, limite in [(izda, uic, 4), (dcha, cadena(paralelo, final), 4)]:
        inicio = via.project(Point(eje.coords[0]))
        if (
            not 98 < inicio < 100
            or eje.hausdorff_distance(substring(via, inicio, via.length)) > limite
        ):
            raise ValueError("Revisar los dos accesos desde la 050")
    if not 85 < directo.hausdorff_distance(paralelo) < 90 or not 440 < final.length < 445:
        raise ValueError("Revisar la confluencia antes del cambio de ancho")
    cambio = Point(uic.coords[-1])
    desvio = Point(uic.coords[0])
    aguja = Point(ancho_ib.coords[0])
    vuelta = cadena(ign[886], ign[2287], ign[2266])
    if (
        uic.coords[-1] != ancho_ib.coords[-1]
        or vuelta.coords[-1] != izda.coords[-1]
        or vuelta.hausdorff_distance(seccion(IBERICA)) > 4
        or dcha.hausdorff_distance(seccion(ESTANDAR)) > 4
        or not 515 < vuelta.project(aguja) < 517
        or substring(vuelta, vuelta.project(aguja), vuelta.length).hausdorff_distance(ancho_ib) > 4
        or ign[69].distance(aguja) > 3
    ):
        raise ValueError("Revisar la llegada de la 282 a la 200 y los límites de Adif")
    ejes = {ESTANDAR: uic, IBERICA: ancho_ib}
    traspaso = {}
    for a, b, nudo, total in [(CALATAYUD, ZARAGOZA, desvio, 51583), (RICLA, GRISEN, aguja, 28152)]:
        ejes[a], ejes[b], metros = extremos(seccion(a), seccion(b), nudo, total)
        traspaso[a], traspaso[b] = -metros, metros
    for via in [
        tramo(archivo, 263362303, 2689815655, 2689815600, 1668, escape=True),
        tramo(archivo, 263364034, 2689827823, 1499184614, 1668, escape=True),
    ]:
        if any(min(ejes[k].distance(Point(p)) for k in (RICLA, GRISEN)) > 6 for p in via.coords):
            raise ValueError("Revisar el escape entre las dos vías de la 200")
    if not (
        98 <= traspaso[ZARAGOZA] <= 100
        and 516 <= traspaso[GRISEN] <= 518
        and 871 < ancho_ib.length < 873
        and 3821 < uic.length < 3825
    ):
        raise ValueError("Revisar la posición física frente a los hitos de catálogo")
    return ejes, traspaso, {"B4015": desvio, "A7070": aguja, "70715": cambio}
