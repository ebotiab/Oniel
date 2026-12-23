"""Extremos de la 710 entre Castejón, Pamplona y Altsasu."""

from itertools import pairwise

from shapely import Point

from eje_atlantico import punto
from orihuela import leer
from pertus import gml_curve, xml

NORTE = "pamplona-altsasu:bif-km-231-5:altsasu"
ENTRADA = "castejon-pamplona:tafalla:pamplona"
SALIDA = "pamplona-altsasu:pamplona:uharte-arakil"
VITORIA = "vitoria-irun:bif-altsasu:altsasu"
DONOSTIA = "vitoria-irun:altsasu:brinkola"
PAMPLONA = 6767679659
ALTSASU = 6575022945
UNION = 1189448456


def elementos(archivo, numero, tipo):
    registros = leer(archivo, f"osm-navarra-{numero}")["elements"]
    (ficha,) = (r for r in registros if r["type"] == tipo and r["id"] == numero)
    return ficha, {r["id"]: r for r in registros if r["type"] == "node"}


def comprobar_relacion(miembros, parada, pasos):
    vias = [m["ref"] for m in miembros if m["type"] == "way"]
    stops = [m["ref"] for m in miembros if m["type"] == "node" and m["role"] == "stop"]
    if (
        stops.count(parada) != 1
        or any(vias.count(i) != 1 for i in pasos)
        or not set(pairwise(pasos)).issubset(pairwise(vias))
    ):
        raise ValueError(f"Revisar el paso por la 710 en {parada}")


def referencia(archivo, adif):
    for numero, parada, pasos in [
        (6842917, PAMPLONA, (1265741444,)),
        (6843273, ALTSASU, (23487835, 699773058)),
    ]:
        comprobar_relacion(elementos(archivo, numero, "relation")[0]["members"], parada, pasos)
    for numero, paradas in ((9994090, {PAMPLONA}), (9036390, {254354338, 1697807801})):
        grupo = elementos(archivo, numero, "relation")[0]
        if not paradas.issubset(
            m["ref"] for m in grupo["members"] if m["type"] == "node" and m["role"] == "stop"
        ):
            raise ValueError(f"Revisar el área de parada {numero}")
    arcos = {
        n.findtext(".//{*}localId"): gml_curve(n)
        for nom in ("pamplona", "altsasu")
        for n in xml(archivo(f"ign-{nom}-710")).findall(".//{*}RailwayLink")
    }
    puntos = {}
    for via, nodo, ref, arco in [
        (1265741444, PAMPLONA, "710", 610),
        (23487835, ALTSASU, "710", 767),
        (91904019, 254354338, "100", 657),
        (157547248, 1697807801, "100", 657),
        (699773058, UNION, "100", None),
    ]:
        ficha, nodos = elementos(archivo, via, "way")
        if (
            any(
                ficha["tags"].get(k) != v
                for k, v in (("gauge", "1668"), ("railway", "rail"), ("ref", ref))
            )
            or nodo not in ficha["nodes"]
        ):
            raise ValueError(f"Revisar la vía {via}")
        pt = punto(nodos[nodo])
        if arco is not None:
            if (
                nodos[nodo].get("tags", {}).get("public_transport") != "stop_position"
                or pt.distance(arcos[f"FFCC_TR31{arco:010d}"]) > 2.2
            ):
                raise ValueError(f"Revisar el andén {nodo}")
        if via in (91904019, 23487835, 699773058):
            if ficha["nodes"][-1 if via == 699773058 else 0] != UNION or (
                UNION in puntos and not puntos[UNION].equals(punto(nodos[UNION]))
            ):
                raise ValueError("Revisar el enlace al norte de Altsasu")
            puntos[UNION] = punto(nodos[UNION])
        puntos[nodo] = pt
    # Los extremos de catálogo son referencias de estación. En Altsasu
    # no coinciden con la posición de parada ni con la aguja del norte.
    if (
        any(
            puntos[n].distance(adif[k]) > radio
            for n, k, radio in [
                (PAMPLONA, "017100030", 4),
                (PAMPLONA, "017100040", 1),
                (ALTSASU, "017100010", 45),
                (254354338, "011000380", 2),
                (UNION, "011000380", 3),
            ]
        )
        or not 348 < puntos[ALTSASU].distance(puntos[UNION]) < 355
    ):
        raise ValueError("Revisar la correspondencia de los andenes de Navarra con Adif")
    return puntos


def contraste(puntos, tramos):
    llegada = Point(tramos[ENTRADA].coords[-1])
    salida = Point(tramos[SALIDA].coords[0])
    norte = Point(tramos[NORTE].coords[-1])
    a = Point(tramos[VITORIA].coords[-1])
    b = Point(tramos[DONOSTIA].coords[0])
    return {
        "salto_pamplona_m": round(llegada.distance(salida), 3),
        "distancia_parada_710_m": round(norte.distance(puntos[ALTSASU]), 3),
        "separación_andenes_m": round(norte.distance(b), 3),
        "coincide": llegada.equals(salida)
        and llegada.distance(puntos[PAMPLONA]) < 0.2
        and norte.distance(puntos[ALTSASU]) < 0.2
        and a.equals(b)
        and 24 < norte.distance(b) < 40
        and max(b.distance(puntos[n]) for n in (254354338, 1697807801)) < 18,
    }
