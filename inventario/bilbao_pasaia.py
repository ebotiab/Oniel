"""E1 interurbana entre Bilbao y Pasaia. Trazado de referencia en sentido Bilbao."""

import csv
import gzip
import json
from xml.etree import ElementTree

import shapely
from shapely import LineString, Point

from eje_atlantico import TO_GRID

CLAVES = """2597 2641 2577 2617 2609 2663 2639 2591 2646 2598 2661 2620 2587 2637 2606 2618 2603 2600 2655 2666 2602 2627 2594 2635 2656 2619 2640 2622 2658 2626 2650 2633 2613 2604 2664 2584 2592 2653 2651 2647 2621 2803 2804 2802 2590 2608 2648 2624 2631 2667""".split()
SECTORES = "z0 z1 q1 p1 u2 u3 u4 u5 u6 q3 t2 t3 t4 t5 t6 t7 q7".split()


def fila(archivo, numero):
    with gzip.open(archivo("osm-e1-" + str(numero)), "rt", encoding="utf-8") as f:
        lista = json.load(f)["elements"]
    objetos = {(e["type"], e["id"]): e for e in lista}
    servicio = objetos["relation", numero]
    if (servicio["tags"]["route"], servicio["tags"]["ref"]) != ("train", "E1"):
        raise ValueError("No corresponde a la E1")
    secuencia = []
    paradas = []
    vias = []
    for item in servicio["members"]:
        if item["role"].startswith("stop"):
            paradas.append(item["ref"])
        if item["type"] != "way" or item["role"] not in ("", "forward", "backward"):
            continue
        via = objetos["way", item["ref"]]
        tags = via["tags"]
        if [tags[k] for k in ("railway", "gauge", "electrified", "voltage")] != [
            "narrow_gauge",
            "1000",
            "contact_line",
            "1500",
        ]:
            raise ValueError(f"Vía distinta en la E1 {via['id']}")
        vias.append(via["id"])
        ids = via["nodes"]
        if not secuencia:
            if paradas[0] == ids[-1]:
                ids = ids[::-1]
            if paradas[0] != ids[0]:
                raise ValueError("Revisar el extremo inicial de la E1")
            secuencia.extend(ids)
        elif ids[0] == secuencia[-1]:
            secuencia.extend(ids[1:])
        elif ids[-1] == secuencia[-1]:
            secuencia.extend(ids[-2::-1])
        else:
            raise ValueError(f"Corte de vía antes de {via['id']}")
    if len(paradas) != 50 or len(set(vias)) != len(vias) or len(vias) != 477:
        raise ValueError("Cambian las paradas o vías de la E1")
    paradas_via = set(paradas)
    if (
        len(secuencia) != len(set(secuencia))
        or [i for i in secuencia if i in paradas_via] != paradas
        or secuencia[-1] != paradas[-1]
    ):
        raise ValueError("No coinciden el orden de parada y el de las vías")

    def posicion(k):
        n = objetos["node", k]
        return TO_GRID(n["lon"], n["lat"])

    eje = LineString([posicion(k) for k in secuencia])
    if not eje.is_simple:
        raise ValueError("Revisar bucle en la E1")
    return eje, [Point(posicion(k)) for k in paradas], set(vias)


def comprobar_ign(archivo, linea):
    enlaces = {}
    for zona in SECTORES:
        with gzip.open(archivo("ign-e1-" + zona)) as f:
            raiz = ElementTree.parse(f).getroot()
        if raiz.attrib["numberMatched"] != raiz.attrib["numberReturned"]:
            raise ValueError("Consulta incompleta en la red del IGN")
        for t in raiz.findall(".//{*}RailwayLink"):
            clave = t.findtext(".//{*}localId")
            pos = list(map(float, t.findtext(".//{*}posList").split()))
            g = LineString([TO_GRID(x, y) for y, x in zip(pos[::2], pos[1::2], strict=True)])
            if clave in enlaces and not g.equals(enlaces[clave]):
                raise ValueError(f"Secciones distintas con el mismo código {clave}")
            enlaces[clave] = g
    red = shapely.STRtree(list(enlaces.values()))
    puntos = shapely.line_interpolate_point(linea, range(0, int(linea.length), 25))
    dist = shapely.distance(red.geometries.take(red.nearest(puntos)), puntos)
    if (len(enlaces), len(dist), int((dist <= 25).sum())) != (904, 4717, 4642) or max(dist) > 147:
        raise ValueError("Revisar diferencias entre IGN y la E1")
    return dist


def recorrido(archivo, base):
    datos = base / "registro/euskotren-375/estaciones-e1.tsv"
    with datos.open(encoding="utf-8") as f:
        nombres = {t["id"].split(":")[3]: t["estación"] for t in csv.DictReader(f, delimiter="\t")}
    if nombres.keys() != set(CLAVES):
        raise ValueError("Revisar el catálogo de estaciones de la E1")
    directo, puntos, vias = fila(archivo, 7353798)
    otro, regreso, inversas = fila(archivo, 7353812)
    eje = otro.reverse()
    if (round(directo.length), round(eje.length), len(vias & inversas)) != (117918, 117904, 308):
        raise ValueError("Revisar la referencia de la E1")
    # El visor se mide de Matiko a Pasaia. Aquí se usa el recorrido
    # contrario y se invierte su orden para compartir la orientación.
    if directo.hausdorff_distance(eje) > 12.6:
        raise ValueError("Separación entre los dos sentidos en la E1")
    filas = list(zip(CLAVES, puntos, reversed(regreso), strict=True))
    for k, p, q in filas:
        if p.distance(q) > 34 or abs(eje.project(q) - directo.project(p)) > 31:
            raise ValueError(f"Revisar la parada {k} de la E1")
    comprobar_ign(archivo, eje)
    return eje, [("ETS-" + k, nombres[k], q) for k, _, q in filas]
