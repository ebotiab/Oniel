"""A Pobra de San Xiao, la inversión de Betanzos-Infesta y las toperas de A Coruña.

Las coordenadas proceden de los originales de las fuentes. Se mantienen las
longitudes oficiales de las secciones y se prorratean los intervalos a ese eje.
"""

import gzip
import json

from shapely import LineString, Point
from shapely.ops import substring


def elements(path):
    with gzip.open(path) as f:
        data = json.load(f)
    return {(x["type"], x["id"]): x for x in data["elements"]}


def way(data, ref, line):
    link = data["way", ref]
    tags = link["tags"]
    if (tags.get("ref"), tags.get("railway"), tags.get("gauge")) != (line, "rail", "1668"):
        raise ValueError(f"Revisar la vía {ref} en la línea {line}")
    return link["nodes"]


def point(data, node, to_grid):
    p = data["node", node]
    return Point(to_grid(p["lon"], p["lat"]))


def pobra(path, original, to_grid):
    """Verifica el itinerario vigente contra la relación A Coruña a Monforte.

    Adif puso en servicio la prolongación el 28 de abril de 2026. La cartografía
    V68 conserva la curva anterior y se desvía también en el túnel da Torrente.
    Entre dos puntos de acuerdo se emplea la vía principal en uso. Los dos
    trazados tienen que coincidir a menos de un metro en cada empalme.
    """
    data = elements(path)
    sequence = []
    for ref in (
        261919694,
        521786645,
        521786646,
        521786647,
        521786644,
        261919691,
        521786641,
        521786640,
        186774057,
    ):
        nodes = way(data, ref, "800")[::-1]
        if sequence and sequence[-1] != nodes[0]:
            raise ValueError("Falta continuidad en A Pobra de San Xiao")
        sequence.extend(nodes[1:] if sequence else nodes)
    section = sequence[sequence.index(13929659773) : sequence.index(6426799253) + 1]
    axis = LineString(point(data, k, to_grid) for k in section)
    if not (5580 < axis.length < 5610 and axis.is_simple):
        raise ValueError("Revisar el trazado de la variante")
    a, b = Point(axis.coords[0]), Point(axis.coords[-1])
    x, y = original.project(a), original.project(b)
    if not (6750 < x < 6820 and 12350 < y < 12400):
        raise ValueError("Posición de los empalmes de A Pobra de San Xiao")
    old = substring(original, x, y)
    if max(original.distance(a), original.distance(b)) > 1:
        raise ValueError("No empalman las geometrías de A Pobra de San Xiao")
    if not 100 < old.hausdorff_distance(axis) < 125:
        raise ValueError("Revisar la curva al este de A Pobra de San Xiao")
    return LineString(
        [
            *substring(original, 0, x).coords[:-1],
            *axis.coords,
            *substring(original, y, original.length).coords[1:],
        ]
    )


def coruna(path, track, line, to_grid):
    """Las dos secciones V68 rebasan el final de las vías en servicio."""
    data = elements(path)
    markers = {
        "800": [(158959884, 12557787382), (627348268, 12563181822)],
        "822": [(1358172779, 12569128234)],
    }
    places = []
    for ref, node in markers[line]:
        nodes = way(data, ref, line)
        if (
            node not in (nodes[0], nodes[-1])
            or data["node", node]["tags"].get("railway") != "buffer_stop"
        ):
            raise ValueError(f"Revisar la topera {node}")
        p = point(data, node, to_grid)
        if track.distance(p) > 9 or not 108 < track.length - track.project(p) < 120:
            raise ValueError(f"Revisar la posición de las toperas de A Coruña en la {line}")
        places.append(p)
    if abs(track.project(places[-1]) - track.project(places[0])) > 1:
        raise ValueError("No coinciden los extremos de las dos vías de la 800")
    return places[0]


def betanzos(infrastructure, service, main, branch, to_grid):
    """La vía 454457586 se recorre dos veces en el viaje y cuenta una en el mapa."""
    data = elements(infrastructure)
    train = elements(service)
    root = way(data, 454457586, "800")
    towards = way(data, 1035116971, "804")
    common = set(root) & set(towards) & set(way(train, 90154799, "800"))
    if common != {29784691}:
        raise ValueError("Revisar la aguja al norte de Betanzos-Infesta")
    passage = [w["ref"] for w in train["relation", 2123393]["members"] if w["type"] == "way"]
    index = passage.index(454457586)
    if passage[index - 1 : index + 3] != [90154799, 454457586, 454457586, 1035116971]:
        raise ValueError("Revisar la inversión de marcha de A Coruña a Ferrol")
    pos = point(data, 29784691, to_grid)
    cut = branch.project(pos)
    if (
        pos.distance(main) > 2
        or pos.distance(branch) > 8
        or not 360 < cut < 380
        or not 390 < main.project(pos) < 410
        or any(main.distance(branch.interpolate(i)) > 9 for i in range(0, round(cut) + 1, 5))
    ):
        raise ValueError("Revisar la plataforma común de la 800 y la 804")
    return pos, cut
