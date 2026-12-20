"""Agujas, andenes y trazados distintos del Eje Atlántico, de sur a norte."""

from shapely import LineString, Point
from shapely.ops import linemerge, substring

from albacete import comprobar_ancho
from altsasu import operativa
from guadarrama import troncales
from orihuela import leer
from pertus import TO_GRID
from sagunt import seguir

VIGO = "068500010"
PONTEVEDRA = "068240025"
DIRECTA = "068240027"
PORTELA = "068280003"
VILAGARCIA = "068240037"
PADRON = "068180020"
ULLA = "068240043"
OSEBE = "068240044"
EJE = "eje-atlantico"
VARIANTE = "faxil-san-amaro"
TRAMOS = {
    DIRECTA: (EJE + ":bif-faxil:bif-san-amaro",),
    PORTELA: (VARIANTE + ":bif-faxil:portela", VARIANTE + ":portela:bif-san-amaro"),
}


def punto(nodo):
    return Point(TO_GRID(nodo["lon"], nodo["lat"]))


def hito(archivo, numero, tipo="switch"):
    (nodo,) = leer(archivo, f"osm-824-reg-{numero}")["elements"]
    if nodo["id"] != numero or nodo["type"] != "node" or nodo["tags"]["railway"] != tipo:
        raise ValueError(f"Revisar el nodo {numero}")
    return punto(nodo)


def via(archivo, numero, ref, *, cruce=False, tunel=False):
    datos = leer(archivo, f"osm-824-reg-{numero}")["elements"]
    (tramo,) = [t for t in datos if t["type"] == "way"]
    tags = tramo["tags"]
    if (
        tramo["id"] != numero
        or tags.get("ref") != ref
        or tags.get("railway") != "rail"
        or tags.get("gauge") != "1668"
        or tags.get("service") != ("crossover" if cruce else None)
        or (tunel and tags.get("tunnel") != "yes")
    ):
        raise ValueError(f"Vía sin identificar en el Eje Atlántico, {numero}")
    nodos = {n["id"]: n for n in datos if n["type"] == "node"}
    return LineString([punto(nodos[i]) for i in tramo["nodes"]])


def norte(arcos):
    union = linemerge(arcos)
    if not isinstance(union, LineString) or not union.is_simple:
        raise ValueError("Discontinuidad en el Eje Atlántico")
    return union if union.coords[0][1] < union.coords[-1][1] else union.reverse()


def junto(eje, aguja, *, inicio):
    coords = list(eje.coords)
    coords[0 if inicio else -1] = aguja.coords[0]
    return LineString(coords)


def trazados(archivo, seccion):
    """Referencias comunes a todos los cortes. No se utiliza la geometría del visor."""
    anchos = leer(archivo, "ign-824-reg-anchos")
    estados = leer(archivo, "ign-824-reg-estados")
    if len(anchos) != 46 or anchos.keys() != estados.keys():
        raise ValueError("Falta el estado o el ancho de un tramo del Eje Atlántico")

    def ign(zona, *numeros):
        codigos = ["FFCC_TR" + x for x in numeros]
        for k in codigos:
            comprobar_ancho(anchos[k], k, 1668)
            operativa(estados[k], k)
        return troncales(archivo("ign-824-" + zona), codigos)

    for zona, clave, codigo, numero in [
        ("vil", VILAGARCIA, "360000001119", 56127438),
        ("pad", "068240042", "360000000903", 143298054),
        ("sur", "068220125", "150000000261", 256892234),
        ("sur", "068220125", "150000000996", 256892074),
        ("cor", "068220135", "150000000981", 256886039),
    ]:
        (tunel,) = ign(zona, codigo)
        osm = via(archivo, numero, clave[2:5], tunel=True)
        distancias = [
            max(Point(tunel.coords[i]).distance(Point(orden.coords[i])) for i in (0, -1))
            for orden in (osm, osm.reverse())
        ]
        if not seguir(tunel, seccion(clave), 5) or min(distancias) > 8:
            raise ValueError(f"Revisar los extremos y el eje del túnel {numero}")

    origen = hito(archivo, 6327458784, "stop")
    urzaiz = seccion(VIGO)
    andenes = [via(archivo, n, None) for n in (656611169, 656611168)]
    (entrada,) = ign("urz", "360000000071")
    if (
        not 147 < urzaiz.project(origen) < 149
        or origen.distance(urzaiz) > 3
        or origen.distance(andenes[0]) > 0.1
        or not seguir(substring(urzaiz, 0, 320), andenes[0], 6)
        or not seguir(substring(urzaiz, 0, 320), andenes[1].reverse(), 6)
        or not seguir(entrada, urzaiz, 11)
    ):
        raise ValueError("Revisar el andén de Vigo-Urzáiz")

    # En Angueira las dos geometrías del gestor continúan juntas desde la aguja
    # hasta la dependencia B2302. El tramo común se asigna a la salida hacia Osebe.
    ang = hito(archivo, 6150637679)
    padron, ulla, osebe = map(seccion, (PADRON, ULLA, OSEBE))
    sur, directa, comun = ign("ang", "150000001186", "150000000362", "150000000745")
    if (
        sur.coords[-1] != directa.coords[-1]
        or directa.coords[-1] != comun.coords[0]
        or not seguir(sur, via(archivo, 728864203, "818"), 4)
        or not seguir(sur, padron, 22)
        or not seguir(directa, ulla, 10)
        or not seguir(comun, ulla, 10)
        or not seguir(comun, padron, 10)
    ):
        raise ValueError("Revisar las vías del Ulla y Padrón en Angueira")
    for n, ref, extremo in ((728864203, "818", -1), (364251324, "824", -1), (656613792, "824", 0)):
        if not Point(via(archivo, n, ref).coords[extremo]).equals(ang):
            raise ValueError("Falta una rama de la bifurcación Angueira")
    cola = substring(padron, padron.project(ang), padron.length)
    tronco = substring(ulla, ulla.project(ang), ulla.length)
    if (
        not 217 < cola.length < 220
        or not seguir(cola, tronco, 10)
        or not seguir(tronco, cola, 10)
        or not seguir(tronco, via(archivo, 656613792, "824"), 5)
    ):
        raise ValueError("Revisar la longitud compartida al norte de Angueira")
    fondos = {
        PADRON: junto(substring(padron, 0, padron.project(ang)), ang, inicio=False),
        ULLA: junto(substring(ulla, 0, ulla.project(ang)), ang, inicio=False),
        OSEBE: norte([junto(tronco, ang, inicio=True), osebe]),
    }

    # Los extremos de las polilíneas de la V68 no caen en las agujas. Se
    # conserva la longitud nominal entre los PK y se reparte el dibujo.
    san = hito(archivo, 1985546356)
    fax = hito(archivo, 5528007112)
    ramal = hito(archivo, 5528007109)
    a = seccion(DIRECTA)
    v = seccion(PORTELA)
    if (
        san.distance(via(archivo, 301045229, "824")) > 0.1
        or via(archivo, 301045229, "824").coords[-1] != via(archivo, 1571419567, "824").coords[0]
        or fax.distance(via(archivo, 301045262, "824")) > 0.1
        or not 427 < a.project(san) < 429
        or not 403 < a.length - a.project(fax) < 406
    ):
        raise ValueError("Revisar el San Amaro y Faxil de la 824")
    enlace = via(archivo, 296849482, None, cruce=True)
    lado = via(archivo, 766753689, "828")
    portela = norte(
        [via(archivo, i, "828") for i in (174813278, 766753691, 48454637, 766753690, 1497708891)]
        + [enlace]
    )
    if (
        Point(portela.coords[0]) != san
        or Point(portela.coords[-1]) != fax
        or Point(enlace.coords[-1]) != ramal
        or Point(lado.coords[-1]) != ramal
        or not 219 < enlace.length < 220
        or not 4260 < portela.length < 4261
        or not seguir(substring(v, v.project(san), v.project(ramal)), portela, 9)
    ):
        raise ValueError("Revisar el itinerario por Portela")
    eje = substring(a, a.project(san), a.project(fax))
    fondos[DIRECTA] = junto(junto(eje, san, inicio=True), fax, inicio=False)
    fondos[PORTELA] = portela
    acceso, aguja = ign("fax", "360000001278", "360000000176")
    if (
        acceso.coords[-1] != aguja.coords[0]
        or fax.distance(punto_final := Point(acceso.coords[-1])) > 12
        or punto_final.distance(a) > 5
        or not seguir(acceso, a, 5)
    ):
        raise ValueError("Revisar la continuidad de la vía directa en Faxil")
    fondos[VILAGARCIA] = norte(
        [junto(substring(a, a.project(fax), a.length), fax, inicio=True), seccion(VILAGARCIA)]
    )

    # A la salida de Pontevedra el trazado de Adif se aparta de las dos
    # curvas del IGN. Se conservan las progresivas y los enlaces contiguos.
    p = seccion(PONTEVEDRA)
    curva = norte(ign("pon", "360000001301", "360000001303", "360000001304", "360000000052"))
    final = norte(ign("san", "360000000451", "360000001280", "360000000952", "360000000979"))
    i, j, k = [p.project(Point(g.coords[x])) for g, x in ((curva, 0), (curva, -1), (final, 0))]
    if (
        not 1998 < i < 2002
        or not 3402 < j < 3405
        or not 5688 < k < 5694
        or Point(final.coords[-1]).distance(san) > 24
    ):
        raise ValueError("Revisar las curvas de Pontevedra")
    previo = junto(substring(p, 0, i), Point(curva.coords[0]), inicio=False)
    entre = junto(
        junto(substring(p, j, k), Point(curva.coords[-1]), inicio=True),
        Point(final.coords[0]),
        inicio=False,
    )
    fondos[PONTEVEDRA] = norte(
        [previo, curva, entre, final, LineString([final.coords[-1], san.coords[0]])]
    )
    return fondos, round(cola.length), origen


def extremos(resultado, parte, publicados):
    """Prueba de continuidad hasta cada aguja cuando las dos vías convergen.

    Se mantiene la ventaja de tres metros para el cuerpo de la variante.
    En las dos puntas se coteja la trayectoria entera con la suya y en
    orden, entre las dos agujas. No se admiten huecos interiores.
    """
    intervalos, ids, desvio, ref = resultado
    codigo = parte.section.key
    nombres = TRAMOS[codigo]
    if (
        len(intervalos) != 1
        or not ref
        or not set(ids) & set(nombres)
        or not all(k in publicados for k in nombres)
    ):
        return resultado
    i, j = intervalos[0]
    # En ambos accesos las dos vías se separan diez metros en menos de
    # cien. Portela divide su itinerario en dos. Solo se puede completar
    # el extremo que toca la aguja, nunca el extremo de la estación.
    if i and (parte.start or i > 100):
        return resultado
    if j < parte.length and (parte.end != parte.section.length or j < parte.length - 100):
        return resultado
    if (i, j) == (0, parte.length):
        return resultado
    camino = linemerge([publicados[k] for k in nombres])
    if not isinstance(camino, LineString) or not camino.is_simple:
        return resultado
    camino = camino.reverse()
    patron = parte.section.path
    tolerancia = 8 if codigo == DIRECTA else 0.2
    if (
        any(Point(camino.coords[x]).distance(Point(patron.coords[x])) > 0.15 for x in (0, -1))
        or not seguir(camino, patron, tolerancia)
        or not seguir(patron, camino, tolerancia)
    ):
        return resultado
    cambios = [[parte.start, parte.start + i]] if i else []
    if j < parte.length:
        cambios.append([parte.start + j, parte.end])
    return (
        [(0, parte.length)],
        ids,
        desvio,
        {
            **ref,
            "agujas": [1985546356, 5528007112],
            "continuidad_hasta_las_agujas": cambios,
            "trazado": list(nombres),
            "distancia_máxima_bidireccional_m": round(camino.hausdorff_distance(patron), 2),
            "contraste": "V68, IGN y OpenStreetMap. Las cotas de separación se aplican fuera de los intervalos de las agujas.",
        },
    )
