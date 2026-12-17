"""Cruce independiente de los dos GTFS de Renfe con los cuadros ordinario y de obras de la R16."""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import replace
from datetime import date

from horarios import Train

TRONCO = {"18054", "18055", "18093", "18096", "35093"}
EXTREMOS = {"18084", "18189"}
PIEZAS = {"18052", "18054", "18055", "18056", "18093", "18094", "18096"}
TORTOSA = "65400"
ALDEA = "65402"
ULLDECONA = "65314"
OBRAS = (date(2026, 12, 15), date(2026, 12, 21))


def regional(train):
    return train.label == "R16" and train.number in PIEZAS


def por_fecha(trains):
    result = {}
    for train in trains:
        for day in train.dates:
            if (day, train.number) in result:
                raise ValueError(f"{day}: dos ofertas del {train.number} en la R16")
            result[day, train.number] = train
    return result


def brazo(viaje, oferta):
    """El plan y el cuadro ordinario coinciden en la salida o la llegada de Tortosa."""
    calls = viaje.calls
    ext = oferta.calls
    i = oferta.sequence.index(TORTOSA)
    if viaje.number == "18054":
        if (
            oferta.sequence[:i] != ("65312", ULLDECONA)
            or calls[0].stop != TORTOSA
            or calls[0].departure != ext[i].departure
        ):
            raise ValueError("Revisar el 18084 hacia Tortosa")
        return (
            *ext[:i],
            replace(calls[0], arrival=ext[i].arrival, alighting=ext[i].alighting),
            *calls[1:],
        )
    if (
        oferta.sequence[i + 1 :] != (ULLDECONA, "65312")
        or calls[-1].stop != TORTOSA
        or calls[-1].arrival != ext[i].arrival
    ):
        raise ValueError("Revisar el 18189 hacia Vinaròs")
    return (
        *calls[:-1],
        replace(calls[-1], departure=ext[i].departure, boarding=ext[i].boarding),
        *ext[i + 1 :],
    )


def transbordo(tren, segundo):
    i = tren.sequence.index(TORTOSA)
    llegada = tren.calls[i]
    sur = {s.stop: s.arrival for s in segundo.calls}
    if (
        segundo.calls[0].stop != TORTOSA
        or llegada.arrival != 12 * 3600 + 49 * 60
        or segundo.calls[0].departure != llegada.departure
        or llegada.boarding
        or any(c.boarding or sur.get(c.stop) != c.arrival for c in tren.calls[i + 1 :])
    ):
        raise ValueError("Verificar el enlace del 18093 con el 14022")
    return (*tren.calls[:i], replace(llegada, departure=llegada.arrival))


def completar(calls, regional_calls):
    """Localiza L'Aldea por tiempo y por la secuencia de las dos paradas vecinas."""
    target = [s for s in regional_calls if s.stop == ALDEA]
    found = []
    for i, (a, b) in enumerate(zip(calls, calls[1:], strict=False)):
        if {a.stop, b.stop} != {TORTOSA, ULLDECONA}:
            continue
        found.extend(
            (i + 1, s) for s in target if a.departure <= s.arrival <= s.departure <= b.arrival
        )
    if len(found) != 1:
        raise ValueError("Falta un paso único por L'Aldea en el acceso de Ulldecona")
    i, s = found[0]
    return (*calls[:i], s, *calls[i:])


def verificar_parcial(short, calls, obras):
    """Solo acepta las diferencias de hora observadas, en su estación y sentido."""

    visitas = []
    for i in range(len(calls) - len(short.calls) + 1):
        grupo = calls[i : i + len(short.calls)]
        if tuple(c.stop for c in grupo) == short.sequence:
            visitas.append(grupo)
    if len(visitas) != 1:
        raise ValueError(f"Secuencia distinta de la regional {short.trip}")
    (grupo,) = visitas
    for j, (a, b) in enumerate(zip(short.calls, grupo, strict=True)):
        diferencias = (
            a.arrival - b.arrival if j else 0,
            a.departure - b.departure if j < len(grupo) - 1 else 0,
        )
        if diferencias == (0, 0):
            continue
        if short.number == "18096" and obras and a.stop == TORTOSA and diferencias == (-420, 0):
            continue
        if short.number == "18055":
            if a.stop in {
                "65401",
                "65402",
                "65403",
                "65404",
                "65405",
                "65420",
                "65422",
                "71503",
                "71802",
            } and diferencias == (-60, 0):
                continue
            if a.stop in {"71500", "71801"} and diferencias == (-120, 0):
                continue
            if a.stop == "71600" and diferencias == ((0, 60) if obras else (-60, 0)):
                continue
        raise ValueError(f"Hora discordante en {short.trip} {a.stop}")


DESVIOS = {"33573": "18093", "33558": "18096"}


def comprobar_desvio(calls, regional, dia, idx):
    """El plan por Vilafranca comparte tren aunque las dos tablas usen números distintos."""
    num = regional.number
    if not date(2026, 12, 17) <= dia <= OBRAS[1] or regional.label != "R16":
        raise ValueError(f"Vigencia a revisar del {num}")
    if num == "33573":
        # El cuadro por Vilafranca confirma la salida de França a las 9:15.
        candidatos = calls
        extras = {"65403": (747, 748), "65401": (761, 762)}
        desacuerdos = {"79400": (553, 553, 555, 555), "71802": (563, 564, 564, 565)}
    else:
        tramo = idx[dia, "18096"]
        if (
            not regional.block
            or regional.block != tramo.block
            or regional.calls[0] != tramo.calls[-1]
        ):
            raise ValueError("El 33558 no continúa el 18096 en L’Aldea")
        candidatos = calls[-14:]
        extras = {}
        # El cuadro de obras publica las 00:04 en Sants.
        desacuerdos = {"71801": (1441, 1444, 1440, 1442)}
    if [(c.stop, c.boarding, c.alighting) for c in candidatos if c.stop == "71700"] != [
        ("71700", False, False)
    ]:
        raise ValueError("Revisar el paso sin servicio por Vilanova")
    if [(c.stop, c.arrival, c.departure) for c in regional.calls if c.stop in extras] != [
        (k, a * 60, b * 60) for k, (a, b) in extras.items()
    ]:
        raise ValueError("Cambian las paradas de la R16 en el acceso a Tortosa")
    nacional = [c for c in candidatos if c.stop != "71700"]
    local = [c for c in regional.calls if c.stop not in extras]
    vistos = set()
    for a, b in zip(nacional, local, strict=True):
        if a.stop != b.stop or not (b.boarding and b.alighting):
            raise ValueError(f"Parada o permisos discordantes del {num}")
        if (a.arrival, a.departure) != (b.arrival, b.departure):
            if (a.arrival, a.departure, b.arrival, b.departure) != tuple(
                60 * m for m in desacuerdos.get(a.stop, ())
            ):
                raise ValueError(f"Cambio de hora del {num} en {a.stop}")
            vistos.add(a.stop)
    if vistos != set(desacuerdos):
        raise ValueError(f"Revisar los minutos del {num} en Barcelona")


def corregir(trains: list[Train], regionales: list[Train], issues: Counter):
    nacionales = por_fecha(t for t in trains if t.number in TRONCO | EXTREMOS | {"14022"})
    locales = por_fecha(t for t in regionales if regional(t))
    piezas = por_fecha(t for t in regionales if t.number in DESVIOS)
    if set(piezas) != {(date(2026, 12, d), n) for d in range(17, 22) for n in DESVIOS}:
        raise ValueError("Comprobar el calendario de los directos de la R16")
    variantes = defaultdict(set)
    usados = set()
    prolongaciones = set()
    for (day, num), tren in nacionales.items():
        if num not in TRONCO:
            continue
        obras = OBRAS[0] <= day <= OBRAS[1]
        calls = tren.calls
        if num in {"18054", "18055"}:
            n = "18084" if num == "18054" else "18189"
            calls = brazo(tren, nacionales[day, n])
            prolongaciones.add((day, n))
        if num == "18093" and obras:
            calls = transbordo(tren, nacionales[day, "14022"])
            issues["enlace en Tortosa del 18093 al 14022"] += 1
        else:
            local = {
                "18054": "18052",
                "18055": "18056",
                "18096": "18096",
                "18093": "18094",
                "35093": "18094",
            }[num]
            if (day, local) in locales:
                calls = completar(calls, locales[day, local].calls)
                issues["horario regional en L'Aldea y horario de extremo a extremo"] += 1
                for piece in {local, num}:
                    if (day, piece) not in locales:
                        continue
                    fragmento = locales[day, piece]
                    # El 18055 difiere hasta dos minutos en la entrada a Barcelona.
                    # El día de obras el 18096 llega a Tortosa a las 20:55
                    # en el GTFS regional y a las 21:02 en la oferta de extremo a extremo.
                    verificar_parcial(fragmento, calls, obras)
                    usados.add((day, piece))
        for nuevo, anterior in DESVIOS.items():
            if num == anterior and (day, nuevo) in piezas:
                comprobar_desvio(calls, piezas.pop((day, nuevo)), day, locales)
                issues[f"R16, fragmento {nuevo} del {num} por Vilafranca"] += 1
                if nuevo == "33573":
                    # La última página del cuadro R15 por Vilafranca coincide con
                    # el 33573 en las salidas de França, Passeig y Sants.
                    if tuple(c.stop for c in calls[:3]) != ("79400", "71802", "71801"):
                        raise ValueError("Revisar el inicio del 18093")
                    calls = (
                        replace(calls[0], arrival=555 * 60, departure=555 * 60),
                        replace(calls[1], arrival=564 * 60, departure=565 * 60),
                        *calls[2:],
                    )
                    issues["18093, Camarles y Campredó solo en una de las ofertas"] += 1
                else:
                    issues["18096, salida de Sants a las 00:04 en dos de las tres ofertas"] += 1
        variantes[tren, tuple(calls)].add(day)
    if piezas:
        raise ValueError("Falta la oferta nacional de un regional por Vilafranca")
    if usados != set(locales) or prolongaciones != {k for k in nacionales if k[1] in EXTREMOS}:
        raise ValueError("Han cambiado las correspondencias de las ofertas de la R16")
    issues["prolongaciones de Vinaròs en las ofertas 18084 y 18189"] += len(prolongaciones)
    issues["fragmentos regionales del mismo tren en la R16"] += len(usados)
    return [t for t in trains if t.number not in TRONCO | EXTREMOS] + [
        replace(t, calls=calls, dates=frozenset(dias)) for (t, calls), dias in variantes.items()
    ]
