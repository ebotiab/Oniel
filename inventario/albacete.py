"""Separación de las dos plataformas de Albacete por ancho y continuidad."""

import gzip
import json
from hashlib import sha256
from xml.etree import ElementTree

from shapely import LineString, Point
from shapely.ops import linemerge, substring

from guadarrama import troncales
from pertus import TO_GRID

# Por sección de V68, longitud de control de la geometría proyectada
# y códigos de los enlaces del IGN en orden. Los metros de inventario se
# toman siempre del catálogo de Adif. Los códigos conservan el prefijo provincial.
TRONCALES = {
    "130420020": (
        35029,
        [
            "20000000233",
            "20000000212",
            "20000000197",
            "20000000022",
            "20000000070",
            "20000000130",
            "20000000255",
            "20000000028",
            "20000000476",
            "20000000214",
            "20000000174",
            "20000000478",
        ],
    ),
    "130420030": (
        16040,
        [
            "20000000478",
            "20000000499",
            "20000000488",
            "20000000489",
            "20000000483",
            "20000000479",
            "20000000182",
            "20000000036",
        ],
    ),
    "130420040": (
        36530,
        [
            "20000000036",
            "20000000239",
            "20000000191",
            "20000000057",
            "20000000160",
            "20000000177",
            "20000000400",
            "20000000401",
            "20000000104",
            "20000000105",
            "20000000194",
            "20000000154",
            "20000000248",
            "20000000017",
            "20000000502",
            "20000000011",
            "20000000035",
            "20000000204",
            "20000000137",
            "20000000249",
            "20000000200",
            "20000000402",
            "20000000403",
            "20000000404",
            "20000000198",
        ],
    ),
    "130420050": (
        36550,
        [
            "20000000198",
            "20000000411",
            "20000000416",
            "20000000417",
            "20000000418",
            "20000000419",
            "20000000077",
            "20000000086",
            "20000000221",
            "20000000044",
            "20000000420",
            "20000000421",
            "20000000196",
            "20000000289",
            "20000000098",
            "20000000047",
            "20000000061",
            "20000000422",
            "20000000423",
            "20000000262",
            "20000000424",
            "20000000425",
            "20000000240",
            "20000000132",
            "20000000237",
            "20000000426",
            "20000000427",
            "20000000428",
            "20000000429",
            "20000000108",
            "20000000430",
            "20000000431",
            "20000000432",
            "20000000433",
            "20000000434",
            "20000000435",
            "20000000006",
            "20000000266",
            "20000000056",
            "20000000436",
            "20000000437",
            "20000000438",
            "20000000439",
            "20000000226",
            "20000000026",
            "20000000286",
            "20000000440",
            "20000000441",
            "20000000790",
            "20000000157",
            "20000000151",
            "20000000170",
            "20000000254",
        ],
    ),
    "130420060": (
        8696,
        [
            "20000000254",
            "30000000070",
            "30000001827",
            "30000000209",
            "30000002168",
            "30000002052",
            "30000001316",
            "30000000126",
            "30000000100",
            "30000000710",
            "30000000189",
            "30000000882",
        ],
    ),
    "130420090": (
        26397,
        [
            "30000002107",
            "30000001229",
            "30000001478",
            "30000000230",
            "30000000258",
            "30000001646",
            "30000000349",
            "30000000084",
            "30000001586",
            "30000000761",
            "30000001541",
            "30000000728",
            "30000000837",
            "30000000730",
            "30000000389",
            "30000000923",
            "30000001708",
            "30000001292",
            "30000001675",
            "30000001872",
            "30000001844",
            "30000001853",
            "30000000329",
            "30000001287",
            "30000000528",
            "30000001604",
            "30000000462",
            "30000000729",
            "30000001050",
            "30000001161",
            "30000001194",
            "30000000467",
            "30000000806",
            "30000001706",
            "30000000774",
            "30000000630",
            "30000001563",
            "30000001584",
            "30000000087",
        ],
    ),
    "130420110": (
        20467,
        [
            "30000000017",
            "30000001198",
            "30000000825",
            "30000001821",
            "30000001739",
            "30000000871",
            "30000000416",
            "30000001876",
            "30000000224",
            "30000001800",
            "30000001003",
            "30000001128",
            "30000002078",
            "30000001603",
            "30000002061",
            "30000001153",
            "30000000835",
            "30000000125",
            "30000002051",
            "30000000387",
            "30000001866",
            "30000001770",
            "30000000441",
            "30000001472",
            "30000000412",
            "30000000726",
            "30000000405",
            "30000000149",
            "30000000222",
            "30000001500",
            "30000001066",
            "30000000674",
            "30000000322",
            "30000000505",
            "30000000863",
            "30000000062",
            "30000001228",
            "30000001989",
            "30000001203",
        ],
    ),
    "033000186": (
        18900,
        [
            "20000000058",
            "20000000114",
            "20000000039",
            "20000000225",
            "20000000025",
            "20000000332",
            "20000000063",
            "20000000336",
            "20000000202",
        ],
    ),
}
BIFURCACION = "130420010"
CONVENCIONAL = "033000186"
ALACANT = "033300055"
LINEAS = {
    k: "alcazar-albacete" if k == CONVENCIONAL else "lav-albacete-alicante"
    for k in (*TRONCALES, BIFURCACION)
}


LINEAS[ALACANT] = "valencia-xativa-alicante"


def comprobar_ancho(fila, enlace, ancho):
    xml = fila["gml"].encode()
    if sha256(xml).hexdigest() != fila["sha256"]:
        raise ValueError(f"Ha cambiado la respuesta de ancho de {enlace}")
    root = ElementTree.fromstring(xml)
    mm = root.find(".//{*}nominalGauge")
    referencia = root.find(".//{*}element").get("{http://www.w3.org/1999/xlink}href")
    ident = root.findtext(".//{*}localId")
    if (
        ident != "ANCH_FC" + enlace.removeprefix("FFCC_TR")
        or not fila["origen"].endswith("ID=TN-RA_NOMINALTRACKGAUGE_" + ident)
        or not referencia.endswith("#TN-RA_RAILWAYLINK_" + enlace)
        or mm is None
        or mm.get("uom") != "mm"
        or mm.text != str(ancho)
    ):
        raise ValueError(f"Revisar el ancho de {enlace}, se esperaban {ancho} mm")


def topera(archivo):
    via = json.loads(gzip.decompress(archivo.read_bytes()))["elements"]
    (tramo,) = [t for t in via if t["type"] == "way"]
    final = tramo["nodes"][0]
    (punto,) = [t for t in via if t["type"] == "node" and t["id"] == final]
    if (
        tramo["id"] != 249579877
        or tramo["tags"]["gauge"] != "1435"
        or tramo["tags"]["ref"] != "042"
        or final != 2561669618
        or punto["tags"]["railway"] != "buffer_stop"
    ):
        raise ValueError("Revisar la cabecera de la vía 2 de Alacant")
    return Point(TO_GRID(punto["lon"], punto["lat"]))


def referencia(seccion, arcos, metros, final=None, estacion=None):
    eje = linemerge(arcos)
    if not isinstance(eje, LineString) or not eje.is_simple:
        raise ValueError("Hay un salto o una bifurcación en la traza de Albacete")
    inicio = Point(seccion.coords[0])
    # En Albacete el cambio de sección de la 042 cae entre andenes.
    # El origen de la 130420030 de V68 está sobre el otro ancho. En la vía
    # de 1.435 mm se exige contacto con el extremo de la sección anterior.
    if estacion is not None:
        if not 70 < estacion.distance(inicio) < 71 or eje.distance(estacion) > 0.1:
            raise ValueError("Revisar el andén de Albacete y los dos anchos")
        inicio = estacion
    fin = Point(seccion.coords[-1]) if final is None else final
    # El extremo este del enlace 1203 del IGN pasa de la topera actual.
    if final is not None and (
        eje.distance(final) > 3.1 or final.distance(Point(seccion.coords[-1])) > 75
    ):
        raise ValueError("Falta el contacto de la topera de Alacant con su vía")
    if max(eje.distance(inicio), eje.distance(fin)) > 40:
        raise ValueError("Se ha desplazado una cabecera de la sección de Adif")
    via = substring(eje, eje.project(inicio), eje.project(fin))
    if abs(via.length - metros) > 1:
        raise ValueError("Ha cambiado la longitud geométrica del eje del IGN")
    return via


def salto_de_carnero(seccion, arcos):
    """Los dos sentidos de la 042 se separan al cruzar la vía de Valencia."""
    este = linemerge(arcos[:3])
    oeste = arcos[3]
    if not isinstance(este, LineString) or not este.is_simple or not 3220 < este.length < 3226:
        raise ValueError("Revisar el paso elevado de la 042")
    if Point(este.coords[0]).distance(Point(seccion.coords[0])) > 1:
        este = este.reverse()
    fin = Point(este.coords[-1])
    if not 3210 < seccion.project(fin) < 3211 or seccion.distance(fin) > 1:
        raise ValueError("Revisar la reunión de los dos sentidos en la bifurcación de Albacete")
    resto = substring(seccion, seccion.project(fin), seccion.length)
    # Se usa el mismo encuentro en ambos extremos. La otra vía coincide
    # con la de Adif. El ramal de la 040 ya se ha separado en este punto.
    if (
        este.boundary.hausdorff_distance(oeste.boundary) > 0.1
        or oeste.hausdorff_distance(substring(seccion, 0, seccion.project(fin))) > 5
    ):
        raise ValueError("La bifurcación de Albacete no coincide con la 042 de Adif")
    return LineString([*este.coords, *list(resto.coords)[1:]])


def via_cinco(archivo, seccion):
    """Desde la bifurcación B6406 hasta la topera de ancho ibérico de Alacant."""
    numeros = (1981, 795, 1838, 1305, 1098, 1397, 934, 1537)
    ids = [f"FFCC_TR3000000{i:04d}" for i in numeros]
    anchos = json.loads(gzip.decompress(archivo("ign-alacant-anchos").read_bytes()))
    if set(ids) != set(anchos):
        raise ValueError("Revisar el catálogo de anchos de la 330")
    for enlace in ids:
        comprobar_ancho(anchos[enlace], enlace, 1668)
    arcos = troncales(archivo("ign-alacant-" + ALACANT), ids)
    eje = linemerge(arcos)
    if not isinstance(eje, LineString) or not eje.is_simple:
        raise ValueError("La vía ibérica de Alacant no es continua")
    elementos = json.loads(gzip.decompress(archivo("osm-alacant-via-5").read_bytes()))["elements"]
    (tramo,) = [t for t in elementos if t["type"] == "way"]
    final = tramo["nodes"][-1]
    (punto,) = [t for t in elementos if t["type"] == "node" and t["id"] == final]
    if (
        tramo["id"] != 1174628807
        or tramo["tags"]["gauge"] != "1668"
        or tramo["tags"]["railway:track_ref"] != "5"
        or final != 2561669605
        or punto["tags"]["railway"] != "buffer_stop"
    ):
        raise ValueError("Revisar la topera de la vía 5 de Alacant")
    inicio = Point(seccion.coords[0])
    fin = Point(TO_GRID(punto["lon"], punto["lat"]))
    # V68 termina pasado el andén y el eje del IGN continúa unos 53 m.
    # Se corta en la topera cuya posición se comprueba sobre la propia vía.
    if (
        Point(eje.coords[0]).distance(inicio) > 0.1
        or eje.distance(fin) > 0.6
        or not 112 < Point(seccion.coords[-1]).distance(fin) < 113
        or not 52 < eje.length - eje.project(fin) < 54
    ):
        raise ValueError("Revisar la entrada y el final de la vía ibérica de Alacant")
    via = substring(eje, eje.project(inicio), eje.project(fin))
    if abs(via.length - 3787.669) > 1:
        raise ValueError("Ha cambiado la geometría del acceso ibérico a Alacant")
    return via


def albacete(archivo, seccion):
    anchos = json.loads(gzip.decompress(archivo("ign-albacete-anchos").read_bytes()))
    fin = topera(archivo("osm-alacant-via-2"))
    ejes = {}
    usados = set()
    for clave, (metros, numeros) in TRONCALES.items():
        ids = ["FFCC_TR" + n for n in numeros]
        ancho = 1668 if clave == CONVENCIONAL else 1435
        arcos = troncales(archivo("ign-albacete-" + clave), ids)
        for enlace in ids:
            comprobar_ancho(anchos[enlace], enlace, ancho)
            usados.add(enlace)
        ejes[clave] = referencia(
            seccion(clave),
            arcos,
            metros,
            fin if clave == "130420110" else None,
            Point(ejes["130420020"].coords[-1]) if clave == "130420030" else None,
        )
    salida = [f"FFCC_TR16{i:010d}" for i in [308, 59, 64, 285]]
    for enlace in salida:
        comprobar_ancho(anchos[enlace], enlace, 1435)
        usados.add(enlace)
    ejes[BIFURCACION] = salto_de_carnero(
        seccion(BIFURCACION), troncales(archivo("ign-albacete-" + BIFURCACION), salida)
    )
    if usados != set(anchos):
        raise ValueError("Revisar las referencias de ancho del IGN")
    trayecto = ("130420020", "130420030", "130420040", "130420050", "130420060")
    for a, b in zip(trayecto[:-1], trayecto[1:], strict=True):
        if Point(ejes[a].coords[-1]).distance(Point(ejes[b].coords[0])) > 0.1:
            raise ValueError(f"Las secciones {a} y {b} no enlazan")
    ejes[ALACANT] = via_cinco(archivo, seccion(ALACANT))
    return ejes
