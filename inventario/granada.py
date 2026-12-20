"""Trazas operativas y transiciones de ancho de Antequera a Granada.

Se conserva la longitud del catálogo de Adif. El estado y el ancho proceden
de consultas individuales del IGN. La respuesta sin ancho nominal de los
enlaces de tres carriles se contrasta con las vías de OpenStreetMap.
"""

from __future__ import annotations

import gzip
import json
from dataclasses import dataclass
from hashlib import sha256
from xml.etree import ElementTree

import shapely
from shapely import LineString, MultiLineString, Point
from shapely.ops import linemerge, substring

from albacete import comprobar_ancho
from guadarrama import troncales
from pertus import TO_GRID

LINEA = "lav-antequera-granada"
SANTA, QUEJIGARES, RIOFRIO, TOCON = "140360010", "140360050", "140360060", "140360080"
ENTRADA = "lav-cordoba-malaga:puente-genil-herrera:antequera-santa-ana"
SALIDA = LINEA + ":antequera-santa-ana:bif-bobadilla"
CHANA = LINEA + ":bif-la-chana:granada"
ESTANDAR = (
    173,
    423,
    254,
    840,
    841,
    286,
    376,
    445,
    446,
    443,
    444,
    439,
    440,
    441,
    442,
    448,
    449,
    263,
    46,
)
IBERICO = (11, 76, 84, 103, 144, 171, 182, 185, 237, 276, 291, 326, 351, 383, 438, 833, 835, 849)
TUBO_SUR = (75, 273, 272, 367, 163, 301, 95)
TUBO_NORTE = (541, 542, 213, 195, 119)
XLINK = "{http://www.w3.org/1999/xlink}href"


@dataclass(frozen=True)
class Contraste036:
    recorrido: LineString
    alternativa: MultiLineString | None = None
    llegada: LineString | None = None
    salida: LineString | None = None


def propiedad(fila, enlace, tipo):
    prefijo = "ESTA_FC" if tipo == "estado" else "ANCH_FC"
    identificador = prefijo + enlace.removeprefix("FFCC_TR")
    xml = fila["gml"].encode()
    if sha256(xml).hexdigest() != fila["sha256"]:
        raise ValueError(f"No coincide la huella de {tipo} en {enlace}")
    root = ElementTree.fromstring(xml)
    ref = root.find(".//{*}element")
    if (
        root.findtext(".//{*}localId") != identificador
        or not fila["origen"].endswith("_" + identificador)
        or ref is None
        or not ref.get(XLINK, "").endswith("#TN-RA_RAILWAYLINK_" + enlace)
    ):
        raise ValueError(f"El atributo {tipo} corresponde a otro tramo del IGN")
    return root


def comprobar_estado(fila, enlace, estado):
    valor = propiedad(fila, enlace, "estado").find(".//{*}currentStatus")
    if valor is None or not valor.get(XLINK, "").endswith("/" + estado):
        raise ValueError(f"Revisar el estado de {enlace}, se esperaba {estado}")


def unir(arcos):
    eje = linemerge(arcos)
    if not isinstance(eje, LineString) or not eje.is_simple:
        raise ValueError("Discontinuidad en el eje de Granada")
    return eje


def empalmar(arcos, seccion, limite):
    """Retomar el eje del gestor solo cuando ambas referencias vuelven a coincidir."""
    p = Point(arcos.coords[-1])
    corte = seccion.project(p)
    if p.distance(seccion) > limite or not 0 < corte < seccion.length:
        raise ValueError("No coinciden las referencias en el empalme con Adif")
    eje = LineString([*arcos.coords, *substring(seccion, corte, seccion.length).coords])
    if not eje.is_simple:
        raise ValueError("La unión con Adif introduce un bucle")
    return eje


def via(archivo, numero, ancho, aguja, *, tunel=False):
    elementos = json.loads(gzip.decompress(archivo(f"osm-036-{numero}").read_bytes()))["elements"]
    nodos = {x["id"]: TO_GRID(x["lon"], x["lat"]) for x in elementos if x["type"] == "node"}
    (tramo,) = [x for x in elementos if x["type"] == "way"]
    orden = tramo["nodes"]
    if (
        tramo["id"] != numero
        or tramo["tags"].get("railway") != "rail"
        or tramo["tags"].get("gauge") != ancho
        or (tunel and tramo["tags"].get("tunnel") != "yes")
        or aguja not in (orden[0], orden[-1])
    ):
        raise ValueError(f"Revisar ancho o aguja de la vía {numero}")
    if orden[0] != aguja:
        orden = orden[::-1]
    return LineString([nodos[x] for x in orden])


def granada(archivo, seccion):
    estados = json.loads(gzip.decompress(archivo("ign-036-estados").read_bytes()))
    anchos = json.loads(gzip.decompress(archivo("ign-036-anchos").read_bytes()))

    def enlaces(zona, numeros, ancho=1435, estado="functional"):
        prefijo = "29" if zona == "santa-ana" else "18"
        ids = [f"FFCC_TR{prefijo}{x:010d}" for x in numeros]
        arcos = troncales(archivo("ign-036-" + zona), ids)
        for k in ids:
            comprobar_estado(estados[k], k, estado)
            if ancho:
                comprobar_ancho(anchos[k], k, ancho)
            elif estado == "functional":
                clase = propiedad(anchos[k], k, "ancho").find(".//{*}nominalGaugeCategory")
                if clase is None or clase.text != "notApplicable":
                    raise ValueError(f"Revisar el ancho de {k} en la transición")
        return arcos

    # El límite de las dos secciones de la 036 está sobre la otra plataforma de V68.
    # En el itinerario en servicio se divide en el cambio a vía con tercer carril.
    oeste = unir(enlaces("archidona", TUBO_SUR))
    obras = unir(enlaces("archidona", TUBO_NORTE, None, "underConstruction"))
    if oeste.hausdorff_distance(obras) < 60:
        raise ValueError("Comprobar el segundo tubo de Quejigares")
    # En el túnel se usan las bocas de OSM. La forma entre ellas es la del
    # tubo operativo del IGN, no la cuerda que une las dos entradas en OSM.
    tunel = via(archivo, 209507609, "1435", 1753716472, tunel=True)
    inicio_tunel, fin_tunel = (Point(tunel.coords[i]) for i in (0, -1))
    if (
        inicio_tunel.distance(oeste) > 0.6
        or fin_tunel.distance(oeste) > 0.6
        or not 3376 < oeste.project(fin_tunel) - oeste.project(inicio_tunel) < 3379
    ):
        raise ValueError("Revisar las dos bocas de Quejigares")
    tres_carriles = unir(enlaces("riofrio", (42, 452, 234), None))
    if (
        Point(oeste.coords[-1]) != Point(tres_carriles.coords[0])
        or Point(oeste.coords[0]).distance(Point(seccion(QUEJIGARES).coords[0])) > 3
        or not 7525 < oeste.length < 7527
    ):
        raise ValueError("Revisar la continuidad entre Archidona y Riofrío")
    estandar = via(archivo, 520776636, "1435", 2329240509)
    mixta = via(archivo, 375833910, "1435;1668", 2329240509)
    if (
        estandar.coords[0] != mixta.coords[0]
        or Point(mixta.coords[0]).distance(Point(tres_carriles.coords[0])) > 18
    ):
        raise ValueError("Revisar la aguja de Riofrío")
    este = empalmar(tres_carriles, seccion(RIOFRIO), 1)

    anden = unir(enlaces("santa-ana", (41, 390)))
    inicio = Point(seccion(SANTA).coords[0])
    if Point(anden.coords[-1]).distance(inicio) < 3:
        anden = shapely.reverse(anden)
    entrada = via(archivo, 503073387, "1435", 1656806478)
    salida = via(archivo, 201284299, "1435", 1656806478)
    if (
        entrada.coords[0] != salida.coords[0]
        or Point(anden.coords[0]).distance(inicio) > 3
        or anden.distance(Point(salida.coords[0])) > 1
        or entrada.distance(inicio) > 4
    ):
        raise ValueError("La referencia no coincide con el andén de Santa Ana")
    santa = empalmar(anden, seccion(SANTA), 2)

    # La 464 discurre junto a la línea de Granada. Los dos extremos del gestor
    # son comunes. En el acceso a La Chana se verifica además la aguja compartida.
    unica = unir(enlaces("tocon", ESTANDAR))
    paralela = MultiLineString(enlaces("tocon", IBERICO, 1668))
    a, b = [Point(seccion(TOCON).coords[i]) for i in [0, -1]]
    tramo = substring(unica, unica.project(a), unica.project(b))
    antes = via(archivo, 1135684127, "1435;1668", 2197304225)
    despues = via(archivo, 209518638, "1435", 2197304225)
    # La aguja precede al comienzo de la sección del catálogo. Se coteja
    # solo la parte común del primer arco estándar. La vía mixta no se suma.
    acceso = substring(despues, despues.project(a), despues.length)
    extremo = tramo.project(Point(despues.coords[-1]))
    if (
        antes.coords[0] != despues.coords[0]
        or not 58 < Point(despues.coords[0]).distance(a) < 61
        or not 386 < extremo < 389
        or acceso.hausdorff_distance(substring(tramo, 0, extremo)) > 2
    ):
        raise ValueError("Revisar la transición de ancho en Tocón")
    llegada = via(archivo, 974035100, "1435", 10958058855)
    comun = via(archivo, 530607039, "1435;1668", 10958058855)
    if (
        not 31200 < tramo.length < 31203
        or unica.distance(a) > 1
        or unica.distance(b) > 8
        or llegada.coords[0] != comun.coords[0]
        or Point(llegada.coords[0]).distance(b) > 9
    ):
        raise ValueError("Revisar Tocón y el enlace con la vía mixta de La Chana")
    return {
        SANTA: Contraste036(santa, llegada=entrada, salida=salida),
        QUEJIGARES: Contraste036(oeste),
        RIOFRIO: Contraste036(este),
        TOCON: Contraste036(tramo, paralela, llegada, comun),
    }


def salida_santa_ana(actual, anterior, tramos, previos, control):
    """Solo la prolongación por la estación común, con los dos andenes identificados."""
    if SALIDA not in tramos or ENTRADA not in previos:
        return None

    def parada(linea):
        p = [
            n
            for n in linea["nodes"]
            if n["id"] == "antequera-santa-ana" and n.get("adif_code") == "02003"
        ]
        return Point(TO_GRID(p[0]["lon"], p[0]["lat"])) if len(p) == 1 else None

    origen, fin = parada(actual), parada(anterior)
    llegada = previos[ENTRADA]
    salida = tramos[SALIDA]
    p = Point(control.recorrido.coords[0])
    q = llegada.project(p)
    comienzo = Point(salida.coords[0])
    if (
        origen is None
        or fin is None
        or origen.distance(fin) > 1
        or Point(llegada.coords[-1]).distance(fin) > 1
        or comienzo.distance(origen) > 16
        or comienzo.distance(Point(control.salida.coords[0])) > 1
        or control.llegada.distance(comienzo) > 1
        or llegada.distance(p) > 12
        or not 0 < llegada.length - q < 160
    ):
        return None
    andenes = substring(llegada, q, llegada.length)
    extremo = control.recorrido.project(comienzo)
    if andenes.hausdorff_distance(substring(control.recorrido, 0, extremo)) > 17:
        return None
    return ENTRADA, andenes


def aguja_chana(tramos, control):
    """Probar la vía hasta la aguja que comparte con la 464.

    Los ejes del IGN confluyen junto al paso al tercer carril. Allí la mera
    proximidad no distingue la rama. Se exige reproducir los dos arcos de OSM
    que se tocan en 10958058855, sin saltos ni una entrada por la rama ibérica.
    """
    anteriores = [
        g for k, g in tramos.items() if k.startswith(LINEA + ":") and k.endswith(":bif-la-chana")
    ]
    if len(anteriores) != 1 or CHANA not in tramos:
        return None
    llegada = anteriores[0]
    salida = tramos[CHANA]
    punto = Point(llegada.coords[-1])
    if (
        punto.distance(Point(salida.coords[0])) > 0.15
        or punto.distance(Point(control.llegada.coords[0])) > 0.15
    ):
        return None
    a = Point(control.llegada.coords[-1])
    b = Point(control.salida.coords[-1])
    fin = substring(llegada, llegada.project(a), llegada.length)
    comienzo = substring(salida, 0, salida.project(b))
    if (
        fin.hausdorff_distance(control.llegada) > 0.15
        or comienzo.hausdorff_distance(control.salida) > 0.15
        or abs(fin.length - control.llegada.length) > 0.15
        or abs(comienzo.length - control.salida.length) > 0.15
    ):
        return None
    return fin


def verificar_confluencia(contraste, tramos, control, metros):
    # Se admite exclusivamente el extremo acreditado por la identidad de la vía.
    # No se extrapola a ninguna otra celda del paralelo.
    franjas, ids, desvio, ref = contraste
    if not ref or not franjas or franjas[-1][1] == metros:
        return contraste
    final = aguja_chana(tramos, control)
    if final is None:
        return contraste
    inicio, limite = franjas[-1]
    eje = control.recorrido
    pendiente = substring(eje, limite / metros, 1, normalized=True)
    if (
        pendiente.length >= final.length
        or final.distance(Point(pendiente.coords[0])) > 3
        or not final.buffer(3).covers(pendiente)
    ):
        return contraste
    return (
        [*franjas[:-1], (inicio, metros)],
        ids,
        desvio,
        {
            **ref,
            "confluencia_desde_m": limite,
            "aguja_osm": 10958058855,
            "vía_estándar": 974035100,
            "vía_mixta": 530607039,
        },
    )
