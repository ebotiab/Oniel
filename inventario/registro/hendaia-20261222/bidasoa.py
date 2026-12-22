"""Cruce independiente de frecuencias, paradas y ejes en el Bidasoa (#753)."""

import gzip
import json
from collections import Counter, defaultdict
from datetime import date, timedelta
from hashlib import sha256
from pathlib import Path
from xml.etree import ElementTree
from zipfile import ZipFile

from pyproj import Transformer
from shapely import LineString, Point
from shapely.ops import substring

from contraste_euskotren import filas, paradas, tabla
from contraste_fgv import calendario

BASE = Path(__file__).parent
ORIGEN = "Matiko-Bilbao"
FIN = "Hendaia"
EMPALME = "Pasaia"
DIA = date(2027, 1, 2)
METROS = Transformer.from_crs(4258, 25830, always_xy=True).transform
GRADOS = Transformer.from_crs(25830, 4258, always_xy=True).transform


def archivo(nombre):
    dato = json.loads((BASE / "fuentes.json").read_bytes())[nombre]
    ruta = BASE / dato["fichero"]
    contenido = ruta.read_bytes()
    if ruta.suffix == ".gz":
        contenido = gzip.decompress(contenido)
    if sha256(contenido).hexdigest() != dato["sha256"]:
        raise ValueError(f"Ha cambiado {nombre}")
    return ruta, contenido


def entre(a, b):
    return {a + timedelta(days=i) for i in range((b - a).days + 1)}


def edicion(nombre):
    ruta, _ = archivo(nombre)
    with ZipFile(ruta) as z:
        [meta] = filas(z, "feed_info")
        inicio, fin = (date.fromisoformat(meta["feed_" + x + "_date"]) for x in ("start", "end"))
        fechas = calendario(list(filas(z, "calendar")), list(filas(z, "calendar_dates")))
        rutas = tabla(z, "routes", "route_id")
        lugares = tabla(z, "stops", "stop_id")
        trenes = tabla(z, "trips", "trip_id")
        tiempos = defaultdict(list)
        for t in filas(z, "stop_times"):
            tiempos[t["trip_id"]].append(t)
        if tiempos.keys() != trenes.keys():
            raise ValueError("Viajes y paradas distintos")
        directos = []
        previos = []
        cercanos = []
        e1 = Counter()
        productos = Counter()
        locales = 0
        for clave, tr in trenes.items():
            r = rutas[tr["route_id"]]
            linea = r["route_short_name"]
            dias = fechas[tr["service_id"]]
            par = paradas(tiempos[clave], lugares)
            puntos = [p[2] for p in par]
            extremos = {puntos[0], puntos[-1]}
            productos[linea] += len(dias)
            if linea == "FCC" and "Lezama" in extremos:
                locales += len(dias)
            if linea == "E1":
                firma = tuple((p[1], p[3], p[4]) for p in par)
                e1.update((d, firma) for d in dias)
            if {ORIGEN, FIN} <= set(puntos):
                directos.append(
                    {
                        "id": clave,
                        "línea": linea,
                        "sentido": tr["direction_id"],
                        "fechas": sorted(map(str, dias)),
                        "paradas": par,
                        "geometría": tr["shape_id"],
                    }
                )
            if DIA not in dias or EMPALME not in puntos:
                continue
            if puntos[0] == ORIGEN and puntos[-1] == EMPALME and par[0][4] == "17:52:00":
                previos.append({"id": clave, "paradas": par})
            k = puntos.index(EMPALME)
            if FIN in puntos[k:] and "20:40:00" <= par[k][4] < "21:10:00":
                cercanos.append([clave, linea, puntos[0], par[0][4], par[k][4], par[-1][3]])
        geo = []
        if directos:
            [unico] = directos
            geo = sorted(
                (f for f in filas(z, "shapes") if f["shape_id"] == unico["geometría"]),
                key=lambda x: int(x["shape_pt_sequence"]),
            )
        resumen = {
            "versión": meta["feed_version"],
            "desde": str(inicio),
            "hasta": str(fin),
            "trenes_día": dict(sorted(productos.items())),
            "fcc_con_lezama": locales,
            "días_sin_E1": sorted(map(str, entre(inicio, fin) - {d for d, _ in e1})),
            "directos_en_ambos_sentidos": len(directos),
            "salidas_a_hendaia": sorted(cercanos, key=lambda x: x[4]),
        }
        return resumen, e1, directos, previos, lugares, geo


def limite():
    _, gml = archivo("ign-bidasoa")
    raiz = ElementTree.fromstring(gml)
    [lim] = [
        x
        for x in raiz.iterfind(".//{*}AdministrativeBoundary")
        if any("1stOrder" in v for a in x.findall("{*}nationalLevel") for v in a.attrib.values())
    ]
    [datos] = lim.findall(".//{*}posList")
    valores = iter(map(float, datos.text.split()))
    return LineString([METROS(x, y) for y, x in zip(valores, valores, strict=True)])


def encadenar(orden, vias):
    ruta = []
    secciones = []
    for i, ident in enumerate(orden):
        nodos = vias[ident]["nodes"][:]
        if i == 0:
            if nodos[0] in vias[orden[1]]["nodes"]:
                nodos.reverse()
            ruta.append(nodos[0])
        if nodos[-1] == ruta[-1]:
            nodos.reverse()
        if nodos[0] != ruta[-1]:
            raise ValueError(f"Discontinuidad en {ident}")
        secciones.append((len(ruta) - 1, len(ruta) + len(nodos) - 2, ident))
        ruta.extend(nodos[1:])
    if len(ruta) != len(set(ruta)):
        raise ValueError("Se repite un nodo en el eje")
    return ruta, secciones


def cortar(linea, frontera):
    cruce = linea.intersection(frontera)
    if cruce.geom_type != "Point" or cruce.is_empty:
        raise ValueError("Es necesario un único cruce de frontera")
    return substring(linea, 0, linea.project(cruce)), cruce


def via(numero, invertir, frontera, paradas_gtfs, lugares, forma):
    _, original = archivo("osm-" + str(numero))
    datos = json.loads(original)["elements"]
    vias = {v["id"]: v for v in datos if v["type"] == "way"}
    nodos = {v["id"]: v for v in datos if v["type"] == "node"}
    [rel] = [v for v in datos if v["type"] == "relation" and v["id"] == numero]
    orden = [m["ref"] for m in rel["members"] if m["type"] == "way" and not m["role"]]
    estaciones = [m["ref"] for m in rel["members"] if m["role"] == "stop"]
    if invertir:
        orden.reverse()
        estaciones.reverse()
    ruta, secciones = encadenar(orden, vias)

    def xy(n):
        return METROS(nodos[n]["lon"], nodos[n]["lat"])

    indices = [ruta.index(n) for n in estaciones]
    if indices != sorted(set(indices)):
        raise ValueError("Paradas desordenadas")
    [primero] = [i for i, n in enumerate(estaciones) if nodos[n]["tags"].get("name") == EMPALME]
    ini = indices[primero]
    completa = LineString([xy(n) for n in ruta[ini : indices[-1] + 1]])
    espana, cruce = cortar(completa, frontera)
    filas_es = []
    for k, p in zip(estaciones[primero:], paradas_gtfs, strict=True):
        pt = Point(xy(k))
        lugar = lugares[p[1]]
        gtfs = Point(METROS(float(lugar["stop_lon"]), float(lugar["stop_lat"])))
        dist = completa.project(pt)
        if pt.distance(gtfs) > 100 or forma.distance(pt) > 50:
            raise ValueError(f"No se corresponde la parada {p[2]}")
        if (dist < espana.length) == (p[2] == FIN):
            raise ValueError(f"Lado de la frontera incoherente en {p[2]}")
        if dist < espana.length:
            filas_es.append(
                {
                    "nodo": k,
                    "nombre": nodos[k]["tags"]["name"],
                    "gtfs": p[1],
                    "desde_pasaia_m": round(dist, 2),
                    "distancia_a_parada_gtfs_m": round(pt.distance(gtfs), 1),
                }
            )
    tramos = [
        vias[k]
        for a, b, k in secciones
        if b > ini and (a <= ini or completa.project(Point(xy(ruta[a]))) < espana.length)
    ]
    atributos = {}
    for campo in ("gauge", "voltage", "frequency", "electrified", "maxspeed"):
        atributos[campo] = dict(
            sorted(Counter(v["tags"].get(campo, "sin dato") for v in tramos).items())
        )
    lon, lat = GRADOS(cruce.x, cruce.y)
    return (
        {
            "relación": numero,
            "extensión_española_m": round(espana.length, 2),
            "frontera": [round(lon, 7), round(lat, 7)],
            "paradas_españolas": filas_es,
            "vías_hasta_el_límite": [v["id"] for v in tramos],
            "etiquetas_observadas": atributos,
        },
        espana,
        cruce,
    )


def comparar():
    ant, a, antes, previos, _, _ = edicion("euskotren-20261221")
    act, b, despues, nuevos, lugares, geo = edicion("euskotren-20261222")
    if antes or nuevos:
        raise ValueError("Revisar el cambio del viaje de las 17:52")
    [anterior] = previos
    [directo] = despues
    par = directo["paradas"]
    [i] = [i for i, p in enumerate(par) if p[2] == EMPALME]

    def diferencias(original, actual):
        claves = {q[1:] for q in actual}
        return [p[2:] for p in original if p[1:] not in claves]

    def por_dia(delta):
        return dict(
            sorted(Counter(str(d) for (d, _firma), v in delta.items() for _ in range(v)).items())
        )

    viejo = anterior["paradas"]
    forma = LineString([METROS(float(f["shape_pt_lon"]), float(f["shape_pt_lat"])) for f in geo])
    frontera = limite()
    _, g = cortar(forma, frontera)
    ida, x, p = via(10025269, False, frontera, par[i:], lugares, forma)
    vuelta, y, q = via(10025159, True, frontera, par[i:], lugares, forma)
    return {
        "edición_anterior": ant,
        "edición_nueva": act,
        "bajas_E1": por_dia(a - b),
        "altas_E1": por_dia(b - a),
        "anterior": anterior["id"],
        "nuevo": {k: v for k, v in directo.items() if k != "paradas"},
        "número_de_paradas": len(par),
        "cambio_hasta_pasaia": {
            "antes": diferencias(viejo, par[: i + 1]),
            "después": diferencias(par[: i + 1], viejo),
        },
        "horas_en_la_prolongación": [p[1:] for p in par[i:]],
        "ida": ida,
        "vuelta": vuelta,
        "distancia_entre_ejes_hausdorff_m": round(x.hausdorff_distance(y), 2),
        "separación_en_el_límite_m": round(p.distance(q), 2),
        "distancia_del_cruce_gtfs_m": round(p.distance(g), 2),
        "estado": "Pendiente de corroboración del servicio. No computado",
    }


if __name__ == "__main__":
    print(json.dumps(comparar(), ensure_ascii=False, indent=2))
