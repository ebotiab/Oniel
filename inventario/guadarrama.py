"""Cartografía de los dos tubos de Guadarrama y de los andenes de Campo Grande.

IGR-RT 1.9, tabla 4.2.2, página 93: RailwayLink.fictitious representa
tipo_tramo. En el WFS del IGN true corresponde a troncal y false a playa de
vías. La longitud procede siempre de la sección de Adif.
"""

import numpy as np
import shapely
from shapely import LineString, Point
from shapely.ops import linemerge, substring

from pertus import TO_GRID, gml_curve, xml

TUNEL = "lav-madrid-valladolid:soto-del-real:segovia-guiomar"
LLEGADA = "lav-madrid-valladolid:bif-medina:valladolid-campo-grande"
SALIDA = "lav-valladolid-leon:valladolid-campo-grande:bif-las-pajareras"


def troncales(path, ids):
    tree = xml(path)
    found = {}
    for link in tree.findall(".//{*}RailwayLink"):
        key = link.findtext(".//{*}localId")
        if key in ids:
            if key in found or link.findtext(".//{*}fictitious") != "true":
                raise ValueError(f"Revisar el tramo troncal {key} del IGN")
            found[key] = gml_curve(link)
    if found.keys() != set(ids):
        raise ValueError("Faltan vías en la referencia del IGN")
    return [found[key] for key in ids]


def guadarrama(path, south, north):
    """Ventana de 4 km alrededor del hito C0809, con solape en ambos lados."""
    a, b, c, d = troncales(
        path,
        [
            "FFCC_TR280000002292",
            "FFCC_TR280000005027",
            "FFCC_TR280000000446",
            "FFCC_TR280000000077",
        ],
    )
    east = linemerge([a, b])
    west = linemerge([c, d])
    if not all(isinstance(t, LineString) and t.is_simple for t in (east, west)):
        raise ValueError("Discontinuidad en las vías de Guadarrama")
    anchor = Point(TO_GRID(-3.9144001, 40.8511298))
    if any(p.distance(anchor) > 1 for p in (Point(south.coords[-1]), Point(north.coords[0]))):
        raise ValueError("Cambió la posición de C0809")
    # El eje V68 se desvía en el interior. Se conservan sus longitudes y
    # el reparto por secciones al proyectar el mismo hito en la vía del IGN.
    out = {}
    for code, line, left, right in (
        ("110800020", south, -1500, south.length),
        ("110800030", north, 0, 2500),
    ):
        reference = substring(line, left, right)
        start, end = [east.project(Point(pt)) for pt in (reference.coords[0], reference.coords[-1])]
        track = substring(east, start, end)
        if abs(track.length - reference.length) > 5 or not isinstance(track, LineString):
            raise ValueError("Longitud incongruente en el túnel de Guadarrama")
        points = shapely.line_interpolate_point(track, np.linspace(0, 1, 251), normalized=True)
        other = shapely.distance(points, west)
        advance = np.diff(shapely.line_locate_point(west, points))
        if (
            min(other) < 14
            or max(other) > 39
            or min(np.diff(shapely.line_locate_point(reference, points))) <= 0
            or not (min(advance) > 0 or max(advance) < 0)
        ):
            raise ValueError("Revisar la continuidad de los dos tubos del IGN")
        # No se acepta un desplazamiento nuevo de las referencias. En el
        # límite sur de esta ventana los ejes difieren 18,3 m y al norte 0,3 m.
        bounds = (18.28, 45.64, 45.64) if code == "110800020" else (45.64, 0.28, 51.01)
        actual = (
            Point(reference.coords[0]).distance(Point(track.coords[0])),
            Point(reference.coords[-1]).distance(Point(track.coords[-1])),
            reference.hausdorff_distance(track),
        )
        if not all(abs(v - e) < 0.2 for v, e in zip(actual, bounds, strict=True)):
            raise ValueError("Revisar la diferencia entre Adif y el IGN en C0809")
        out[code] = track
    return out


def anden_valladolid(path):
    (track,) = troncales(path, ["FFCC_TR470000000270"])
    if not 131 < track.length < 133:
        raise ValueError("Revisar el andén de Valladolid Campo Grande")
    return track


def continuacion(incoming, outgoing, track, end):
    """En la 080 el PK del gestor está después del nodo de viajeros."""
    if incoming is None or outgoing is None or track is None:
        return None
    a, b = Point(incoming.coords[-1]), Point(outgoing.coords[0])
    if (
        a.distance(Point(TO_GRID(-4.726872, 41.641998))) > 1
        or b.distance(Point(TO_GRID(-4.726821, 41.642015))) > 1
        or abs(a.distance(b) - 4.65) > 0.2
        or end.distance(Point(TO_GRID(-4.7254973, 41.642617))) > 1
    ):
        return None
    distance = outgoing.project(end)
    if not 127 < distance < 129 or outgoing.distance(end) > 15:
        return None
    part = substring(outgoing, 0, distance)
    if part.hausdorff_distance(track) > 5 or track.distance(end) > 13:
        return None
    return SALIDA, part
