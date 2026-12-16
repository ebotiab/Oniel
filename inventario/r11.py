"""Cotejo por día de las idas y vueltas de la R11 en Portbou y Cerbère."""

from dataclasses import replace

VUELTAS = {
    "15900": "30900",
    "15902": "30902",
    "15904": "30904",
    "15906": "30906",
    "15908": "30908",
    "15910": "30910",
    "15912": "30912",
    "15914": "30914",
    "15916": "30916",
    "15918": "30918",
}

DIFERENCIAS = {
    ("15904", (("79315", 0, -60),)),
    ("15916", (("79315", 60, 0),)),
    ("15918", (("79316", 480, 0),)),
}


def en_frontera(t):
    return t.source == "rodalies" and t.label == "R11" and t.number in VUELTAS


def comparar(trains, reference, issues):
    """El plan regional no declara restricciones de venta. La oferta nacional sí."""
    national = {}
    for t in reference:
        if t.number not in VUELTAS and t.number not in VUELTAS.values():
            continue
        for day in t.dates:
            if (t.number, day) in national:
                raise ValueError(f"{t.number}: varias ofertas nacionales el {day}")
            national[t.number, day] = t
    for t in trains:
        if not en_frontera(t):
            yield t
            continue
        if t.sequence[-3:] != ("79315", "79316", "79315"):
            if t.number != "15918" or t.sequence[-1] != "79315":
                raise ValueError(f"Examinar el extremo de la R11 del {t.number}")
            for day in t.dates:
                longer = national[t.number, day]
                if longer.sequence[:-1] != t.sequence:
                    raise ValueError("Ha cambiado el tren a Portbou")
                issues["15918 termina en Portbou en un solo horario"] += 1
            yield t
            continue
        penultimate, last = t.calls[-2:]
        if not (penultimate.boarding and last.alighting):
            raise ValueError(f"{t.number}: revisar el permiso de regreso desde Cerbère")
        extra = set()
        for day in t.dates:
            back = national.get((VUELTAS[t.number], day))
            if not (
                back
                and back.sequence == ("79316", "79315")
                and back.calls[0].departure == penultimate.departure
                and back.calls[1].arrival == last.arrival
                and back.calls[0].boarding
                and back.calls[1].alighting
            ):
                raise ValueError(f"{day}: cotejar el regreso de {t.number} con {VUELTAS[t.number]}")
            issues["vuelta de la R11 comprobada por las dos paradas, los permisos y las horas"] += 1
            outward = national.get((t.number, day))
            if not outward:
                if t.number != "15900":
                    raise ValueError(f"{day}: revisar la falta de ida de {t.number}")
                extra.add(day)
                continue
            if outward.sequence != t.sequence[:-1]:
                raise ValueError(f"{day}: revisar las paradas de ida de {t.number}")
            diffs = [
                (
                    a.stop,
                    a.arrival - b.arrival,
                    a.departure - b.departure if i < len(t.calls) - 2 else 0,
                )
                for i, (a, b) in enumerate(zip(outward.calls, t.calls[:-1], strict=True))
                if a.arrival != b.arrival or (i < len(t.calls) - 2 and a.departure != b.departure)
            ]
            if diffs:
                if (t.number, tuple(diffs)) not in DIFERENCIAS:
                    raise ValueError(f"{day} {t.number}: revisar {diffs}")
                issues[f"{t.number} tiene distinta hora en {diffs[0][0]}"] += 1
            else:
                issues["R11 con ambas ofertas de ida y tiempos iguales"] += 1
        if extra:
            # Buscar una oferta nacional coincidente de los días compartidos. Cada hora
            # sale del regional. Los permisos se cotejan con la oferta del mismo número.
            sample = {other.calls for (num, _), other in national.items() if num == t.number}
            if len(sample) != 1:
                raise ValueError("Revisar el 15900. No hay un único horario nacional")
            model = next(iter(sample))
            calls = []
            for i, (a, b) in enumerate(zip(model, t.calls[:-1], strict=True)):
                if (
                    a.stop != b.stop
                    or a.arrival != b.arrival
                    or (i < len(model) - 1 and a.departure != b.departure)
                ):
                    raise ValueError("Las paradas y horas del 15900 no concuerdan")
                calls.append(
                    replace(
                        b,
                        boarding=a.boarding,
                        alighting=a.alighting,
                        departure=b.departure if i < len(model) - 1 else b.arrival,
                    )
                )
            issues["15900 con ida solo en el regional hasta Cerbère"] += len(extra)
            yield replace(t, calls=tuple(calls), dates=frozenset(extra))
