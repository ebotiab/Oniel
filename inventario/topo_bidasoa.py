"""Una plataforma entre Pasaia y la frontera, medida en dirección a Pasaia."""

import gzip
import json
from xml.etree import ElementTree

from shapely import LineString, Point
from shapely.ops import substring

from eje_atlantico import TO_GRID

CLAVES = "2667 2610 2665 2625 2612 2654 2632 2636 2589 2649".split()
LIMITE = "ETS-Bidasoa"


def frontera(archivo):
    with gzip.open(archivo("ign-bidasoa")) as f:
        raiz = ElementTree.parse(f)
    [nacional] = [
        elemento
        for elemento in raiz.iterfind(".//{*}AdministrativeBoundary")
        if any(
            "1stOrder" in v for n in elemento.findall("{*}nationalLevel") for v in n.attrib.values()
        )
    ]
    [eje] = nacional.findall(".//{*}posList")
    coord = iter(map(float, eje.text.split()))
    return LineString([TO_GRID(x, y) for y, x in zip(coord, coord, strict=True)])


def sentido(archivo, numero, invertir, limite):
    with gzip.open(archivo(f"osm-{numero}")) as f:
        elementos = json.load(f)["elements"]
    objetos = {(e["type"], e["id"]): e for e in elementos}

    def punto(k):
        n = objetos["node", k]
        return TO_GRID(n["lon"], n["lat"])

    miembros = objetos["relation", numero]["members"]
    if invertir:
        miembros = miembros[::-1]
    paradas = [m["ref"] for m in miembros if m["role"] == "stop"]

    def nombre(k):
        return objetos["node", k]["tags"]["name"]

    nombres = list(map(nombre, paradas))
    desde = nombres.index("Pasaia")
    if nombres[desde:] != [
        "Pasaia",
        "Galtzaraborda",
        "Errenteria",
        "Fanderia",
        "Oiartzun",
        "Gaintxurizketa",
        "Bentak",
        "Belaskoenea",
        "Irun Colon",
        "Irun Ficoba",
        "Hendaia",
    ]:
        raise ValueError(f"Revisar el orden de las estaciones del Topo en {numero}")
    vias = [objetos["way", m["ref"]] for m in miembros if m["type"] == "way" and not m["role"]]
    nudos = []
    for i, via in enumerate(vias):
        ids = via["nodes"]
        if not i:
            if ids[0] in vias[1]["nodes"]:
                ids = ids[::-1]
            nudos.extend(ids)
        elif ids[0] == nudos[-1]:
            nudos.extend(ids[1:])
        elif ids[-1] == nudos[-1]:
            nudos.extend(ids[-2::-1])
        else:
            raise ValueError(f"Falta una unión en {numero}")
    indices = [nudos.index(p) for p in paradas[desde:]]
    if indices != sorted(set(indices)) or len(nudos) != len(set(nudos)):
        raise ValueError("Revisar los andenes de la línea del Bidasoa")
    eje = LineString([punto(n) for n in nudos[indices[0] : indices[-1] + 1]])
    cruce = eje.intersection(limite)
    if cruce.geom_type != "Point" or cruce.is_empty:
        raise ValueError("No hay un único cruce de frontera")
    espana = substring(eje, 0, eje.project(cruce))
    if abs(eje.length - espana.length - 355.78) > 0.1:
        raise ValueError("La cabecera de Hendaia debe quedar fuera de España")
    return espana, [(nombre(n), Point(punto(n))) for n in paradas[desde:-1]], cruce


def recorrido(archivo, pasaia):
    limite = frontera(archivo)
    directo, ida, p = sentido(archivo, 10025269, False, limite)
    eje, vuelta, q = sentido(archivo, 10025159, True, limite)
    if p.distance(q) > 0.1 or eje.hausdorff_distance(directo) > 10:
        raise ValueError("Revisar la separación entre las vías del Topo")
    if (round(eje.length), round(directo.length)) != (13516, 13501):
        raise ValueError("Revisar la longitud en cada sentido hasta el límite del Bidasoa")
    if pasaia.distance(vuelta[0][1]) > 0.1:
        raise ValueError("La prolongación no enlaza con la E1 en Pasaia")
    datos = []
    for clave, (nombre, a), (_, b) in zip(CLAVES, vuelta, ida, strict=True):
        if a.distance(b) > 55 or eje.distance(a) > 0.1:
            raise ValueError(f"Revisar los dos andenes de {nombre}")
        datos.append(("ETS-" + clave, nombre, a))
    return eje, datos[1:] + [(LIMITE, "Frontera del Bidasoa", q)]
