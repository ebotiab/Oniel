"""Dependencias físicas de Adif que el horario no presenta como paradas.

El control usa el conjunto completo de paradas de los patrones esperados, incluido
el servicio en días distintos de la fecha de referencia del mapa.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Paso:
    tramo: str
    nodo: str
    vecinos: frozenset[str]
    motivo: str


PASOS = {
    "15301": Paso(
        "061300250",
        "villabona-de-asturias",
        frozenset(("oviedo", "calzada-de-asturias", "salida-villabona")),
        "Bifurcación hacia Avilés o Gijón",
    ),
    "22202": Paso(
        "068100060",
        "louredo-valos",
        frozenset(("o-porrino", "aguja-redondela")),
        "Estación en el tramo en obras entre Guillarei y Redondela",
    ),
    "22203": Paso(
        "068100060",
        "as-gandaras",
        frozenset(("aguja-guillarei-norte", "o-porrino")),
        "Apartadero de As Gándaras en el tramo en obras",
    ),
    "22401": Paso(
        "068140020",
        "tui",
        frozenset(("aguja-guillarei-tui", "frontera-tui")),
        "Paso del Celta hasta la frontera, con transbordo a Valença",
    ),
    "31004": Paso(
        "068200005",
        "castronuno",
        frozenset(("nava-del-rey", "toro")),
        "Paso del regional de Sanabria",
    ),
    "31007": Paso(
        "068200015",
        "monte-la-reina",
        frozenset(("toro", "zamora")),
        "Paso del regional de Sanabria",
    ),
    "31111": Paso(
        "068220020",
        "san-pedro-de-las-herrerias",
        frozenset(("cabanas-de-aliste", "linarejos-pedroso")),
        "Paso del regional de Sanabria",
    ),
    "54301": Paso(
        "044220050",
        "fuente-de-piedra",
        frozenset(("inicio-catenaria-fuente-de-piedra", "aguja-antequera-norte")),
        "Salida de la línea 422 hacia Antequera-Santa Ana",
    ),
}
ACCESO = "guillarei-tui:guillarei:aguja-guillarei-tui"
CURVA = "enlace-guillarei:aguja-guillarei-norte:aguja-guillarei-tui"
PASO_TUI = "guillarei-tui:aguja-guillarei-tui:tui"


def pasos(dependencias, secciones, estaciones, tramos, revisados, paradas, suspendidas):
    """La ausencia en un horario nunca basta para justificar una estación."""
    revisiones = {}
    for codigo, punto in PASOS.items():
        if codigo in paradas or codigo in suspendidas:
            continue
        if estaciones.get(codigo) != {punto.nodo} or punto.tramo not in secciones:
            continue
        datos = dependencias.get(codigo, {}).get("properties", {})
        if datos.get("COD_ESTADO") != "EX" or datos.get("COD_TRAMO") != punto.tramo:
            continue
        vecinos = []
        for clave in tramos:
            _, origen, destino = clave.split(":")
            if punto.nodo in (origen, destino):
                if clave not in revisados:
                    break
                vecinos.append(destino if origen == punto.nodo else origen)
        else:
            if len(vecinos) == len(punto.vecinos) and set(vecinos) == punto.vecinos:
                revisiones[codigo] = punto
    return revisiones


def acceso_guillarei(secciones, ejes, tramos, revisados, itinerarios):
    """Distingue entrar en Guillarei de recorrer el enlace directo de la 816."""
    acceso = secciones.get("068140010")
    curva = secciones.get("068160010")
    if not acceso or not curva or "814" not in ejes or "816" not in ejes:
        return False
    if ACCESO not in tramos or ACCESO in revisados or tramos[ACCESO][1]:
        return False
    return (
        (acceso.origin, acceso.destination, acceso.length) == ("22200", "A2240", 858)
        and (curva.origin, curva.destination, curva.length) == ("A2220", "A2240", 988)
        and ejes["816"].stations == ("A2220", "A2240")
        and ejes["814"].stations == ("A2240", "22401", "22403")
        and {CURVA, PASO_TUI} <= revisados
        and not any(k.startswith("068140010:") for k in itinerarios)
    )
