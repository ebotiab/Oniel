"""Línea 100. Vías de paso de Chamartín y bifurcación de Pinar de las Rozas."""

import gzip
import json

from shapely import LineString, Point
from shapely.ops import substring

from albacete import comprobar_ancho
from altsasu import operativa
from guadarrama import troncales
from pertus import TO_GRID
from principe_pio import union
from travesia_madrid import RECOLETOS, desvio, ramal, via

LINEA = "madrid-avila-valladolid"
SALIDA = LINEA + ":madrid-chamartin:madrid-ramon-y-cajal"
ENTRADA = LINEA + ":pitis:pinar-de-las-rozas"
CONTINUA = LINEA + ":pinar-de-las-rozas:las-matas"
CHA, PITIS, PINAR = "011000010", "011000025", "011000040"
ANDEN = (3589, 3590, 3572, 2075)
NORTE = (5, 2619, 2099, 3182, 413, 3518, 3099, 3505)
SUR = (-2633, -1339, -2411, -1462, -1865, -3512, -3506, -1778)
AGUJA = Point(TO_GRID(-3.8834933, 40.5256476))


def ign(archivo, zona, atributos, arcos):
    numeros = [abs(n) for n in arcos]
    claves = [f"FFCC_TR28{n:010}" for n in numeros]
    ejes = troncales(archivo("ign-100-" + zona), claves)
    for nombre, revisar in [
        ("estados", operativa),
        ("anchos", lambda fila, k: comprobar_ancho(fila, k, 1668)),
    ]:
        fichero = archivo(f"ign-100-{atributos}-{nombre}")
        filas = json.loads(gzip.decompress(fichero.read_bytes()))
        if set(filas) != set(claves):
            raise ValueError(f"Cobertura de {nombre} entre Chamartín y Pinar")
        for k in claves:
            revisar(filas[k], k)
    return dict(zip(numeros, ejes, strict=True))


def general(archivo, numero):
    return via(lambda k: archivo(k.replace("900-reg", "100-reg")), numero)


def chamartin(archivo, seccion):
    anden = ramal(ign(archivo, "cha", "cha", ANDEN), *ANDEN)
    diez = via(archivo, 1132590446)
    ramificacion = general(archivo, 837621837)
    # La aguja intermedia comunica la vía 10 con la salida al norte. La otra
    # punta de la aguja lleva a la vía 100 de la estación, con topera.
    elementos = json.loads(gzip.decompress(archivo("osm-100-reg-837621836").read_bytes()))[
        "elements"
    ]
    (apartadero,) = [p for p in elementos if p["type"] == "way"]
    if (
        apartadero["id"] != 837621836
        or apartadero["tags"].get("service") != "siding"
        or apartadero["tags"].get("railway:track_ref") != "100"
        or apartadero["nodes"][0] != 6943597959
        or apartadero["nodes"][-1] != 10560505590
        or not any(
            p["id"] == 10560505590 and p.get("tags", {}).get("railway") == "buffer_stop"
            for p in elementos
        )
        or len(ramificacion.coords) != 3
        or ramificacion.coords[1] != diez.coords[0]
    ):
        raise ValueError("Revisar el desvío 10560524312 de Chamartín")
    salida = union(
        [
            diez,
            LineString(ramificacion.coords[:2]),
            *[general(archivo, k) for k in (741727710, 1151646791, 361572981, 310742894)],
        ]
    )
    if salida.coords[0] != diez.coords[-1]:
        salida = salida.reverse()
    origen = Point(seccion(RECOLETOS).coords[-1])
    v68 = seccion(CHA)
    hasta = v68.project(Point(salida.coords[-1]))
    referencia = substring(salida, salida.project(origen), salida.length)
    if (
        not 403 < anden.length < 405
        or desvio(anden, v68) > 3
        or not 36 < salida.distance(Point(anden.coords[0])) < 37
        or not 79 < salida.project(origen) < 80
        or not 1052 < hasta < 1053
        or not 1077 < hasta / v68.length * 6208 < 1078
        or v68.distance(Point(salida.coords[-1])) > 5
        or not 40 < desvio(referencia, v68) < 41
    ):
        raise ValueError("Vías de paso entre Chamartín y Ramón y Cajal")
    return referencia


def vias(archivo, numeros):
    via_osm = union([general(archivo, n) for n in numeros])
    return via_osm if via_osm.coords[0][1] < via_osm.coords[-1][1] else via_osm.reverse()


def las_matas(archivo, seccion):
    """El escape es un enlace real entre las dos vías de la plataforma."""
    datos = json.loads(gzip.decompress(archivo("osm-100-reg-1227678077").read_bytes()))
    (tramo,) = [p for p in datos["elements"] if p["type"] == "way"]
    puntos = {p["id"]: p for p in datos["elements"] if p["type"] == "node"}
    tags = tramo["tags"]
    if (
        tramo["id"] != 1227678077
        or (tags.get("railway"), tags.get("service"), tags.get("gauge"))
        != ("rail", "crossover", "1668")
        or (tramo["nodes"][0], tramo["nodes"][-1]) != (11384559998, 11384559999)
        or any(
            puntos[n].get("tags", {}).get("railway") != "switch" for n in (11384559998, 11384559999)
        )
    ):
        raise ValueError("Revisar el escape al norte de Las Matas")
    escape = LineString([TO_GRID(puntos[n]["lon"], puntos[n]["lat"]) for n in tramo["nodes"]])
    antes = general(archivo, 1123844434)
    despues = general(archivo, 1123844435)
    acceso = union(
        [
            general(archivo, 361572987),
            general(archivo, 204336891),
            general(archivo, 204188157),
            LineString(antes.coords[:5]),
            escape,
            LineString(despues.coords[5::-1]),
        ]
    )
    if acceso.coords[0] != AGUJA.coords[0]:
        acceso = acceso.reverse()
    v68 = union([seccion("011000050"), seccion("011000060")])
    if (
        acceso.coords[0] != AGUJA.coords[0]
        or not 86 < escape.length < 87
        or not 3916 < acceso.length < 3918
        or desvio(acceso, v68) > 3.2
        or desvio(escape, v68) > 2.5
        or desvio(general(archivo, 102855259), v68) > 2
    ):
        raise ValueError("Revisar el paso por Las Matas")
    return acceso


def pinar(archivo, seccion):
    las_matas(archivo, seccion)
    arcos = ign(archivo, "pin", "reg", NORTE + SUR)
    norte = ramal(arcos, *NORTE)
    sur = ramal(arcos, *SUR)
    norte_osm = vias(
        archivo, (1123844432, 40989603, 1123844433, 93811366, 93811301, 170451778, 361572987)
    )
    sur_osm = vias(
        archivo,
        (1132593946, 23651008, 322844124, 322844125, 27561833, 361572982, 170451772, 204487958),
    )
    pitis = seccion(PITIS)
    final = seccion(PINAR)
    enlace = Point(norte.coords[0])
    fin = Point(final.coords[-1])
    inicio = pitis.project(enlace)
    if (
        norte.coords[0] != sur.coords[0]
        or pitis.coords[-1] != final.coords[0]
        or pitis.distance(enlace) > 0.5
        or round(inicio / pitis.length * 12992) != 11650
        or Point(arcos[1339].coords[0]).distance(Point(pitis.coords[-1])) > 0.5
        or desvio(sur, union([pitis, final])) > 2.2
        or not 280 < desvio(sur, norte) < 282
        or desvio(
            substring(norte, norte.project(Point(norte_osm.coords[0])), norte.length), norte_osm
        )
        > 6
        or desvio(substring(sur, sur.project(Point(sur_osm.coords[0])), sur.length), sur_osm) > 2
        or not 3356 < norte.project(fin) < 3357
        or not 31 < norte.distance(fin) < 32
        or Point(general(archivo, 170451778).coords[-1]).distance(AGUJA) > 0.02
        or Point(general(archivo, 361572987).coords[0]).distance(AGUJA) > 0.02
        or not 142 < norte.distance(AGUJA) < 143
    ):
        raise ValueError("Separar la vía de Pitis de la bifurcación hacia Las Rozas")
    # El corte equivalente a B9701 está al final del arco 5. Conservar los
    # metros de V68 en cada sección y contar una sola vez la plataforma.
    return {
        CHA: chamartin(archivo, seccion),
        PITIS: arcos[5],
        PINAR: substring(norte, arcos[5].length, norte.project(fin)),
    }
