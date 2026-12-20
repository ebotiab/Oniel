"""Los túneles de Ourense a Santiago y las dos agujas del enlace de Conxo."""

from shapely import LineString, Point
from shapely.ops import linemerge, substring

from albacete import comprobar_ancho
from altsasu import operativa
from eje_atlantico import OSEBE, junto, punto
from guadarrama import troncales
from orihuela import leer
from sagunt import seguir

GRANDEIRA = "068220114"
SANTIAGO = "068220116"
CONXO = "068420010"
SAR = "068240053"

# Se comparan las bocas de los túneles de OSM con el IGN, y los arcos
# completos del IGN, con el eje de Adif. No interviene el trazado publicado.
TUNELES = (
    ("cot", "160820100", ("320000000259",), (142817021, 1571409623, 676420835)),
    ("iri", "160820110", ("320000001138", "360000000098"), (143062895,)),
    ("mas", "068220083", ("320000000293",), (273185299,)),
    ("mas", "068220083", ("320000000764",), (273185295,)),
    ("mas", "068220083", ("320000000101",), (229271648,)),
    ("mas", "068220083", ("320000001046",), (85561429,)),
    ("car", "068220083", ("320000000664",), (84568066,)),
    ("irx", "068220083", ("320000001333",), (84568053,)),
    ("irx", "068220083", ("320000000359",), (84568041,)),
    ("ved", "068220100", ("360000001096",), (289433480,)),
)


def elemento(archivo, numero, clase):
    datos = leer(archivo, f"osm-082-reg-{numero}")["elements"]
    (entidad,) = [e for e in datos if e["id"] == numero and e["type"] == clase]
    if clase == "node":
        return entidad, punto(entidad)
    nodos = {e["id"]: punto(e) for e in datos if e["type"] == "node"}
    return entidad, LineString([nodos[i] for i in entidad["nodes"]])


def via(archivo, numero, ref, *, tunel=False):
    entidad, eje = elemento(archivo, numero, "way")
    tags = entidad["tags"]
    if (
        tags.get("railway") != "rail"
        or tags.get("ref") != ref
        or tags.get("gauge") != "1668"
        or tags.get("service")
        or (tunel and tags.get("tunnel") != "yes")
    ):
        raise ValueError(f"Vía sin identificar entre Ourense y Santiago: {numero}")
    return eje


def unir(arcos):
    linea = linemerge(arcos)
    if not isinstance(linea, LineString) or not linea.is_simple:
        raise ValueError("Discontinuidad en el acceso a Santiago")
    return (
        linea
        if Point(linea.coords[0]).distance(Point(arcos[0].coords[0])) < 0.01
        else linea.reverse()
    )


def trazados(archivo, seccion, osebe):
    anchos, estados = {}, {}
    for grupo in ("reg", "agujas", "tuneles"):
        anchos.update(leer(archivo, f"ign-082-{grupo}-anchos"))
        estados.update(leer(archivo, f"ign-082-{grupo}-estados"))
    if len(anchos) != 29 or estados.keys() != anchos.keys():
        raise ValueError("Revisar el ancho y estado de las líneas de Galicia")

    def ign(zona, *numeros):
        codigos = ["FFCC_TR" + x for x in numeros]
        for k in codigos:
            comprobar_ancho(anchos[k], k, 1668)
            operativa(estados[k], k)
        return troncales(archivo("ign-082-" + zona), codigos)

    for zona, clave, codigos, numeros in TUNELES:
        tunel = unir(ign(zona, *codigos))
        osm = unir([via(archivo, n, clave[2:5], tunel=True) for n in numeros])
        if clave.startswith("068"):
            osm = osm.reverse()
        if not seguir(tunel, seccion(clave), 13) or any(
            Point(tunel.coords[i]).distance(Point(osm.coords[i])) > 22 for i in (0, -1)
        ):
            raise ValueError(f"Revisar las bocas de {numeros}")

    # En la cartografía V68 el inicio de la 842 coincide con los primeros
    # metros de la 822. Su final cae en la 824, ya dentro del tronco común.
    # Se mantienen las longitudes oficiales entre las dependencias.
    (entrada,) = ign("con", "150000000749")
    ramal = unir(ign("con", "150000000669", "150000001257", "150000001256"))
    (cambio, salida) = ign("con", "150000000009", "150000000449")
    interior = unir(
        ign(
            "san",
            "150000001153",
            "150000001240",
            "150000001241",
            "150000000063",
            "150000001236",
            "150000001189",
            "150000000222",
        )
    )
    marca, inicio = elemento(archivo, 470323194, "node")
    _, fin = elemento(archivo, 1566507644, "node")
    enlace = via(archivo, 143163375, "842").reverse()
    otra = via(archivo, 264503489, "824")
    if (
        marca["tags"].get("railway") != "switch"
        or inicio.distance(via(archivo, 208833679, "822")) > 0.01
        or fin.distance(otra) > 0.01
        or Point(enlace.coords[0]).distance(inicio) > 0.01
        or Point(enlace.coords[-1]).distance(fin) > 0.01
        or not seguir(ramal, enlace, 14)
        or not seguir(salida, otra, 3)
        or entrada.coords[-1] != ramal.coords[0]
        or ramal.coords[0] != interior.coords[0]
        or ramal.coords[-1] != cambio.coords[0]
        or cambio.coords[-1] != salida.coords[0]
        or not 68 < seccion(SANTIAGO).project(inicio) < 70
        or not 164 < osebe.length - osebe.project(fin) < 167
    ):
        raise ValueError("Revisar las agujas del enlace de Conxo")
    base = seccion(GRANDEIRA)
    trozo = substring(base, 0, base.project(Point(entrada.coords[0])))
    entrada = unir([junto(trozo, Point(entrada.coords[0]), inicio=False), entrada])
    ramal = substring(ramal, 0, ramal.project(fin))
    via_sar = substring(osebe, 0, osebe.project(fin))
    comun = substring(osebe, osebe.project(fin), osebe.length)
    sar = seccion(SAR)
    if comun.coords[-1] != sar.coords[0] or not seguir(salida, comun, 4):
        raise ValueError("Revisar los metros comunes hacia Santiago desde Río Sar")

    # En la vía general de andén se toma la proyección de la estación,
    # no la aguja a la que llega la relación de alta velocidad.
    centro, estacion = elemento(archivo, 12768629140, "node")
    senal, parada = elemento(archivo, 6080824998, "node")
    _, aguja = elemento(archivo, 1567271653, "node")
    via4 = via(archivo, 39254909, "822").reverse()
    if (
        centro["tags"]["railway"] != "station"
        or senal["tags"]["railway"] != "stop"
        or via4.distance(parada) > 0.01
        or via4.distance(aguja) > 0.01
        or via(archivo, 370263227, "822").distance(aguja) > 0.01
        or not 160 < via4.project(estacion) < 165
        or via4.distance(estacion) > 23
        or not seguir(interior, seccion(SANTIAGO), 5)
        or not seguir(substring(via4, 0, via4.project(estacion)), interior, 8)
    ):
        raise ValueError("Revisar la entrada de la 822 en Santiago")
    anden = substring(interior, 0, interior.project(estacion))
    return {
        GRANDEIRA: junto(entrada, inicio, inicio=False),
        SANTIAGO: junto(anden, inicio, inicio=True),
        CONXO: junto(junto(ramal, inicio, inicio=True), fin, inicio=False),
        OSEBE: junto(via_sar, fin, inicio=False),
        SAR: junto(unir([comun, sar]), fin, inicio=True),
    }
