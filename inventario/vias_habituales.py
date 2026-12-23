"""La vía que toman los trenes donde el horario no la dice, según las posiciones archivadas.

El contraste está en registro/vias-20261223. Vale por sentido y para estos números. Las
excepciones observadas son anteriores al corte del inventario.
"""

from ejes import Leg

# Hacia León: Olloniego en 112 de 118 pasos situables y el río Lena en 277 de 282.
HACIA_LEON = frozenset("04060 04080 04110 04140 04170 04190 04200 04280 37190".split())
# Hacia Oviedo, la 130 por el Padrún. En Villallana, 227 de 231 pasos solo caben en el túnel.
# Los regionales 37071, 37121 y 37321 son billetes de esos mismos trenes.
HACIA_OVIEDO = frozenset(
    "04071 04091 04121 04151 04161 04181 04221 04261 04361 37071 37121 37321".split()
)
# Los 27 pasos situados entre L'Hospitalet y Sants durante el desvío van por la 276.
SANTS = "27-de-27-observados"


def cambiar(legs, eje):
    """Sustituye en el recorrido la parte que rodea el eje, en el sentido en que se recorre."""
    a, b = eje.stations[0], eje.stations[-1]
    nodos = [legs[0].origin, *(x.destination for x in legs)]
    if nodos.count(a) != 1 or nodos.count(b) != 1:
        raise ValueError(f"El recorrido no pasa una vez por {a} y {b}")
    i, j = sorted((nodos.index(a), nodos.index(b)))
    nuevo: tuple[Leg, ...] = (*legs[:i], *eje.cut(nodos[i], nodos[j]), *legs[j:])
    return nuevo


def habituales(axes, operator, numbers, legs):
    if operator != "renfe" or not legs or not numbers:
        return legs
    if not set(numbers) & (HACIA_LEON | HACIA_OVIEDO):
        return legs
    for numeros, eje, inicio in (
        (HACIA_LEON, axes["132"], "padrun-norte"),
        (HACIA_OVIEDO, axes["130-I"], "villallana-sur"),
    ):
        if not set(numbers) & numeros:
            continue
        if not set(numbers) <= numeros:
            raise ValueError(f"Números de los dos sentidos en un recorrido {sorted(numbers)}")
        nodos = [legs[0].origin, *(x.destination for x in legs)]
        otro = next(x for x in (eje.stations[0], eje.stations[-1]) if x != inicio)
        # El mismo número puede terminar algún día en León.
        if inicio not in nodos and otro not in nodos:
            return legs
        if inicio not in nodos or otro not in nodos:
            raise ValueError(f"Recorrido sin la vía {eje.key} en {sorted(numbers)}")
        if nodos.index(inicio) > nodos.index(otro):
            raise ValueError(f"Sentido inesperado en {sorted(numbers)}")
        return cambiar(legs, eje)
    return legs


def reviewed(axes, expected):
    """Cada vía paralela de Asturias se usa en un sentido. No se crea ningún tren de vuelta."""
    usos = set()
    for alterna, propios, resto in (
        ("132", HACIA_LEON, HACIA_OVIEDO),
        ("130-I", HACIA_OVIEDO, HACIA_LEON),
    ):
        eje = axes[alterna]
        a, b = eje.stations[0], eje.stations[-1]
        # En la vía principal circulan también los regionales, que no cuentan como alta velocidad.
        usos |= en_un_sentido(alterna, eje.cut(a, b), propios, expected, ("AV", "MD"))
        usos |= en_un_sentido("984", axes["984"].cut(a, b), resto, expected, ("AV",))
    return usos


def en_un_sentido(clave, legs, numeros, expected, ambitos):
    partes = {leg.part.key for leg in legs}
    sentidos, redes = set(), set()
    for p in expected.values():
        pasos = [(t, d) for t, d in p["tramos"] if t in partes]
        if not pasos or not (propias := set(p["ámbito"].split("+")) & set(ambitos)):
            continue
        trenes = {(operador, numero) for operador, numero, *_ in p["huellas"]}
        if len(pasos) != len(partes) or not trenes <= {("renfe", n) for n in numeros}:
            raise ValueError(f"Revisar los trenes de la vía {clave} {sorted(trenes)}")
        redes |= propias
        sentidos |= {d for _, d in pasos}
    if len(sentidos) > 1:
        raise ValueError(f"La vía {clave} tiene trenes en los dos sentidos")
    return {(clave, t, r, d) for t in partes for r in redes for d in sentidos}
