"""Empalmes de Vilecha, Clasificación y Quintana en las entradas de León."""

from __future__ import annotations

from shapely import LineString, Point
from shapely.ops import substring

from cerrato import chain, extract

VILECHA = "aguja-184"


def align(trunk, points, middle):
    """Repartir un tronco de vía continua por las agujas físicas, una sola vez."""
    # Los tramos contiguos de V68 comparten sus extremos con precisión submétrica.
    path = []
    for section in trunk:
        if path and Point(path[-1]).distance(Point(section.coords[0])) > 1:
            raise ValueError("Discontinuidad entre secciones de León")
        path.extend(section.coords[bool(path) :])
    road = LineString(path)
    cuts = [0.0]
    for code, switch in middle:
        if switch.distance(road) > 10 or switch.distance(points[code]) > 230:
            raise ValueError(f"Revisar el desvío de {code} en León")
        x = road.project(switch)
        if not cuts[-1] < x < road.length:
            raise ValueError("Orden incorrecto de las agujas de León")
        points[code] = road.interpolate(x)
        cuts.append(x)
    cuts.append(road.length)
    if len(cuts) != len(trunk) + 1:
        raise ValueError("Falta una aguja de León")
    return [substring(road, a, b) for a, b in zip(cuts[:-1], cuts[1:], strict=True)]


def junctions(get, geometry, points, via, grid):
    """V68 da PK y longitudes. Los desvíos no coinciden con el centro de las dependencias."""

    def ways(number):
        return extract(get(f"osm-nudo-leon-{number}"))

    def switch(number, node):
        (record,) = [i for i in ways(number) if i["type"] == "node" and i["id"] == node]
        if node == 5781708062:
            # Sin etiqueta de aguja. El ramal termina en un nodo interior de
            # la 130 de ancho ibérico. No basta con que las geometrías se crucen.
            (own,) = [i for i in ways(number) if i["type"] == "way"]
            (other,) = [i for i in ways(229985979) if i["type"] == "way"]
            if (
                other["id"] != 229985979
                or other["tags"]["ref"] != "130"
                or other["tags"]["gauge"] != "1668"
                or node not in other["nodes"][1:-1]
                or set(own["nodes"]) & set(other["nodes"]) != {node}
            ):
                raise ValueError("Revisar la unión de la 182 con la 130")
        elif record.get("tags", {}).get("railway") != "switch":
            raise ValueError(f"Se necesita la aguja de León {node}")
        return Point(grid(record["lon"], record["lat"]))

    high = ("110840065", "110840080", "110840090")
    conv = ("061300080", "061300093", "061300097")
    changed = {}
    for keys, joins in [
        (
            high,
            [("A0823", switch(504299529, 4944702433)), ("B0824", switch(610526639, 12955962865))],
        ),
        (conv, [("B1509", switch(61887364, 2173120804)), ("B0826", switch(610526640, 5781708062))]),
    ]:
        paths = align([geometry(k) for k in keys], points, joins)
        changed.update(zip(keys, paths, strict=True))

    # En ancho ibérico el desvío está 170 m antes de B1507, en una sección
    # de la 130 que ya se cuenta. Mantener también el intervalo que queda hasta B1507.
    target = geometry("061300070")
    actual = switch(504299528, 4944702319)
    distance = target.project(actual)
    if actual.distance(target) > 10 or not 150 < target.length - distance < 190:
        raise ValueError("Revisar la entrada de la 184 en la 130")
    points[VILECHA] = via["061300070"][VILECHA] = target.interpolate(distance)
    for a, c, b, k1, k2, origin, first, second in [
        (
            "A0823",
            "08205",
            VILECHA,
            "111860010",
            "061840010",
            4944702433,
            (504299529, 543127824),
            (543127823, 504299528),
        ),
        (
            "B0824",
            "08206",
            "B0826",
            "111800010",
            "061820010",
            12955962865,
            (610526639, 1205916925),
            (1205916924, 610526640),
        ),
    ]:
        before, center = chain(ways, origin, first, "1435", grid)
        after, _ = chain(ways, center, second, "1668", grid)
        if before.coords[-1] != after.coords[0]:
            raise ValueError(f"Accesos desconectados en {c}")
        for vertex, code in [(before.coords[0], a), (before.coords[-1], c), (after.coords[-1], b)]:
            if Point(vertex).distance(points[code]) > 10:
                raise ValueError(f"Revisar el extremo {code} del cambiador")
        changed[k1] = before
        changed[k2] = after
    return changed
