"""Extremos comunes de la 534 y de la 026 y control del túnel de Santa Marina."""

from shapely import LineString, Point
from shapely.ops import substring

from albacete import comprobar_ancho
from altsasu import comprobar_estado
from eje_atlantico import punto
from guadarrama import troncales
from orihuela import leer

MONFRAGUE = "055300030"
DIRECTO = "055340010"
PLASENCIA = "055360010"
TUNEL = "150260015"
MONTIJO = "150260130"
GUADIANA = "045200157"
VIA_520 = "la-isla-san-nicolas:guadiana:bif-san-nicolas"
VIA_026 = "lav-plasencia-badajoz:bif-montijo-oeste-026:bif-san-nicolas"
CHAPARRAL = 8047113244
NICOLAS = 5481366964


def camino(archivo, numero, ref, extremos, *, tunel=False):
    items = leer(archivo, f"osm-026-reg-{numero}")["elements"]
    (way,) = [e for e in items if e["type"] == "way" and e["id"] == numero]
    tags = way["tags"]
    if (tags.get("railway"), tags.get("ref"), tags.get("gauge"), tags.get("tunnel") == "yes") != (
        "rail",
        ref,
        "1668",
        tunel,
    ):
        raise ValueError(f"Vía de Extremadura modificada: {numero}")
    links = way["nodes"]
    if (links[0], links[-1]) != extremos:
        raise ValueError(f"Extremos no reconocidos: {numero}")
    nodes = {n["id"]: punto(n) for n in items if n["type"] == "node"}
    return LineString([nodes[i] for i in links])


def referencias(archivo):
    anchos = leer(archivo, "ign-026-anchos")
    estados = leer(archivo, "ign-026-estados")
    enlaces = {}
    for zona, claves in [
        ("marina", ["100000000381"]),
        ("chaparral", ["100000000738", "100000000674"]),
        ("nicolas", ["60000000087", "60000000176"]),
    ]:
        ids = ["FFCC_TR" + x for x in claves]
        curvas = troncales(archivo("ign-026-" + zona), ids)
        for k, g in zip(ids, curvas, strict=True):
            # El WFS se consultó con COUNT=1 para el ancho de la 534.
            # El límite de respuesta no forma parte del identificador del arco.
            fila = anchos[k]
            comprobar_ancho({**fila, "origen": fila["origen"].removesuffix("&COUNT=1")}, k, 1668)
            # El estado del IGN para la 534 discrepa del catálogo de explotación.
            comprobar_estado(
                estados[k], k, "underConstruction" if k.endswith("0738") else "functional"
            )
            enlaces[k.removeprefix("FFCC_TR")] = g
    return enlaces


def comprobar_tunel(ign, osm, adif):
    if not (3400 < ign.length < 3404 and 3415 < osm.length < 3425):
        raise ValueError("Revisar longitudes de Santa Marina")
    a, b = [Point(ign.coords[i]) for i in (0, -1)]
    if not (18100 < adif.project(a) < 18700 and 21400 < adif.project(b) < 22100):
        raise ValueError("Revisar identificación de las bocas")
    # Las bocas están a 3,14 y 2,11 m de los nodos del túnel en OSM.
    if any(
        Point(ign.coords[i]).distance(Point(osm.coords[i])) > limite
        for i, limite in ((0, 3.2), (-1, 2.2))
    ):
        raise ValueError("Revisar bocas de Santa Marina")
    # El último lado del IGN tiene 128 m. En él la diferencia alcanza 6,20 m.
    # Hasta el penúltimo vértice, los dos ejes coinciden a menos de 30 cm.
    penultimo = Point(ign.coords[-2])
    if not 127 < ign.length - ign.project(penultimo) < 129:
        raise ValueError("Revisar vértice de salida de Santa Marina")
    if (
        LineString(ign.coords[:-1]).hausdorff_distance(
            substring(adif, adif.project(a), adif.project(penultimo))
        )
        > 0.3
        or ign.hausdorff_distance(substring(adif, adif.project(a), adif.project(b))) > 6.3
    ):
        raise ValueError("Revisar el eje de Santa Marina")


def bifurcacion(llegada, salida, ramal):
    if not llegada.coords[-1] == salida.coords[0] == ramal.coords[0]:
        raise ValueError("Revisar la aguja de El Chaparral")
    for g in (llegada, salida, ramal):
        if not g.is_simple:
            raise ValueError("Retroceso en El Chaparral")
    if ramal.intersection(salida).length > 0:
        raise ValueError("Solapamiento tras El Chaparral")


def ajustar(base, via, indice):
    misma = Point(via.coords[indice])
    if base.distance(misma) > 2:
        raise ValueError("Revisar empalme con Adif")
    return LineString(
        [*via.coords[: indice + 1], *substring(base, base.project(misma), base.length).coords[1:]]
    )


def contrastar(archivo, seccion, compartido, fin):
    ref = referencias(archivo)
    curva = camino(archivo, 1046547750, "026", (9624155059, 9624155107), tunel=True)
    comprobar_tunel(ref["100000000381"], curva, seccion(TUNEL))
    # En el fichero de OpenStreetMap el brazo que Adif numera 536
    # continúa con el rótulo 530. La referencia de línea sigue siendo Adif.
    entrada = camino(archivo, 204357471, "530", (8850710652, CHAPARRAL))
    rama = camino(archivo, 570083420, "534", (9624185412, CHAPARRAL)).reverse()
    salida = camino(archivo, 1078441571, "530", (CHAPARRAL, 276230247))
    bifurcacion(entrada, salida, rama)
    aguja = Point(entrada.coords[-1])
    if (
        max(
            Point(ref[k].coords[0]).distance(Point(seccion(code).coords[0]))
            for k, code in [("100000000738", DIRECTO), ("100000000674", PLASENCIA)]
        )
        > 1
    ):
        raise ValueError("Revisar la bifurcación en el IGN")
    # El límite de Adif cae unos 50 m antes de la punta de aguja.
    # Se transfiere ese recorrido a la 530, una sola vez.
    tx = round(seccion(MONFRAGUE).distance(aguja))
    sx = round(seccion(PLASENCIA).project(aguja))
    dx = round(seccion(DIRECTO).project(aguja))
    if (tx, sx, dx) != (50, 50, 51):
        raise ValueError("Revisar el tramo común de El Chaparral")
    tramos = {
        MONFRAGUE: ajustar(seccion(MONFRAGUE).reverse(), entrada.reverse(), 1).reverse(),
        PLASENCIA: ajustar(seccion(PLASENCIA), salida, 3),
        DIRECTO: ajustar(seccion(DIRECTO), rama, 5),
    }
    bifurcacion(tramos[MONFRAGUE], tramos[PLASENCIA], tramos[DIRECTO])
    # La prolongación en obras sigue de frente. Los trenes salen al
    # itinerario de la 520 antes del límite B3760 de la ficha de Adif.
    tramo = seccion(MONTIJO)
    acceso = camino(archivo, 209319222, "026", (2195476123, 9842695131))
    union = camino(archivo, 1340595094, "026", (9842695131, NICOLAS))
    if not (
        acceso.coords[-1] == union.coords[0]
        and union.coords[-1] == compartido.coords[0]
        and 354 < union.length < 356
    ):
        raise ValueError("Revisar enlace a la 520")
    comun = Point(union.coords[-1])
    if any(ref[k].distance(comun) > 27 for k in ("60000000087", "60000000176")):
        raise ValueError("Revisar la aguja de San Nicolás")
    a = Point(acceso.coords[0])
    if tramo.distance(a) > 1 or not 15080 < tramo.project(a) < 15090:
        raise ValueError("No se reconoce la salida de Montijo")
    # Se mantiene el corte en la aguja. El resto del eje hasta B3760
    # solo se computa en la 520 al formar los recorridos.
    camino_comun = substring(compartido, 0, compartido.project(fin))
    parte = LineString(
        [
            *substring(tramo, 0, tramo.project(a)).coords[:-1],
            *acceso.coords,
            *union.coords[1:],
            *camino_comun.coords[1:],
        ]
    )
    if not parte.is_simple or parte.distance(comun) > 0.01 or abs(parte.length - tramo.length) > 5:
        raise ValueError("Revisar continuidad desde Montijo")
    tramos[MONTIJO] = parte
    return tramos, aguja, {MONFRAGUE: tx, PLASENCIA: -sx, DIRECTO: -dx}


def llegada_san_nicolas(part, resultado, via_520, via_026):
    """Prueba de identidad de los dos ramales hasta su única aguja en común.

    Cerca de la convergencia la sola distancia a la paralela deja de distinguir
    los dos recorridos. Se exigen las dos geometrías completas de acceso, en el
    sentido de marcha y con la precisión de las coordenadas del visor.
    """
    spans, ids, max_d, ref = resultado
    ramas = part.section.san_nicolas
    if not (
        ramas
        and via_520 is not None
        and via_026 is not None
        and ref
        and VIA_520 in ids
        and len(spans) == 1
        and spans[0][0] == 0
        and 0 < part.length - spans[0][1] <= 160
    ):
        return resultado
    via, enlace = ramas
    if not (990 < via.length < 995 and 354 < enlace.length < 356):
        raise ValueError("Cambian las llegadas a San Nicolás")
    # El último trozo de la V68 debe corresponder al mismo sitio de la
    # vía de Guadiana. La vía de la 026 debe acabar en esa misma aguja.
    tramo = part.geometry
    if (
        tramo is None
        or substring(tramo, -200, tramo.length).hausdorff_distance(substring(via, -200, via.length))
        > 6
    ):
        return resultado
    for eje, publicada in ((via, via_520), (enlace, via_026)):
        extremo = Point(eje.coords[-1])
        if extremo.distance(Point(publicada.coords[-1])) > 0.1:
            return resultado
        origen = publicada.project(Point(eje.coords[0]))
        final = substring(publicada, origen, publicada.length)
        if final.hausdorff_distance(eje) > 0.1 or abs(final.length - eje.length) > 0.1:
            return resultado
    antes = spans[0][1]
    dato = {
        "línea": "la-isla-san-nicolas",
        "tramos": ids,
        "primeros_m": antes,
        "por_distancia": ref,
        "últimos_m": part.length - antes,
        "fuente": "osm-san-nicolas",
        "vía": 1072835215,
        "otra_vía": 1340595094,
        "aguja": NICOLAS,
        "tolerancia_de_identidad_m": 0.1,
    }
    return [(0, part.length)], ids, max_d, dato
