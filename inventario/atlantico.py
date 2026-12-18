"""Agujas del Eje Atlántico sobre la tramificación V68 y la cartografía de OSM."""

from lugo import elements, point, way


def redondela(source, main, branch, project):
    """Una sola entrada desde Cesantes y desde O Porriño hasta los andenes."""
    raw = elements(source)
    branch_osm = way(raw, 209314206, "824")
    common = set(way(raw, 200018233, "810")) & set(way(raw, 1497708880, "810"))
    if common.intersection(branch_osm) != {1452260209}:
        raise ValueError("Revisar la aguja de la 824 en Redondela")
    switch = point(raw, 1452260209, project)
    cut = branch.project(switch)
    if (
        not 345 < cut < 360
        or branch.distance(switch) > 2
        or main.distance(switch) > 10
        or any(main.distance(branch.interpolate(d)) > 10 for d in range(0, round(cut) + 1, 5))
        or main.distance(branch.interpolate(cut + 100)) < 40
    ):
        raise ValueError("Revisar los extremos de la plataforma común de Redondela")
    return switch, cut
