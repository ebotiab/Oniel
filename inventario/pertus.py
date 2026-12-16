"""Contraste en el límite de gestión de Llers y en la frontera.

El recorrido al aire libre se comprueba con la red de transportes del IGN. La
capa no incluye el interior del túnel internacional. Para ese intervalo se
contrasta el eje cartográfico del ICGC con el límite administrativo del IGN.
"""

from __future__ import annotations

import gzip
import json
from itertools import pairwise
from pathlib import Path
from xml.etree import ElementTree

import networkx as nx
import shapely
from pyproj import Transformer
from shapely import LineString, Point
from shapely.ops import substring

TO_GRID = Transformer.from_crs(4258, 25830, always_xy=True).transform
FROM_CATALONIA = Transformer.from_crs(25831, 25830, always_xy=True).transform


def xml(path):
    with gzip.open(path) as f:
        return ElementTree.parse(f)


def gml_curve(feature):
    # El servicio INSPIRE sirve ETRS89 (latitud antes de longitud).
    raw = list(map(float, feature.findtext(".//{*}posList").split()))
    values = zip(raw[1::2], raw[::2], strict=True)
    return shapely.transform(LineString(values), TO_GRID, interleaved=False)


def border(path):
    matches = [
        f
        for f in xml(path).findall(".//{*}AdministrativeBoundary")
        if any(v.endswith("1stOrder") for v in f.find("{*}nationalLevel").attrib.values())
    ]
    if len(matches) != 1:
        raise ValueError("Se necesita el límite estatal en el Pertús")
    return gml_curve(matches[0])


def tunnel(path, expected_id, boundary):
    data = xml(path).findall(".//{*}FeatureInfo")
    if len(data) != 1:
        raise ValueError("Se necesita un objeto del ICGC por vía")
    fields = {
        f.findtext("{*}FieldName"): f.findtext("{*}FieldValue")
        for f in data[0].iter()
        if f.find("{*}FieldName") is not None
    }
    if (fields["OBJECTID"], fields["tipus"], fields["entorn"], fields["terreny"]) != (
        expected_id,
        "fia",
        "vfx",
        "tun",
    ):
        raise ValueError("Comprobar el tipo y el túnel de alta velocidad del ICGC")
    points = [tuple(map(float, p.text.split(","))) for p in data[0].findall(".//{*}Point")]
    line = shapely.transform(LineString(points), FROM_CATALONIA, interleaved=False)
    crossing = line.intersection(boundary)
    if not isinstance(crossing, Point) or crossing.is_empty:
        raise ValueError("El eje del túnel debe cruzar la frontera una única vez")
    if line.coords[0][1] > line.coords[-1][1]:
        line = line.reverse()
    return substring(line, 0, line.project(crossing))


def chain(features, start, end):
    """Eje continuo entre dos referencias, ajustado en los extremos.

    La precisión de las posiciones en el GML es de una millonésima de grado.
    Solo se empalman vértices separados por menos de 16 cm.
    """
    graph = nx.Graph()
    for feature in features:
        a, b = feature.coords[0], feature.coords[-1]
        if graph.has_edge(a, b):
            raise ValueError("Revisar el haz de vías del IGN")
        graph.add_edge(a, b, weight=feature.length, path=feature)
    candidates = [p for p, degree in graph.degree if degree == 1]
    for i, a in enumerate(candidates):
        for b in candidates[i + 1 :]:
            delta = Point(a).distance(Point(b))
            if delta < 0.16 and not graph.has_edge(a, b):
                graph.add_edge(a, b, weight=delta, path=LineString([a, b]))
    first, last = (min(graph.nodes, key=lambda a: Point(a).distance(p)) for p in (start, end))
    path = nx.shortest_path(graph, first, last, weight="weight")
    coords = [first]
    for a, b in pairwise(path):
        pts = list(graph[a][b]["path"].coords)
        coords.extend((pts if pts[0] == a else pts[::-1])[1:])
    route = LineString(coords)
    if route.distance(start) > 15 or route.distance(end) > 10:
        raise ValueError("No se acredita el enlace en Llers o la boca española del túnel")
    return substring(route, route.project(start), route.project(end))


def perthus(paths, start):
    boundary = border(paths["ign-frontera-pertus"])
    east = tunnel(paths["icgc-tunel-pertus"], "5423", boundary)
    west = tunnel(paths["icgc-tunel-pertus-oeste"], "5380", boundary)
    if not 15 < east.distance(west) < 30:
        raise ValueError("Revisar la separación de los tubos del Pertús")
    outside = chain(
        (gml_curve(e) for e in xml(paths["ign-ferrocarril-llers"]).findall(".//{*}RailwayLink")),
        start,
        Point(east.coords[0]),
    )
    # Una sola vez la plataforma. El recorrido sigue la boca oriental.
    return LineString(list(outside.coords) + list(east.coords))


def spanish_connection(paths):
    """Recorta la conexión del tubo oriental antes de exportarla en GeoJSON."""
    limit = border(paths["ign-frontera-pertus"])
    line = tunnel(paths["icgc-tunel-pertus"], "5423", limit)
    coordinates = Transformer.from_crs(25830, 4326, always_xy=True).transform
    return {
        "type": "Feature",
        "id": "icgc-rtt-5423-es",
        "properties": {
            "fuente": "Referencial Topogràfic Territorial v1.0, datos de 2024, © Institut Cartogràfic i Geològic de Catalunya. Obra derivada de Límites administrativos 2026 CC-BY 4.0 ign.es.",
            "licencia": "CC BY 4.0",
            "operación": "Conexión 5423 hasta la intersección con el límite internacional en ETRS89. Transformación a WGS84.",
        },
        "geometry": {
            "type": "LineString",
            "coordinates": [[round(z, 9) for z in coordinates(*point)] for point in line.coords],
        },
    }


def export_connection(target):
    from red import checked_path

    base = Path(__file__).parent
    records = json.loads((base / "fuentes.json").read_text())
    paths = {
        k: checked_path(records, k, base) for k in ("icgc-tunel-pertus", "ign-frontera-pertus")
    }
    target.write_text(json.dumps(spanish_connection(paths), ensure_ascii=False, indent=2) + "\n")


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--conexion", type=Path, required=True)
    export_connection(parser.parse_args().conexion)
