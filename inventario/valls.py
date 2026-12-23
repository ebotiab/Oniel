"""Dos horarios de Renfe y los dos extremos del plan de transporte en Valls y Reus.

El GTFS autonómico da fragmentos, números distintos y otros trenes. Solo se
descuenta un fragmento si coinciden su día, paradas y horas con el tren nacional
tras cotejar las diferencias registradas. En la línea de Caspe se contrastan también los
cuadros de Rodalies. Se mantienen los tres horarios sin oferta nacional.
"""

from collections import Counter
from dataclasses import replace
from datetime import date

from caspe import CASPE, corregir_passeig, version_de_navidad, versiones_de_enero
from castelldefels import PLAN
from r16 import por_fecha

PLANA = "73100"
VICENC = "71600"
LLEIDA = "78400"
FRANCA = "79400"
BORJAS = "73003"
LANZADERAS = {str(n) for n in range(33500, 33510)}
PUNTOS = {CASPE, "71400", PLANA, BORJAS, "76004", "76003"}
# Correspondencias por circulación, nunca por sustitución de un prefijo.
ALIAS = {
    "15039": "15019",
    "17050": "15014",
    "30509": "15009",
    "30512": "15036",
    "30518": "15038",
    "30519": "15039",
    "30530": "15030",
    "30531": "15031",
    "30542": "15042",
    "30501": "17501",
    "30505": "17505",
    "30550": "17050",
    "30556": "17056",
    "33537": "15035",
    "33550": "17050",
    "33554": "17056",
    "33571": "17501",
    "33575": "17505",
    "15037": "15035",
    **{f"3356{i}": f"3556{i}" for i in (1, 2, 3, 4, 5, 7, 8, 9)},
}
# Tabla Sant Vicenç del plan de Castelldefels, hacia Valls o Tarragona.
SALIDAS = {
    "15001": "07:49",
    "15003": "08:49",
    "15005": "10:49",
    "15007": "11:49",
    "15009": "13:49",
    "15011": "15:19",
    "15013": "16:19",
    "15015": "17:49",
    "15017": "19:19",
    "15019": "20:49",
    "15021": "22:19",
    "15023": "22:49",
    "15031": "07:19",
    "15033": "14:49",
    "15039": "19:49",
    "15041": "08:16",
    "15043": "15:46",
    "15045": "18:16",
    "15047": "20:16",
    "15053": "12:49",
    "15055": "21:19",
}
LLEGADAS = {
    "15000": "06:19",
    "15002": "06:49",
    "15004": "09:19",
    "15006": "10:19",
    "15010": "13:19",
    "15012": "14:19",
    "15014": "15:49",
    "15016": "17:19",
    "15018": "17:49",
    "15020": "18:49",
    "15022": "20:19",
    "15024": "21:50",
    "15030": "08:19",
    "15034": "09:50",
    "15036": "12:19",
    "15038": "19:19",
    "15040": "07:19",
    "15042": "09:51",
    "15044": "17:23",
    "15046": "19:51",
    "15050": "07:50",
    "15052": "15:19",
}


def segundos(hora):
    h, m = map(int, hora.split(":"))
    return (h * 60 + m) * 60


def hora_ferroviaria(t, huella):
    """En las paradas de transbordo se conserva solo la hora del tren."""
    if t.source != "renfe" or len(huella) < 2:
        return
    n = t.number
    corregir_passeig(t, huella)
    if n == "35569" and t.dates and t.dates <= PLAN:
        if huella[1] != ("71503", 84480, 84480, True, True):
            raise ValueError("Cotejar el 33569 de Torredembarra en el cuadro de la R15")
        huella[1] = ("71503", 84480, 84540, True, True)
    if LLEIDA in t.sequence and PLANA in t.sequence:
        if huella[0][0] == PLANA:
            _, _, d, sube, _ = huella[0]
            huella[0] = (PLANA, d, d, sube, False)
        elif huella[-1][0] == PLANA:
            _, a, _, _, baja = huella[-1]
            huella[-1] = (PLANA, a, a, False, baja)
        else:
            raise ValueError(f"Falta el transbordo en La Plana del {n}")
    if n not in SALIDAS and n not in LLEGADAS:
        return
    if not t.dates or not t.dates <= PLAN or FRANCA not in t.sequence:
        return
    if n in SALIDAS:
        hora = segundos(SALIDAS[n])
        codigo, _, salida, sube, _ = huella[0]
        diferencia = 0 if n in {"15045", "15047", "15053"} else 60
        if codigo != VICENC or not sube or salida + diferencia != hora:
            raise ValueError(f"Cotejar salida de Sant Vicenç en el {n}")
        huella[0] = (VICENC, hora, hora, True, False)
    else:
        codigo, llegada, _, _, baja = huella[-1]
        if codigo != VICENC or not baja or llegada != segundos(LLEGADAS[n]):
            raise ValueError(f"Cotejar llegada a Sant Vicenç en el {n}")
        huella[-1] = (VICENC, llegada, llegada, False, True)


def via_ferrea(t):
    calls = t.calls
    if LLEIDA in t.sequence and PLANA in t.sequence:
        i = t.sequence.index(PLANA)
        if t.sequence[0] == LLEIDA:
            return calls[i:]
        if t.sequence[-1] == LLEIDA:
            return calls[: i + 1]
        raise ValueError(f"Revisar el paso por Lleida del {t.number}")
    return calls


# Minutos que separan las llegadas en las dos tablas. Los segundos
# y el resto de paradas se comprueban también.
LLEGADA = {
    "71303": {1},
    "71400": {2},
    "71500": {2},
    "71801": {2},
    "71700": {1},
    "71802": {1},
    "71503": {1},
    "71300": {1},
    PLANA: {2},
    VICENC: {1, 2},
    "71502": {-4},
}


def fragmento(t, r):
    calls = via_ferrea(t)
    corte = via_ferrea(r)
    f = [i for i, x in enumerate(calls) if x.stop == corte[0].stop]
    if len(f) != 1:
        raise ValueError(f"Inicio no unívoco de {r.number}")
    ini = f[0]
    pareadas = calls[ini : ini + len(corte)]
    for j, (a, b) in enumerate(zip(pareadas, corte, strict=True)):
        if a.stop != b.stop or not (b.boarding and b.alighting):
            raise ValueError(f"Paradas o permisos distintos en {r.number}")
        if (
            j
            and a.arrival != b.arrival
            and not (
                r.number == "33575"
                and a.stop == "71204"
                and (a.arrival, b.arrival, a.departure, b.departure) == (74520, 74580, 74580, 74580)
            )
            and (a.arrival - b.arrival) not in {m * 60 for m in LLEGADA.get(a.stop, ())}
        ):
            raise ValueError(f"Revisar {r.number} en {a.stop} a la llegada")
        if j < len(corte) - 1 and a.departure != b.departure:
            if (
                a.stop == VICENC
                and t.number in SALIDAS
                and j == 0
                and b.departure == segundos(SALIDAS[t.number])
                and a.departure + 60 == b.departure
            ):
                continue
            if (a.stop, t.number, a.departure - b.departure) in {
                ("71802", "17501", -60),
                ("71503", "35569", -60),
            }:
                continue
            raise ValueError(f"Revisar {r.number} en {a.stop} a la salida")


def separar(trenes, nacionales, incidencias, comprobados):
    """Conserva servicios propios y discrepancias sin descontar trenes por proximidad horaria."""

    na = por_fecha(t for t in nacionales if PUNTOS.intersection(t.sequence))
    vistos = Counter()
    resto = []
    for t in trenes:
        if (
            t.label not in {"R13", "R14", "R15"}
            or not PUNTOS.intersection(t.sequence)
            or t.number in comprobados
        ):
            resto.append(t)
            continue
        pendientes = set()
        for d in t.dates:
            n = ALIAS.get(t.number, t.number)
            if n in LANZADERAS:
                if (
                    t.label != "R13"
                    or {t.sequence[0], t.sequence[-1]} != {BORJAS, LLEIDA}
                    or (d, n) in na
                ):
                    raise ValueError("Revisar lanzadera de Les Borges")
                vistos["lanzaderas independientes de Les Borges"] += 1
                pendientes.add(d)
                continue
            f = na.get((d, n))
            if (
                f is None
                and date(2027, 1, 7) <= d <= date(2027, 1, 21)
                and t.number in {"17501", "30501", "30550"}
            ):
                vistos["R15 de Zaragoza sin oferta nacional desde el 7 de enero"] += 1
                pendientes.add(d)
                continue
            if f is None:
                raise ValueError(f"Falta el {n} el {d}")
            if t.number in {"15032", "15037"} and CASPE in t.sequence and "71400" not in t.sequence:
                version_de_navidad(t, f, d)
                vistos["R15 de Navidad con horario anterior al temporal"] += 1
                continue
            if t.number in {"17505", "17056"} and d >= date(2027, 1, 1):
                versiones_de_enero(t, f, d)
                vistos["R15 de enero confirmada en el cuadro vigente de Rodalies"] += 1
                continue
            fragmento(f, t)
            vistos[t.label + " ya recogida en la oferta nacional"] += 1
        if pendientes:
            resto.append(replace(t, dates=frozenset(pendientes)))
    incidencias.update(vistos)
    return resto


def recorrido_en_tren(t, incidencias):
    """Contrastar y separar cada extremo sin mezclar un autobús con el itinerario."""
    if t.source != "renfe":
        return t
    n = t.number
    lado_lleida = PLANA in t.sequence and LLEIDA in t.sequence
    lado_castelldefels = (
        bool(t.dates)
        and t.dates <= PLAN
        and FRANCA in t.sequence
        and n in SALIDAS.keys() | LLEGADAS.keys()
    )
    desde_passeig = n == "17501" and t.dates and min(t.dates) >= date(2026, 12, 22)
    if desde_passeig:
        incidencias["17501 con salida de Passeig de Gràcia a las 08:56"] += len(t.dates)
    if not (lado_lleida or lado_castelldefels or n == "35569" or desde_passeig):
        return t
    calls = t.calls
    if lado_lleida:
        if (
            n not in {str(i) for i in range(15040, 15048)} | {"15051", "15052", "15053", "15054"}
            or BORJAS not in t.sequence
        ):
            raise ValueError(f"Comprobar el transbordo de Lleida del {n}")
        calls = via_ferrea(t)
        if any(c.stop.startswith("730") for c in calls):
            raise ValueError(f"El {n} aún recorre la parte sustituida")
        incidencias[
            "R13 y R14 con transbordo confirmado en La Plana y lanzadera independiente"
        ] += len(t.dates)
    if lado_castelldefels:
        i = next(j for j, c in enumerate(calls) if c.stop == VICENC)
        alta = n in SALIDAS
        transfer = tuple(c.stop for c in (calls[:i] if alta else reversed(calls[i + 1 :])))
        if transfer != (FRANCA, "71802", "71801"):
            raise ValueError(f"Transbordo distinto del previsto en Sant Vicenç en el {n}")
        calls = calls[i:] if alta else calls[: i + 1]
        incidencias["R13, R14 y R15 con transbordo y horario contrastados en Sant Vicenç"] += len(
            t.dates
        )
    if n == "35569":
        if not t.dates <= PLAN or t.sequence != (
            "71600",
            "71503",
            "71502",
            "71500",
            "71401",
            "71400",
        ):
            raise ValueError("Revisar calendario y paradas del 35569")
        incidencias["35569 de Reus con salida de Torredembarra a las 23:29"] += len(t.dates)
    huella = [(c.stop, c.arrival, c.departure, c.boarding, c.alighting) for c in calls]
    hora_ferroviaria(t, huella)
    return replace(
        t,
        calls=tuple(
            replace(c, arrival=a, departure=d, boarding=sube, alighting=baja)
            for c, (_, a, d, sube, baja) in zip(calls, huella, strict=True)
        ),
    )
