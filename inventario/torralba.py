"""El túnel y los andenes de la línea 200. Referencias de Adif y del IGN."""

from shapely import Point
from shapely.ops import linemerge, substring

from guadarrama import troncales
from pertus import TO_GRID

HACIA_CASETAS = "zaragoza-castejon-logrono:zaragoza-delicias:aguja-cim-zaragoza"
HACIA_MIRAFLORES = "zaragoza-delicias-miraflores:zaragoza-delicias:zaragoza-portillo"


def torralba(path, section):
    """La curva del túnel cruza el límite entre Guadalajara y Soria."""
    west, east = troncales(path, ["FFCC_TR190000000333", "FFCC_TR420000000456"])
    axis = linemerge([west, east])
    if axis.geom_type != "LineString" or not 3296 < axis.length < 3303:
        raise ValueError("Revisar el límite provincial en el túnel de Torralba")
    portals = (Point(TO_GRID(-2.5314458, 41.128958)), Point(TO_GRID(-2.4956921, 41.1351212)))
    start, end = map(section.project, portals)
    if (
        max(section.distance(p) for p in portals) > 3
        or not 3290 < end - start < 3300
        or axis.hausdorff_distance(substring(section, start, end)) > 6
    ):
        raise ValueError("Comprobar el eje de la 200 entre las bocas de Torralba")
    return axis


def delicias(path):
    before, after = troncales(path, ["FFCC_TR500000001913", "FFCC_TR500000001929"])
    if (
        not 420 < before.length < 422
        or Point(before.coords[-1]).distance(Point(after.coords[0])) > 1
    ):
        raise ValueError("Revisar la continuidad en Zaragoza-Delicias")
    return before


def anden(ebro, portillo, track, end):
    """El punto de viajeros está al oeste del extremo de 022000260 en el andén."""
    if ebro is None or portillo is None or track is None:
        return None
    origen = Point(ebro.coords[0])
    if (
        origen.distance(Point(portillo.coords[0])) > 2
        or origen.distance(track) > 2
        or Point(track.coords[-1]).distance(end) > 1
        or end.distance(portillo) > 1
    ):
        return None
    length = portillo.project(end)
    if not 42 < length < 46:
        return None
    common = substring(portillo, 0, length)
    if common.hausdorff_distance(substring(track, track.project(origen), track.length)) > 2:
        return None
    return HACIA_MIRAFLORES, common
