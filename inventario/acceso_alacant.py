"""Una única vía ibérica de acceso al andén 5 de Alacant para las líneas 330 y 336."""

import gzip
import json

from shapely import LineString, Point
from shapely.ops import linemerge, substring

from guadarrama import troncales
from pertus import TO_GRID, gml_curve, xml

ENTRADA = "033360055"
AGUJA = "aguja-alicante-iberica"
VIA = (
    1174628807,
    403284469,
    403284468,
    502918470,
    403309135,
    822573749,
    396455661,
    561208038,
    396455659,
)
COMUN = VIA[:2]
TOPE = 2561669605
PARADA = 11372360346
UNION = 4046162753
BIFURCACION = 225545303


def elementos(archivo, numero):
    return json.loads(gzip.decompress(archivo(f"osm-acceso-alacant-{numero}").read_bytes()))[
        "elements"
    ]


def comprobar_recorridos(archivo):
    # La C1 da testimonio del camino físico en los dos sentidos. Sus horarios y
    # estaciones exclusivas no forman parte del inventario de Media Distancia.
    for numero, orden in (
        (1624140, VIA[::-1]),
        (16748028, VIA),
        (16947106, COMUN[::-1]),
        (16801769, COMUN),
    ):
        miembros = elementos(archivo, numero)
        (ruta,) = [t for t in miembros if t["type"] == "relation" and t["id"] == numero]
        lista = ruta["members"]
        caminos = [m["ref"] for m in lista if m["type"] == "way" and m["role"] != "platform"]
        paradas = [m["ref"] for m in lista if m["type"] == "node" and m["ref"] == PARADA]
        if (
            tuple(k for k in caminos if k in VIA) != orden
            or orden not in (tuple(caminos[: len(orden)]), tuple(caminos[-len(orden) :]))
            or paradas != [PARADA]
        ):
            raise ValueError(f"Revisar el paso por el andén de Alacant en la relación {numero}")


def camino(archivo):
    comprobar_recorridos(archivo)
    coordenadas = {}
    nodos = []
    for i, numero in enumerate(VIA):
        datos = elementos(archivo, numero)
        (arco,) = [t for t in datos if t["type"] == "way" and t["id"] == numero]
        atributos = arco["tags"]
        if (
            atributos["railway"] != "rail"
            or atributos["gauge"] != "1668"
            or (atributos["electrified"], atributos.get("voltage"))
            != (("contact_line", "3000") if i < 6 else ("no", None))
        ):
            raise ValueError(f"Revisar el ancho o la alimentación del tramo {numero} en Alacant")
        for nodo in datos:
            if nodo["type"] == "node":
                punto = TO_GRID(nodo["lon"], nodo["lat"])
                if coordenadas.setdefault(nodo["id"], punto) != punto:
                    raise ValueError("Coordenadas distintas para un nodo de la 336")
        if nodos and nodos[0] != arco["nodes"][-1]:
            raise ValueError("Corte en el acceso ibérico a Alacant")
        nodos = arco["nodes"] + nodos[1:]
        if i == 1 and (nodos[0] != UNION or nodos[-1] != TOPE or PARADA not in nodos):
            raise ValueError("Revisar el punto común de las dos líneas ibéricas de Alacant")
    if nodos[0] != BIFURCACION or len(nodos) != len(set(nodos)):
        raise ValueError("Revisar el recorrido hacia la bifurcación B6405")
    return LineString([coordenadas[n] for n in nodos]), {
        k: Point(coordenadas[k]) for k in (PARADA, UNION, TOPE)
    }


def cartografia(archivo):
    def enlace(i):
        return f"FFCC_TR3000000{i:04d}"

    original = archivo("ign-acceso-alacant")
    arcos = troncales(original, [enlace(k) for k in (707, 1271, 934, 1537)])
    # El enlace 1 es un aparato en la playa de vías, no un arco troncal.
    (aparato,) = [
        a
        for a in xml(original).findall(".//{*}RailwayLink")
        if a.findtext(".//{*}localId") == enlace(1)
    ]
    conexion = gml_curve(aparato)
    if aparato.findtext(".//{*}fictitious") != "false" or not 66 < conexion.length < 68:
        raise ValueError("Revisar el enlace de la 336 a la vía 5")
    for k in (707, 1271, 1, 934, 1537):
        ancho = xml(archivo(f"ign-acceso-alacant-anch-{k}")).getroot()
        electrificacion = xml(archivo(f"ign-acceso-alacant-elec-{k}")).getroot()
        for dato in [ancho, electrificacion]:
            if k == 1 and dato is electrificacion:
                if dato.get("numberMatched") != "0":
                    raise ValueError("Se necesita revisar la catenaria del enlace 1")
                continue
            (ref,) = dato.findall(".//{*}element")
            if not ref.attrib["{http://www.w3.org/1999/xlink}href"].endswith(enlace(k)):
                raise ValueError("Atributo del IGN ajeno al acceso ibérico")
        (medida,) = ancho.findall(".//{*}nominalGauge")
        if (
            medida.get("uom") != "mm"
            or medida.text != (None if k == 1 else "1668")
            or (k == 1 and medida.get("nilReason") != "unknown")
        ):
            raise ValueError(f"Revisar el ancho del arco {k} en la 336")
        if k != 1 and electrificacion.findtext(".//{*}electrified") != (
            "true" if k in (934, 1537) else "false"
        ):
            raise ValueError("Revisar la alimentación entre B6405 y la aguja de Alacant")
    eje = linemerge([*arcos, conexion])
    if not isinstance(eje, LineString) or not eje.is_simple:
        raise ValueError("Vías incompatibles en Alacant")
    return eje, Point(arcos[2].coords[0])


def contrastar(archivo, murcia, via_cinco):
    """Desde B6405 a la aguja. Se descuenta de la 336 la cola ya contada en la 330."""
    osm, puntos = camino(archivo)
    eje, aguja = cartografia(archivo)
    inicio = Point(murcia.coords[0])
    tope = puntos[TOPE]
    if inicio.distance(Point(eje.coords[0])) > 1:
        eje = eje.reverse()
    if (
        inicio.distance(Point(eje.coords[0])) > 1
        or inicio.distance(Point(osm.coords[0])) > 3
        or eje.distance(tope) > 0.6
        or not 52 < eje.length - eje.project(tope) < 54
        or eje.distance(puntos[PARADA]) > 0.5
        or aguja.distance(puntos[UNION]) > 10
    ):
        raise ValueError("Desplazamiento en la entrada a Alacant desde Murcia")
    completo = substring(eje, eje.project(inicio), eje.project(tope))
    corte = completo.project(aguja)
    comun = substring(completo, corte, completo.length)
    tramo = substring(via_cinco, via_cinco.project(aguja), via_cinco.length)
    if (
        not 2480 < completo.length < 2481
        or not 581 < comun.length < 582
        or not comun.equals_exact(tramo, 0.01)
        or completo.hausdorff_distance(osm) > 4.3
    ):
        raise ValueError("La vía compartida 330/336 no coincide con el acceso a la topera")
    return substring(completo, 0, corte), aguja, corte / completo.length
