"""Cambios de trazado y contraste subterráneo en la 050 sin leer la exportación del visor."""

import gzip
import json
from itertools import pairwise

import shapely
from pyproj import Transformer
from shapely import LineString, Point
from shapely.ops import nearest_points, substring

from pertus import TO_GRID, gml_curve, xml

TO_CATALONIA = Transformer.from_crs(25830, 25831, always_xy=True).transform


def alignment(path, track):
    with gzip.open(path) as f:
        elements = json.load(f)["elements"]
    nodes = {n["id"]: (n["lon"], n["lat"]) for n in elements if n["type"] == "node"}
    (way,) = (w for w in elements if w["type"] == "way")
    fields = ["railway", "ref", "gauge", "highspeed", "tunnel", "railway:track_ref"]
    if [way["tags"].get(field) for field in fields] != ["rail", "050", "1435", "yes", "yes", track]:
        raise ValueError("Revisar el paso por la estación de La Sagrera")
    points = LineString(nodes[k] for k in way["nodes"])
    return shapely.transform(points, TO_GRID, interleaved=False)


def roof(path, east=True):
    """Cortes del ortofotomapa de 2025, en píxeles desde la esquina NO.

    La vía general en servicio desde marzo está bajo la cubierta del lado
    de Sant Martí. Los cortes comprueban la zona central del edificio.
    """
    line = shapely.transform(path, TO_CATALONIA, interleaved=False)
    for row, left, right in [
        (450, 320, 407),
        (550, 293, 384),
        (650, 269, 363),
        (750, 245, 339),
        (850, 225, 314),
    ]:
        y = 4586448 - row
        point = line.intersection(LineString([(432348, y), (432948, y)]))
        if point.is_empty or not isinstance(point, Point):
            raise ValueError("La vía no cruza la sección de control")
        x = point.x - 432348
        if not (
            left + 0.5 * (right - left) < x < right if east else x < left + 0.5 * (right - left)
        ):
            raise ValueError("El eje no queda del lado previsto de la obra")


def replace_lateral(south, north, original, opposite, dependency):
    """Conservar ambos extremos de Adif y sus longitudes de catálogo."""
    if south.coords[-1] != north.coords[0]:
        raise ValueError("Se ha perdido la unión de 04320 en la tramificación")
    roof(original)
    roof(opposite, False)
    a, aa = nearest_points(south, original)
    b, bb = nearest_points(north, original)
    d1 = original.project(aa)
    d2 = original.project(bb)
    middle = original.project(dependency)
    if not (d1 < middle < d2 and d2 - d1 > 1400 and max(a.distance(aa), b.distance(bb)) < 3):
        raise ValueError("Revisar ambos empalmes del paso por La Sagrera")
    if not 80 < original.distance(Point(south.coords[-1])) < 110:
        raise ValueError("Comprobar si el gestor ya publica el recorrido por el interior")
    first = substring(south, 0, south.project(a))
    last = substring(north, north.project(b), north.length)

    def join(one, two):
        coords = list(one.coords)[:-1] + list(two.coords)
        if any(p == q for p, q in pairwise(coords)):
            raise ValueError("Vértices consecutivos repetidos en La Sagrera")
        path = LineString(coords)
        if not path.is_simple:
            raise ValueError("Cruce de la línea consigo misma en La Sagrera")
        return path

    return (
        join(first, substring(original, d1, middle)),
        join(substring(original, middle, d2), last),
    )


def girona(path, manager):
    """El enlace ficticio de IGR-RT acompaña el eje del gestor en el túnel."""
    (link,) = (
        f
        for f in xml(path).findall(".//{*}RailwayLink")
        if f.findtext(".//{*}localId") == "FFCC_TR170000000445"
    )
    if link.findtext(".//{*}fictitious") != "true":
        raise ValueError("Revisar la naturaleza del enlace de Girona")
    geom = gml_curve(link)
    start = manager.project(Point(geom.coords[0]))
    end = manager.project(Point(geom.coords[-1]))
    match = substring(manager, start, end)
    if match.hausdorff_distance(geom) > 0.5 or not 3000 < match.length < 3100:
        raise ValueError("Diferencia entre los dos ejes de referencia de Girona")
    return match
