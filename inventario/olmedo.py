"""Una sola plataforma en Olmedo y los empalmes de Medina y Zamora."""

from shapely import LineString, Point
from shapely.ops import linemerge, substring

from albacete import comprobar_ancho
from altsasu import comprobar_estado
from eje_atlantico import punto
from guadarrama import troncales
from orihuela import leer
from sagunt import seguir

OLMEDO = "169820010"
MEDINA = "169820020"
CAMBIO = "161900010"
GOLOSA = "011880010"
LLEGADA = "011200003"
SALIDA = "011200005"
AV = "169820050"
IBERICA = "068200025"
MIXTA = "169820065"
VALORIO = "068220015"
CASARES = "169820130"
AGUJA = "medina-av-salamanca"


def hito(archivo, numero, tipo):
    (nodo,) = leer(archivo, f"osm-982-reg-{numero}")["elements"]
    if (
        nodo["id"] != numero
        or nodo["type"] != "node"
        or nodo.get("tags", {}).get("railway") != tipo
    ):
        raise ValueError(f"Revisar el nodo {numero}")
    return punto(nodo)


def via(archivo, numero, ref, ancho, *, servicio=None, tunel=False):
    datos = leer(archivo, f"osm-982-reg-{numero}")["elements"]
    (tramo,) = [t for t in datos if t["type"] == "way" and t["id"] == numero]
    tags = tramo["tags"]
    if (
        tags.get("railway") != "rail"
        or tags.get("ref") != ref
        or tags.get("gauge") != str(ancho)
        or tags.get("service") != servicio
        or (tunel and tags.get("tunnel") != "yes")
    ):
        raise ValueError(f"Revisar la vía {numero} entre Olmedo y Ourense")
    nodos = {n["id"]: punto(n) for n in datos if n["type"] == "node"}
    return LineString([nodos[i] for i in tramo["nodes"]])


def extremo(g, i):
    return Point(g.coords[i])


def orientar(arcos, origen):
    linea = linemerge(arcos)
    if not isinstance(linea, LineString) or not linea.is_simple:
        raise ValueError("Discontinuidad en el corredor de Zamora")
    if extremo(linea, -1).distance(origen) < extremo(linea, 0).distance(origen):
        linea = linea.reverse()
    return linea


def sustituir_inicio(tramo, inicio):
    punto_final = extremo(inicio, -1)
    if tramo.distance(punto_final) > 5:
        raise ValueError("Revisar el empalme con V68")
    resto = substring(tramo, tramo.project(punto_final), tramo.length)
    return LineString([*inicio.coords, *resto.coords[1:]])


def trazados(archivo, seccion):
    anchos = leer(archivo, "ign-982-reg-anchos")
    estados = leer(archivo, "ign-982-reg-estados")
    if len(anchos) != 73 or estados.keys() != anchos.keys():
        raise ValueError("Revisar ancho y estado de las vías de la 982 y sus enlaces")

    def ign(zona, ancho, *numeros, estado="functional"):
        prefijo = {"olm": 47, "med": 47, "zam": 49, "val": 49, "tab": 32}[zona]
        codigos = [f"FFCC_TR{prefijo}{x:010}" for x in numeros]
        for k in codigos:
            comprobar_estado(estados[k], k, estado)
            if ancho is not None:
                comprobar_ancho(anchos[k], k, ancho)
        return troncales(archivo("ign-982-" + zona), codigos)

    def ejes(ref, ancho, *numeros):
        return [via(archivo, i, ref, ancho) for i in numeros]

    # Una sola longitud de la 982. El IGN distingue la curva operativa
    # de la anterior, aún próxima a una de las líneas dibujadas en OSM.
    entrada = hito(archivo, 2143766512, "switch")
    salida = hito(archivo, 1128789869, None)
    arcos = ejes("982", 1435, 219692084, 219692088, 262846139, 262846133, 230981786)
    curva = orientar(arcos, entrada)
    actual = orientar(ign("olm", 1435, 740, 783, 661, 664, 663, 662, 40, 38), entrada)
    ign("olm", 1435, 124, 224, 361, 172, 393, estado="disused")
    if (
        extremo(curva, 0) != entrada
        or extremo(curva, -1) != salida
        or not seguir(actual, curva, 6)
        or not seguir(actual, seccion(OLMEDO), 4)
    ):
        raise ValueError("No se reconoce la salida de Olmedo")

    # En Os Casares coinciden las bocas, pero la cuerda entre ellas
    # se aparta hasta 269 m del trazado curvo.
    (tunel,) = ign("tab", 1435, 846)
    for i in (516204230, 971689216):
        osm = via(archivo, i, "982", 1435, tunel=True)
        if any(extremo(osm, j).distance(extremo(tunel, k)) > 13 for j, k in ((0, -1), (-1, 0))):
            raise ValueError("Revisar las bocas de Os Casares")
    if not seguir(tunel, seccion(CASARES), 12):
        raise ValueError("Revisar el trazado de Os Casares")

    # La 190 y la 982 parten de la misma dependencia. Hasta la aguja
    # de la 190 hay una sola plataforma. La 188 termina en la confluencia
    # con la 120, antes de que acabe la polilínea administrativa.
    desvio = hito(archivo, 4934361912, "switch")
    cambio = hito(archivo, 4934361918, "gauge_conversion")
    golosa = hito(archivo, 2232327713, None)
    uic = orientar(ejes("190", 1435, 1513727187, 503093156, 1442229459), desvio)
    iberico = orientar(
        ejes("188", 1668, 1442229460, 1442229461, 386743040, 1442229463, 1442229464, 1442229462),
        cambio,
    )
    principal = via(archivo, 742586820, "120", 1668)
    if (
        extremo(uic, 0) != desvio
        or extremo(uic, -1) != cambio
        or extremo(iberico, 0) != cambio
        or extremo(iberico, -1) != golosa
        or extremo(principal, 0) != golosa
        or not seguir(orientar(ign("med", 1435, 785, 784, 673), desvio), uic, 8)
        or not seguir(iberico, seccion(GOLOSA), 20)
    ):
        raise ValueError("Revisar el paso por el cambiador de Medina")
    av = seccion(MEDINA)
    previa = seccion(CAMBIO)
    bifurcacion = av.project(desvio)
    if (
        av.distance(desvio) > 5
        or not 755 < bifurcacion < 761
        or not seguir(substring(previa, 0, previa.project(desvio)), av, 16)
        or not 75 < extremo(previa, -1).distance(cambio) < 82
        or not 345 < seccion(GOLOSA).length - seccion(GOLOSA).project(golosa) < 353
    ):
        raise ValueError("Revisar el extremo de la 190 o de la 188")
    llegada, salida = seccion(LLEGADA), seccion(SALIDA)
    metros = llegada.length - llegada.project(golosa)
    if (
        not 183 < metros < 189
        or llegada.distance(golosa) > 9
        or not seguir(substring(llegada, llegada.project(golosa), llegada.length), principal, 9)
        or not seguir(substring(salida, 0, 300), principal, 6)
    ):
        raise ValueError("Revisar el punto de unión de la 120")
    anterior = substring(llegada, 0, llegada.project(golosa))
    posterior = substring(llegada, llegada.project(golosa), llegada.length)
    # El nudo de la 982 queda a menos de cinco metros en V68. El
    # corte debe dejar ambos brazos en la misma coordenada de la aguja.
    pie = substring(av, 0, bifurcacion)
    resto = substring(av, bifurcacion, av.length)
    cambios = {
        MEDINA: LineString([*pie.coords[:-1], desvio, *resto.coords[1:]]),
        CAMBIO: uic,
        GOLOSA: iberico,
        LLEGADA: LineString([*anterior.coords[:-1], golosa]),
        SALIDA: LineString([golosa, *posterior.coords[1:-1], *salida.coords]),
    }

    # A la salida de Zamora se mantienen separados los anchos hasta
    # la primera aguja de la vía mixta. Allí se unen la 820 y la 982.
    aguja = hito(archivo, 6386777927, "switch")
    valorio = hito(archivo, 6386828902, "switch")
    acceso_av = orientar(ejes("982", 1435, 972336789, 457331235), aguja)
    acceso_iberico = orientar(
        [
            via(archivo, 233145721, "820", 1668),
            # Se utiliza solo la parte comprendida entre el centro de la
            # estación y la vía de salida, sin añadir las vías de apartado.
            via(archivo, 233145717, None, 1668, servicio="siding"),
        ],
        aguja,
    )
    mixta = orientar(
        ejes(
            "982",
            "1435;1668",
            675732527,
            47096324,
            47096323,
            62334605,
            62334603,
            650615587,
            682008403,
        ),
        aguja,
    )
    for k, g in [(AV, acceso_av), (IBERICA, acceso_iberico)]:
        raiz = seccion(k)
        if (
            extremo(g, 0) != aguja
            or not 44 < extremo(raiz, -1).distance(aguja) < 51
            or not seguir(raiz, g.reverse(), 5 if k == AV else 22)
        ):
            raise ValueError(f"Revisar el andén de Zamora en {k}")
        cambios[k] = substring(g, g.project(extremo(raiz, 0)), 0)
    # El IGN no indica ancho nominal en los arcos de tercer carril.
    # Se exige el código MI de V68 y los dos anchos en cada vía de OSM.
    doble = orientar(ign("val", None, 142, 317, 291, 182), aguja)
    if (
        extremo(mixta, 0) != aguja
        or extremo(mixta, -1) != valorio
        or not seguir(doble, mixta, 5)
        or not seguir(mixta, seccion(MIXTA), 15)
        or not seguir(orientar(ign("zam", 1435, 164, 179, 408), aguja), acceso_av, 3)
    ):
        raise ValueError("Revisar la vía de tres carriles de Zamora")
    cambios[MIXTA] = mixta

    # Desde Valorio, la 822 usa el trazado nuevo antes de recuperar
    # la plataforma histórica. Se conserva la longitud de catálogo.
    vieja = seccion(VALORIO)
    actual = orientar(ejes("822", 1668, 650388949, 650391386, 650391384), valorio)
    tramos = ign("val", 1668, 53, 214, 460)
    anteriores = ign("val", 1668, 171, 162, 293, estado="disused")
    if (
        extremo(actual, 0) != valorio
        or any(not seguir(t, actual, 4) for t in tramos)
        or any(not seguir(t, vieja, 2) for t in anteriores)
        or not 10165 < vieja.project(extremo(actual, -1)) < 10196
    ):
        raise ValueError("Revisar la salida de Valorio hacia Sanabria")
    cambios[VALORIO] = sustituir_inicio(vieja, actual)
    return cambios, desvio, cambio, golosa, aguja, valorio, round(metros)


ACCESOS = {
    AV: "lav-olmedo-ourense:zamora:aguja-zamora",
    IBERICA: "medina-zamora-sanabria:zamora:aguja-zamora",
}


def acceso_a_zamora(resultado, parte, publicados):
    """Cotejar en ambas direcciones la punta de la aguja de tres carriles."""
    intervalos, ids, desvio, ref = resultado
    codigo = parte.section.key
    nombre = ACCESOS[codigo]
    if (
        not ref
        or len(intervalos) != 1
        or set(ids) != {nombre}
        or nombre not in publicados
        or parte.start
        or parte.end != parte.section.length
        or parte.a != "30200"
        or parte.b != "B3019"
    ):
        return resultado
    i, j = intervalos[0]
    # Se conserva la ventaja mínima de 3 m sobre la plataforma contigua
    # salvo donde ambas vías se juntan. Un hueco interior impide la prueba.
    if i or not 0 < parte.length - j <= 50:
        return resultado
    eje = parte.section.path
    via = publicados[nombre]
    if not isinstance(via, LineString) or not via.is_simple or via.length < 400:
        return resultado
    # El centro común de la estación se proyecta en dos andenes distintos.
    # En la punta los últimos 60 m incluyen todo el intervalo por decidir.
    tolerancia = 2 if codigo == AV else 14
    punta = substring(eje, -60, eje.length)
    otra = substring(via, -60, via.length)
    if (
        not seguir(eje, via, tolerancia)
        or not seguir(via, eje, tolerancia)
        or not seguir(punta, otra, 0.2)
        or not seguir(otra, punta, 0.2)
        or extremo(eje, -1).distance(extremo(via, -1)) > 0.1
    ):
        return resultado
    return (
        [(0, parte.length)],
        ids,
        desvio,
        {
            **ref,
            "aguja": 6386777927,
            "continuidad_hasta_la_aguja": [j, parte.length],
            "longitud_de_control_m": 60,
            "distancia_máxima_bidireccional_en_la_punta_m": round(
                punta.hausdorff_distance(otra), 3
            ),
            "contraste": "V68, IGN y OpenStreetMap. Dos anchos hasta la incorporación a la vía mixta.",
        },
    )
