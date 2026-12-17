"""Desvíos del canal de València en servicio. No usa ficheros del visor."""

import gzip
import json

from shapely import LineString, Point
from shapely.ops import substring

from pertus import TO_GRID


def tracks(source):
    nodes = {}
    ways = {}
    for name in ("040", "300", "600", "044", "cruce"):
        with gzip.open(source("osm-valencia-" + name)) as f:
            for row in json.load(f)["elements"]:
                if row["type"] == "node":
                    point = TO_GRID(row["lon"], row["lat"])
                    if nodes.setdefault(row["id"], point) != point:
                        raise ValueError("Nodos discordantes en los accesos de València")
                elif row["type"] == "way":
                    ways[row["id"]] = row

    def trace(*ids, gauge="1668"):
        chain = []
        for code in ids:
            way = ways[abs(code)]
            tags = way["tags"]
            if tags.get("railway") != "rail" or gauge not in tags.get("gauge", "").split(";"):
                raise ValueError(f"Revisar la vía {code} y su ancho")
            section = way["nodes"] if code > 0 else way["nodes"][::-1]
            if chain and chain[-1] != section[0]:
                raise ValueError(f"Falta el empalme de {code}")
            chain.extend(section[1:] if chain else section)
        return LineString(nodes[n] for n in chain)

    return trace


def append(current, following):
    if Point(current.coords[-1]).distance(Point(following.coords[0])) > 5:
        raise ValueError("Los dos trazados no empalman en València")
    result = LineString([*current.coords[:-1], *following.coords])
    if not result.is_simple:
        raise ValueError("Cruce consigo misma en el canal")
    return result


def start_on(former, current):
    point = Point(current.coords[0])
    prefix = substring(former, 0, former.project(point))
    return append(prefix, current)


def split_at(track, boundary):
    # El eje del gestor marca el límite entre tramos. En el itinerario
    # provisional se conserva la misma dependencia en su sección transversal.
    pos = track.project(boundary)
    if track.distance(boundary) > 35 or not 0 < pos < track.length:
        raise ValueError("El límite de los dos tramos queda fuera de la plataforma")
    return substring(track, 0, pos), substring(track, pos, track.length)


def cross(track, north, low, high):
    """Corte ETRS89 / UTM 30 de la ortofoto del Institut Cartogràfic Valencià."""
    location = track.intersection(LineString([(724500, north), (725900, north)]))
    if location.is_empty or not isinstance(location, Point) or not low <= location.x <= high:
        raise ValueError(f"Revisar la vía en el corte {north} del ICV")


def junction(route):
    # Recorte de Jesús a 15 cm por píxel. Las agujas quedan alrededor
    # de (540, 568) y (406, 1526) desde la esquina noroeste.
    if not 140 < route.length < 152:
        raise ValueError("Revisar la longitud del enlace provisional de Jesús")
    for point, column, row in [(route.coords[0], 540, 568), (route.coords[-1], 406, 1526)]:
        centre = Point(725070 + column * 0.15, 4370134 - row * 0.15)
        if Point(point).distance(centre) > 4:
            raise ValueError("Las agujas de Jesús no coinciden con la ortofoto")
    cross(route, 4370010, 725141, 725149)
    cross(route, 4369960, 725134, 725142)
    cross(route, 4369920, 725129, 725136)


def diversions(source, original, points):
    """Sustituye solo la geometría. Se conservan códigos y longitudes V68."""
    for crop in ("nord", "curvas", "agujas"):
        source("icv-valencia-" + crop)
    trace = tracks(source)
    result = {}
    av = trace(656100121, 656100123, 96107550, 1277678150, 656100126, gauge="1435")
    terminal = trace(
        1510464891, 118904092, 146387535, 1028295910, 747923472, 800833069, 1071149142, gauge="1435"
    )
    to_nord = trace(10157206, 400819791, 23807901, 384970038, 384970042, 516687944).reverse()
    from_xativa = trace(1510464400, 823003587, 1510464892, 823003591, 41044615).reverse()
    coast = trace(1028342655, 1586552335, 10157797, 41051904, 389567493, 1188958859, 1510464893)
    # Al sur de la bifurcación, la vía de 1.435 mm continúa
    # por el escape al hilo mixto del lado de La Font.
    towards_font = trace(1189006906, -1189006905, -828410364, gauge="1435")
    branch = trace(-1563787612, -1452316225, gauge="1435")
    junction(branch)
    # Al sur de la ronda, la 300 queda entre el túnel
    # de la 040 (no visible desde el aire) y la curva de la 600.
    cross(from_xativa, 4369160, 724988, 725009)
    cross(towards_font, 4369290, 725150, 725180)
    # Curva de entrada al canal, al sur de las agujas de Jesús.
    cross(from_xativa, 4369290, 725020, 725045)
    cross(av, 4369710, 725108, 725124)
    cross(from_xativa, 4369710, 725125, 725136)
    cross(towards_font, 4369710, 725137, 725154)
    # Antes de separar las playas de vías, de oeste a este,
    # la 040 llega al borde de Joaquín Sorolla y las otras dos
    # líneas continúan hacia la estación del Nord.
    cross(terminal, 4370180, 725179, 725188)
    cross(from_xativa, 4370180, 725188, 725196)
    cross(coast, 4370180, 725196, 725208)
    cross(terminal, 4370720, 725238, 725311)
    cross(to_nord, 4370720, 725338, 725366)
    cross(coast, 4370720, 725367, 725396)
    if not (
        av.coords[-1] == terminal.coords[0] == branch.coords[0]
        and coast.coords[-1] == towards_font.coords[0] == branch.coords[-1]
        and from_xativa.coords[-1] == to_nord.coords[0]
    ):
        raise ValueError("Revisar las tres bifurcaciones del canal de acceso")
    if branch.distance(original("130440010")) < 25:
        raise ValueError("Comprobar si Adif ya publica el desvío de la 044")
    points["B0323"] = Point(branch.coords[0])
    points["A6422"] = Point(branch.coords[-1])
    result["130440010"] = branch.reverse()
    result["130400115"] = start_on(original("130400115"), av)
    result["130400117"], result["130400130"] = split_at(terminal, points["A0320"])
    result["033000285"] = start_on(original("033000285"), from_xativa)
    result["033000295"] = to_nord
    points["A6420"] = Point(to_nord.coords[0])
    result["036000005"], result["036000007"] = split_at(coast, points["A6420"])
    result["036000009"] = start_on(
        original("036000009").reverse(), towards_font.reverse()
    ).reverse()
    return result
