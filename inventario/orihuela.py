"""Dos vías de la 046 en Monforte y dos anchos de Orihuela a Beniel."""

import gzip
import json

from shapely import LineString, Point
from shapely.ops import linemerge, substring

from albacete import comprobar_ancho
from altsasu import comprobar_estado, operativa
from guadarrama import troncales
from pertus import TO_GRID
from sagunt import seguir

MONFORTE = "130460010"
CALLOSA = "130460040"
ESTANDAR = "130460050"
IBERICO = "033360020"
CARMEN = "133540030"
LAV = "lav-monforte-murcia"
COSTA = "alicante-elx-murcia"
SALIDA = LAV + ":bif-murcia:bif-vinalopo"
FINAL = LAV + ":aguja-el-regueron:murcia-del-carmen"
CHINCHILLA = "chinchilla-murcia:murcia-mercancias:murcia-del-carmen"

# Longitud de los identificadores según la provincia de cada arco.
U_ORIHUELA = ("30000002197", "30000002198", "30000002196")
I_ORIHUELA = ("30000002183", "30000002018", "30000000325")
U_BENIEL = (
    "30000002195",
    "30000002194",
    "30000002193",
    "30000002192",
    "30000000192",
    "30000000101",
    "300000000625",
    "300000000861",
    "300000000863",
)
I_BENIEL = (
    "30000000765",
    "30000001640",
    "30000001214",
    "30000000754",
    "30000000459",
    "30000000002",
    "300000000031",
    "300000000862",
    "300000000487",
)


def leer(archivo, clave):
    return json.loads(gzip.decompress(archivo(clave).read_bytes()))


def via(archivo, numero, linea, ancho):
    datos = leer(archivo, f"osm-046-reg-{numero}")["elements"]
    (tramo,) = [t for t in datos if t["type"] == "way"]
    tags = tramo["tags"]
    if (
        tramo["id"] != numero
        or tags.get("ref") != linea
        or tags.get("railway") != "rail"
        or tags.get("service")
        or tags.get("gauge") != str(ancho)
    ):
        raise ValueError(f"Vía sin identificar en {linea}: {numero}")
    nodos = {n["id"]: n for n in datos if n["type"] == "node"}
    puntos = [nodos[i] for i in tramo["nodes"]]
    if linea == "354" and puntos[-1].get("tags", {}).get("railway") != "buffer_stop":
        raise ValueError("Revisar la topera del ancho estándar en Murcia")
    return LineString([TO_GRID(n["lon"], n["lat"]) for n in puntos])


def unir(arcos):
    union = linemerge(arcos)
    if not isinstance(union, LineString) or not union.is_simple:
        raise ValueError("Discontinuidad en el itinerario de la 046 o la 336")
    return union if union.coords[0][0] > union.coords[-1][0] else union.reverse()


def distintas(standard, iberica):
    if (
        not 6077 < standard.length < 6078
        or not 6076 < iberica.length < 6077
        or standard.distance(iberica) < 3.2
        or not seguir(standard, iberica, 6)
        or not seguir(iberica, standard, 6)
    ):
        raise ValueError("Cruce o separación imprevistos entre Orihuela y Beniel")


def contraste(archivo, seccion, estaciones):
    anchos = leer(archivo, "ign-046-reg-anchos")
    estados = leer(archivo, "ign-046-reg-estados")
    if len(anchos) != 43 or anchos.keys() != estados.keys():
        raise ValueError("Falta comprobar el ancho o estado de un tramo del IGN")

    def obtener(lugar, arcos, ancho):
        ids = ["FFCC_TR" + x for x in arcos]
        for k in ids:
            comprobar_ancho(anchos[k], k, ancho)
            operativa(estados[k], k)
        return troncales(archivo("ign-046-" + lugar), ids)

    # El gestor representa una de las dos vías de la bifurcación, el mapa la otra.
    # Ambas son de la 046. La 042 continúa al este en dirección a Alicante.
    a, b, c, d, alicante = obtener(
        "monforte",
        ("30000001048", "30000001212", "30000002160", "30000002161", "30000000506"),
        1435,
    )
    sur = unir([a, b]).reverse()
    norte = unir([c, d]).reverse()
    adif = seccion(MONFORTE)
    if (
        sur.coords[0] != norte.coords[0]
        or not 63 < Point(sur.coords[0]).distance(Point(adif.coords[0])) < 64
        or not seguir(substring(sur, 64, sur.length), adif, 2)
        or not 44 < norte.hausdorff_distance(sur) < 45
        or Point(norte.coords[-1]).distance(Point(sur.coords[-1])) > 14
        or Point(norte.coords[-1]).distance(alicante) < 150
    ):
        raise ValueError("Revisar la bifurcación de Murcia en Monforte")
    for lado, numeros in ((sur, (233666173, 209736951)), (norte, (209736932, 89400598))):
        eje = unir([via(archivo, n, "046", 1435) for n in numeros]).reverse()
        if not seguir(substring(lado, 140, 1300), eje, 2):
            raise ValueError("Revisar las dos vías de la 046 en Monforte")

    (tunel,) = obtener("callosa", ("30000001265",), 1435)
    if not seguir(tunel, seccion(CALLOSA), 6):
        raise ValueError("La curva de Callosa no corresponde al túnel de Adif")
    for numero in (168558960, 448188691):
        bocas = via(archivo, numero, "046", 1435)
        if any(Point(tunel.coords[i]).distance(Point(bocas.coords[i])) > 7 for i in (0, -1)):
            raise ValueError("Bocas de túnel distintas en Callosa")

    resultado = {MONFORTE: norte, CALLOSA: tunel}
    for clave, mm, orihuela, beniel, osm in (
        (ESTANDAR, 1435, U_ORIHUELA, U_BENIEL, (503046534, 1228525621)),
        (IBERICO, 1668, I_ORIHUELA, I_BENIEL, (503046533, 194546290)),
    ):
        eje = unir(obtener("orihuela", orihuela, mm) + obtener("beniel", beniel, mm))
        adif = seccion(clave)
        if clave == IBERICO:
            eje = eje.reverse()
        if eje.hausdorff_distance(adif) > (9 if clave == ESTANDAR else 19) or any(
            Point(eje.coords[i]).distance(Point(adif.coords[i])) > 5 for i in (0, -1)
        ):
            raise ValueError(f"Extremos sin correspondencia en {clave}")
        for numero in osm:
            linea = via(archivo, numero, "046" if clave == ESTANDAR else "336", mm)
            if not any(seguir(x, eje, 1.5) for x in (linea, linea.reverse())):
                raise ValueError(f"Vía de {mm} mm sin identificar en {clave}")
        resultado[clave] = eje
    distintas(resultado[ESTANDAR], resultado[IBERICO].reverse())

    # La estación ya está en servicio. El IGN todavía tiene dos arcos en obras.
    # El punto de unión de las secciones de Adif se contrasta con su dependencia.
    for sufijo in ("300000000032", "300000000174"):
        k = "FFCC_TR" + sufijo
        comprobar_estado(estados[k], k, "underConstruction")
    fin = Point(seccion(CARMEN).coords[-1])
    terminal = via(archivo, 805959550, "354", 1435)
    if (
        not fin.equals(Point(seccion("033200070").coords[-1]))
        or estaciones["61200"].distance(fin) > 20
        or not 56 < terminal.distance(fin) < 60
        or not seguir(terminal, seccion(CARMEN), 14)
    ):
        raise ValueError("Extremo de la 354 sin correspondencia en Murcia del Carmen")
    return resultado


def bifurcacion(spans, tramo, eje, seccion):
    if tramo is None or eje is None or len(spans) != 2:
        return None
    primero, segundo = spans
    # Solo se acepta el hueco interior en la zona donde se siguen las dos vías
    # desde antes hasta después de su máxima separación.
    desde, hasta = primero[1], segundo[0]
    if (
        primero[0]
        or segundo[1] != seccion.length
        or not 200
        < desde * seccion.path.length / seccion.length
        < hasta * seccion.path.length / seccion.length
        < 1100
        or not seguir(substring(eje, 100, 1250), tramo, 2)
        or not seguir(substring(seccion.path, 200, 1100), eje, 45)
        or Point(tramo.coords[-1]).distance(Point(seccion.path.coords[-1])) > 35
    ):
        return None
    return {
        "desde_m": desde,
        "hasta_m": hasta,
        "fuente": "ign-046-monforte",
        "contraste": "ign-046-reg-anchos",
        "ancho_mm": 1435,
        "tramo": SALIDA,
    }


def anden(entrada, llegada, referencia):
    """Desde el punto de viajeros hasta el límite común de las líneas 320 y 354."""
    if entrada is None or llegada is None:
        return None
    a, b = Point(entrada.coords[-1]), Point(llegada.coords[-1])
    extremo = Point(referencia.coords[-1])
    if (
        a.distance(b) > 14
        or a.distance(Point(TO_GRID(-1.1305891, 37.9745063))) > 14
        or b.distance(Point(TO_GRID(-1.1305891, 37.9745063))) > 1
        or llegada.distance(extremo) > 1
    ):
        return None
    zona = substring(llegada, llegada.length, llegada.project(extremo))
    if not 87 < zona.length < 89 or not seguir(zona, referencia, 2.1):
        return None
    return CHINCHILLA, zona
