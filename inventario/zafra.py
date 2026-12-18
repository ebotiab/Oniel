"""El acceso que comparten los regionales de Huelva y de Los Rosales en Zafra."""

from shapely import LineString, Point
from shapely.ops import substring

from lugo import elements, point, way


def bifurcacion(source, sur, oeste, project):
    raw = elements(source)
    primero = way(raw, 64183000, "516")
    segundo = way(raw, 457493607, "516")
    salida = raw["way", 457493608]
    if (
        set(primero) & set(segundo) != {790977644}
        or set(segundo) & set(salida["nodes"]) != {790728920}
        or salida["tags"]["railway"] != "rail"
        or salida["tags"]["gauge"] != "1668"
    ):
        raise ValueError("Revisar las vías que salen de Zafra")
    aguja = point(raw, 790728920, project)
    # La cartografía de Adif inicia la 512 en la aguja. No se recorta de
    # nuevo la distancia al andén ni se añade otra vez a los km únicos.
    if (
        not 425 < sur.project(aguja) < 445
        or sur.distance(aguja) > 3
        or oeste.interpolate(0).distance(aguja) > 3
        or sur.distance(oeste.interpolate(200)) < 40
    ):
        raise ValueError("Revisar el origen de la 512 en la salida de Zafra")
    return aguja


def huelva(raw, ultimo, sevilla, v512, v440, project):
    raw, ultimo, sevilla = map(elements, (raw, ultimo, sevilla))
    # El catálogo de Adif termina en la dependencia 43023. Las vías
    # generales de ambos corredores entran por separado hasta la aguja.
    tramos = [
        way(raw, 195670795, "512"),
        way(raw, 1219052979, "512"),
        way(ultimo, 195670797, "512"),
    ]
    comun = way(sevilla, 181752297, "440")
    if (
        [x[0] for x in tramos] != [2060961304, 2060961147, 2060961206]
        or tramos[0][-1] != 2138160398
        or tramos[1][-1] != tramos[0][0]
        or tramos[2][-1] != tramos[1][0]
        or set(comun) & set(sum(tramos, [])) != {2060961206}
        or ultimo["node", 2060961206]["tags"].get("railway") != "switch"
        or ultimo["way", 195670797]["tags"].get("service")
    ):
        raise ValueError("Revisar la aguja de entrada en la vía de Sevilla")
    data = raw | ultimo
    trazado = LineString(
        [point(data, k, project) for i, c in enumerate(tramos) for k in c[::-1][int(i > 0) :]]
    )
    fin = Point(v512.coords[-1])
    aguja = Point(trazado.coords[-1])
    cola = substring(trazado, trazado.project(fin), trazado.length)
    if (
        not 1295 < cola.length < 1300
        or fin.distance(trazado) > 1
        or v440.distance(aguja) > 1
        or not 1305 < v440.project(aguja) < 1310
        or min(v440.distance(cola.interpolate(i)) for i in (0, 200, 400, 600, 1000)) < 18
    ):
        raise ValueError("Revisar los accesos paralelos de Gibraleón y San Juan del Puerto")
    return aguja, cola
