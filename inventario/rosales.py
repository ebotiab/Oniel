"""Parada de los regionales de Extremadura y aguja de la 400 en Los Rosales."""

from lugo import elements, point, way


def enlace(norte, sur, v516, v400, project):
    rama, tronco = elements(norte), elements(sur)
    via1 = way(rama, 380801974, "516")
    via2 = way(rama, 425779392, "516")
    sevilla = way(tronco, 222019908, "400")
    lora = way(tronco, 835577324, "400")
    cruce, parada = 3841128625, 7758141441
    if (
        via1[0] != cruce
        or via1[-1] != via2[0]
        or parada not in via2
        or sevilla[-1] != cruce
        or lora[0] != cruce
        or rama["node", cruce]["tags"]["railway"] != "switch"
        or rama["node", parada]["tags"]["railway"] != "stop"
        or set(via1 + via2) & set(sevilla + lora) != {cruce}
    ):
        raise ValueError("Revisar la unión de las líneas 400 y 516 en Los Rosales")
    aguja = point(rama, cruce, project)
    anden = point(rama, parada, project)
    if (
        aguja.distance(point(tronco, cruce, project)) > 0.1
        or v400.distance(aguja) > 6
        or v516.distance(aguja) > 3
        or v516.distance(anden) > 3
        or v400.distance(anden) < 80
        or not 560 < v400.project(aguja) < 575
        or not 330 < v516.project(aguja) - v516.project(anden) < 345
        or not 18 < v516.length - v516.project(aguja) < 26
    ):
        raise ValueError("Revisar las dos posiciones de Los Rosales en la cartografía de Adif")
    return aguja, anden
