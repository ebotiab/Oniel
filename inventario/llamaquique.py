"""Doble vía ibérica por Llamaquique y llegada a Gijón-Sanz Crespo."""

import gzip
import json
from hashlib import sha256
from xml.etree import ElementTree

from shapely import LineString, Point
from shapely.ops import substring

from albacete import comprobar_ancho
from altsasu import operativa
from guadarrama import troncales
from pertus import TO_GRID
from principe_pio import recortar, union
from travesia_madrid import desvio, ramal

SUR, NORTE, GIJON = "061300210", "061300220", "061300275"
LINEA = "leon-oviedo-gijon"
PADRUN = LINEA + ":padrun-norte:llamaquique"
OVIEDO = LINEA + ":llamaquique:oviedo"
CALZADA = LINEA + ":calzada-de-asturias:gijon-sanz-crespo"
SECCIONES = {
    SUR: ("15208", "15218", 0, 7530, PADRUN),
    NORTE: ("15218", "15211", 0, 991, OVIEDO),
    GIJON: ("15401", "15410", 2440, 4391, CALZADA),
}
PARADA_GIJON = Point(TO_GRID(-5.6762251, 43.5375667))  # Parada 3246986211 de OSM
ESTRECHA = {931, 2300}
TUNEL = {506574231, 12081398, 4890060, 65820026}


def estrecha(fila, k):
    """El IGN aquí solo da la categoría, sin el ancho exacto en milímetros."""
    xml = fila["gml"].encode()
    if sha256(xml).hexdigest() != fila["sha256"]:
        raise ValueError(f"Ha cambiado el ancho de {k}")
    raiz = ElementTree.fromstring(xml)
    referencia = raiz.find(".//{*}element").get("{http://www.w3.org/1999/xlink}href", "")
    ident = "ANCH_FC" + k.removeprefix("FFCC_TR")
    if (
        raiz.findtext(".//{*}localId") != ident
        or not fila["origen"].endswith("ID=TN-RA_NOMINALTRACKGAUGE_" + ident)
        or not referencia.endswith("#TN-RA_RAILWAYLINK_" + k)
        or raiz.findtext(".//{*}nominalGaugeCategory") != "narrow"
        or raiz.find(".//{*}nominalGauge").get("nilReason") != "unknown"
    ):
        raise ValueError(f"Revisar el ancho de la vía vecina {k}")


def ign(archivo):
    arcos = {}
    claves = {}
    for zona, lista in (
        ("llamaquique", (1039, 139, 664, 140)),
        ("sanzcrespo", (833, 462, 1365, 931, 2300)),
    ):
        ids = [f"FFCC_TR33{n:010}" for n in lista]
        ejes = troncales(archivo("ign-130-" + zona), ids)
        claves.update(zip(ids, lista, strict=True))
        arcos.update(zip(lista, ejes, strict=True))
    for atributo in ("estados", "anchos"):
        raw = archivo("ign-130-estaciones-" + atributo)
        datos = json.loads(gzip.decompress(raw.read_bytes()))
        if datos.keys() != claves.keys():
            raise ValueError(f"Cobertura de {atributo} en Oviedo y Gijón")
        for k, n in claves.items():
            if atributo == "estados":
                operativa(datos[k], k)
            elif n in ESTRECHA:
                estrecha(datos[k], k)
            else:
                comprobar_ancho(datos[k], k, 1668)
    return arcos


def via(archivo, n, paradas):
    elementos = json.loads(gzip.decompress(archivo(f"osm-130-reg-{n}").read_bytes()))["elements"]
    (w,) = [v for v in elementos if v["type"] == "way"]
    tags = w["tags"]
    if (
        w["id"] != n
        or tags.get("railway") != "rail"
        or tags.get("gauge") != "1668"
        or tags.get("service")
        or (tags.get("tunnel") == "yes") != (n in TUNEL)
    ):
        raise ValueError(f"Ha cambiado la vía de referencia {n}")
    nodos = {v["id"]: v for v in elementos if v["type"] == "node"}
    puntos = []
    for i in w["nodes"]:
        v = nodos[i]
        p = TO_GRID(v["lon"], v["lat"])
        puntos.append(p)
        if v.get("tags", {}).get("railway") == "stop":
            if paradas.setdefault(i, Point(p)) != Point(p):
                raise ValueError(f"Ha cambiado la parada {i}")
    return LineString(puntos)


def estaciones(archivo, seccion, dependencias):
    """Solo cambia la referencia para el cotejo. Los metros siguen siendo los de Adif."""
    ejes = ign(archivo)
    paradas = {}
    vias = {
        k: via(archivo, k, paradas)
        for k in (
            65820198,
            65820026,
            59800584,
            506574231,
            12081398,
            4890060,
            107648735,
            96898893,
            96898891,
        )
    }
    sur, norte, llegada = map(seccion, (SUR, NORTE, GIJON))
    oeste = ramal(vias, 59800584, 506574231, 12081398, 4890060)
    este = ramal(vias, -65820198, -65820026)
    llama = paradas[30547241]
    andén = paradas[801460711]
    bajo = substring(este, 0, este.project(llama))
    alto = recortar(este, llama, andén)
    if (
        sur.coords[-1] != norte.coords[0]
        or desvio(ejes[1039], sur) > 2
        or desvio(ejes[139], norte) > 1.3
        or desvio(este, oeste) > 5.3
        or desvio(oeste, este) > 5.3
        or sur.distance(Point(este.coords[0])) > 2.5
        or desvio(substring(este, 0, 1800), sur) > 4
        or desvio(substring(este, este.project(Point(ejes[664].coords[0])), este.length), ejes[664])
        > 1.8
        or not 46 < dependencias["15218"].distance(norte) < 48
        or dependencias["15218"].distance(llama) > 2
        or llama.distance(Point(bajo.coords[-1])) > 3.1
        or not (3077 < bajo.length < 3078 and 965 < alto.length < 969)
        or bajo.coords[-1] != alto.coords[0]
        or desvio(este, union([sur, norte])) < 65
    ):
        raise ValueError("Revisar el paso bajo Oviedo por Llamaquique")
    # El último troncal del IGN llega más allá del punto de parada de los trenes.
    haz = ramal(ejes, 833, 462, 1365)
    final = paradas[3246986211]
    paralelo = ramal(vias, 107648735, -96898893)
    control = substring(haz, 0, haz.project(final))
    anden = recortar(vias[96898891], Point(vias[96898891].coords[-1]), final)
    if (
        vias[96898891].coords[1] != final.coords[0]
        or final.distance(PARADA_GIJON) > 0.02
        or not 1855 < control.length < 1857
        or not 444 < anden.length < 446
        or Point(control.coords[-1]).distance(final) > 2.6
        or dependencias["15410"].distance(final) > 42
        or desvio(anden, haz) > 3.8
        or desvio(recortar(haz, Point(paralelo.coords[0]), final), paralelo) > 3.5
        or any(ejes[k].distance(final) < 7 for k in ESTRECHA)
        or llegada.distance(Point(haz.coords[0])) > 0.4
        or desvio(substring(haz, 0, 680), llegada) > 1.4
        or not 54 < desvio(control, llegada) < 56
    ):
        raise ValueError("Revisar la entrada de ancho ibérico en Sanz Crespo")
    return {SUR: bajo, NORTE: alto, GIJON: control}
