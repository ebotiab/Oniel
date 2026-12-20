"""Cruce de las secciones de Adif con las troncales de la IGR-RT del IGN."""

import gzip
import json

from shapely import Point
from shapely.ops import substring

import salida_avila
from altsasu import COMUNES as ALTSASU
from guadarrama import troncales
from pertus import TO_GRID

# La sección 120540050 continúa por 1030. La vecina 1860 llega a la misma
# bifurcación por el baipás y se comprueba por separado en la 120500100.
# Las dos últimas ventanas son independientes. Entre ambas hay otra vía en
# túnel y dos tramos a cielo abierto que no necesitan cambiar de geometría.
VENTANAS = (
    ("moncasi", "120500100", 50, (92, 1554), 2487, 2),
    ("canal-imperial", "120540050", 50, (643, 427, 1538, 797, 1030), 3308, 2),
    ("canal-imperial", "120500100", 50, (1860,), 1802, 4),
    ("torres-sanui", "120560010", 25, (133, 217, 339, 86, 1), 2068, 1),
    ("artesa-lleida", "120560030", 25, (314, 417), 3615, 3),
    ("espluga-camp", "120500178", 43, (1070,), 2055, 1),
    ("espluga-camp", "120500178", 43, (631,), 2109, 1),
)


def contrastar_rama(path, seccion, provincia, enlaces, metros, margen):
    ids = [f"FFCC_TR{provincia}{numero:010d}" for numero in enlaces]
    tramos = troncales(path, ids)
    anterior = None
    for eje in tramos:
        a, b = sorted(seccion.project(Point(eje.coords[i])) for i in [0, -1])
        if b <= a or substring(seccion, a, b).hausdorff_distance(eje) > margen:
            raise ValueError(f"Revisar el trazado de {enlaces} en la 050 y sus accesos")
        if anterior is not None and abs(a - anterior) > 1:
            raise ValueError(f"Discontinuidad en el enlace {enlaces} de la IGR-RT")
        anterior = b
    if abs(sum(e.length for e in tramos) - metros) > 2:
        raise ValueError(f"Revisar la longitud de los enlaces {enlaces}")
    return tramos


def accesos_050(archivo, seccion):
    for nombre, clave, *datos in VENTANAS:
        contrastar_rama(archivo("ign-050-" + nombre), seccion(clave), *datos)


# Cada fila contiene la sección de la directa, la del ramal, el extremo de
# ambas y las agujas en las dos vías, en orden desde ese extremo. Las
# longitudes hasta la primera aguja se miden en la escala propia de cada
# sección. En la unión de intervalos se adopta la escala del ramal.
# La clasificación de los patrones se hace después, sin consultar el mapa.
COMUNES = (
    ("120500100", "120540010", False, 1118516680, 356425846, 20886, 10408, 77, 77),
    ("120500100", "120540050", True, 1118799600, 355002923, 20886, 4931, 93, 93),
    ("120500150", "120560010", False, 1119048147, 1582811315, 14314, 7363, 70, 67),
    ("120500150", "120560030", True, 1123572689, 457028807, 14314, 6999, 31, 31),
)


def verificar_agujas(archivo, seccion):
    with gzip.open(archivo("osm-050-nodes")) as f:
        nodos = json.load(f)["elements"]
    with gzip.open(archivo("osm-050-ways")) as f:
        vias = json.load(f)["elements"]
    if len(nodos) != 8 or len(vias) != 24 or len({v["id"] for v in vias}) != 24:
        raise ValueError("Revisar las vías del entorno de las ocho agujas")
    puntos = {
        x["id"]: Point(TO_GRID(x["lon"], x["lat"]))
        for x in nodos
        if x["type"] == "node" and x["tags"].get("railway") == "switch"
    }
    for directa, rama, fin, primera, otra, largo, desvio, m, n in COMUNES:
        for nodo in (primera, otra):
            refs = sorted(
                v["tags"]["ref"]
                for v in vias
                if nodo in (v["nodes"][0], v["nodes"][-1])
                and v["tags"].get("railway") == "rail"
                and v["tags"].get("gauge") == "1435"
            )
            if refs != ["050", "050", rama[2:5]] or nodo not in puntos:
                raise ValueError(f"Revisar la aguja {nodo} de la {rama}")
        a, b = seccion(directa), seccion(rama)
        if fin:
            a, b = a.reverse(), b.reverse()
        p = puntos[primera]
        if (
            max(a.distance(p), b.distance(p), a.distance(puntos[otra])) > 4
            or a.project(p) >= a.project(puntos[otra])
            or round(largo * a.project(p) / a.length) != m
            or round(desvio * b.project(p) / b.length) != n
            or substring(a, 0, a.project(p)).hausdorff_distance(substring(b, 0, b.project(p))) > 5
        ):
            raise ValueError(f"Revisar el tramo común de {directa} y {rama}")


SOLAPES = (
    tuple(
        (directa, rama, fin, largo, desvio, m, n)
        for directa, rama, fin, _, _, largo, desvio, m, n in COMUNES
    )
    + ALTSASU
)


def sin_repetir(intervalos):
    """Expresa una sola vez la plataforma entre la dependencia y la primera aguja."""
    for clave, a, b in intervalos:
        if not 0 <= a < b:
            raise ValueError(f"Intervalo no válido en {clave}")
        if clave == salida_avila.AVILA:
            yield from salida_avila.intervalo_100(a, b)
            continue
        for directa, rama, fin, largo, desvio, m, n in SOLAPES:
            if clave != directa:
                continue
            if not 0 <= a < b <= largo:
                raise ValueError(f"Intervalo fuera de la directa {clave}")
            if fin:
                if b <= largo - m:
                    continue
                x = max(a, largo - m)
                inicio = desvio - round((largo - x) * n / m)
                fin_comun = desvio - round((largo - b) * n / m)
                if inicio < fin_comun:
                    yield rama, inicio, fin_comun
                b = x
            else:
                if a >= m:
                    continue
                x = min(b, m)
                inicio, fin_comun = round(a * n / m), round(x * n / m)
                if inicio < fin_comun:
                    yield rama, inicio, fin_comun
                a = x
            if a == b:
                break
        if a != b:
            yield clave, a, b


# nombre del baipás, extremo, aguja, tramo común de la 050, ramal de
# estación y posición comprobada con los nodos de OSM del 19 de diciembre.
EXTREMOS = {
    "120500100": (
        "baipas-zaragoza",
        "bif-moncasi",
        "bif-canal-imperial",
        ("bif-plasencia-de-jalon", "bif-cambiador-zaragoza", (-1.0270992, 41.6346471)),
        ("bujaraloz", "bif-huesca", (-0.7975476, 41.5731304)),
    ),
    "120500150": (
        "baipas-lleida",
        "bif-les-torres-de-sanui",
        "bif-artesa-de-lleida",
        ("ballobar", "lleida-pirineus", (0.5471437, 41.6254372)),
        ("l-espluga-de-francoli", "lleida-pirineus", (0.6936374, 41.5652217)),
    ),
}


def cabecera_comun(principal, ramal, directa, punto, aguja):
    # Las tres geometrías deben coincidir en la aguja. Se devuelve solo la
    # parte ya dibujada dentro de la sección, desde el marcador de Adif.
    if principal is None or ramal is None or directa is None:
        return None
    union = [Point(v.coords[i]) for v, i in ((principal, -1), (ramal, 0), (directa, 0))]
    if (
        max(p.distance(aguja) for p in union) > 1
        or max(p.distance(q) for p in union for q in union) > 1
    ):
        return None
    desde = principal.project(punto)
    if principal.distance(punto) > 5 or not 0 < principal.length - desde < 100:
        return None
    return substring(principal, desde, principal.length)


def comunes_publicados(clave, eje, rutas, ramales):
    nombre, origen, destino, entrada, salida = EXTREMOS[clave]
    paso = rutas.get(f"{nombre}:{origen}:{destino}")
    if not paso:
        return []
    partes = []
    for fin, (tramo, rama, xy) in enumerate((entrada, salida)):
        comun = f"{destino}:{tramo}" if fin else f"{tramo}:{origen}"
        acceso = f"{rama}:{destino}" if fin else f"{origen}:{rama}"
        k = f"lav-madrid-barcelona:{comun}"
        if not fin and clave == "120500100" and k not in ramales:
            # La instantánea de partida aún llamaba cambiador al nodo de la 050.
            # Exigimos la misma triple coincidencia en Moncasi en ambas versiones.
            k = f"lav-madrid-barcelona:cambiador-plasencia-de-jalon:{origen}"
        via = ramales.get(k)
        acceso = ramales.get(f"lav-madrid-barcelona:{acceso}")
        if via is None or acceso is None:
            continue
        cabecera = cabecera_comun(
            via.reverse() if fin else via,
            acceso.reverse() if fin else acceso,
            paso.reverse() if fin else paso,
            Point(eje.coords[-1 if fin else 0]),
            Point(TO_GRID(*xy)),
        )
        if cabecera is not None:
            partes.append((k, cabecera))
    return partes
