"""El recorrido común de la R15 y la R16 y los pasos acreditados de L’Hospitalet."""

from collections import defaultdict
from datetime import date, datetime, timedelta

import hospitalet
from ejes import read_table
from horarios import ROOT
from itinerarios import Rule
from programa import CASTELLDEFELS, DIVERTED


def passages(observations, base=ROOT):
    """No deducir el día del viaje del nombre de un fichero obtenido tras medianoche."""
    accepted = defaultdict(set)
    for spec in read_table("pasos-hospitalet", base):
        day = date.fromisoformat(spec["salida"])
        train, source, station = spec["número"], spec["fuente"], spec["desde"]
        if train not in DIVERTED or day not in CASTELLDEFELS or station not in {"71600", "71801"}:
            raise ValueError(f"Observación fuera del plan de transporte {spec}")
        evidence = [
            row
            for row in observations
            if row[2] == source
            and row[3][:5] == train
            and row[5] == "022760200"
            and row[6] < 1
            and not row[7]
        ]
        if len(evidence) != 1:
            raise ValueError(f"Acceso sin localizar o ambiguo {spec}")
        row = evidence[0]
        if source.startswith(hospitalet.PREFIJO) and (
            station != ("71801" if (train, day) == hospitalet.DESDE_SANTS else "71600")
            or row[4] != hospitalet.ESTADO
            or (train, day) not in hospitalet.SALIDAS
        ):
            raise ValueError(f"El archivo solo acredita el sentido y la salida comprobados {spec}")
        # En directo se conserva la hora de consulta de Madrid. Para la copia
        # archivada se usa la marca temporal de la posición, no la de descarga.
        stamp = datetime.fromisoformat(row[1] if row[4] == "posición archivada" else row[0])
        if stamp.utcoffset() is None:
            raise ValueError(f"Hora de paso sin zona {spec}")
        departure = stamp.date()
        if train == "18096" and stamp.hour < 3:
            departure -= timedelta(days=1)
        if departure != day:
            raise ValueError(f"Posición de otra fecha {spec}")
        k = train, day, station
        if source in accepted[k]:
            raise ValueError(f"Observación repetida {spec}")
        accepted[k].add(source)
    for (number, day), (_, cantidad) in hospitalet.SALIDAS.items():
        origen = "71801" if (number, day) == hospitalet.DESDE_SANTS else "71600"
        source_ids = accepted.get((number, day, origen), set())
        if len([s for s in source_ids if s.startswith(hospitalet.PREFIJO)]) != cantidad:
            raise ValueError(f"Serie incompleta de {number} del {day}")
    return dict(accepted)


def diversion(pattern, axes, rules, confirmed):
    """El tramo común es seguro aunque la salida final siga sin determinar."""
    if pattern.via != "Vilafranca":
        raise ValueError(pattern.key)
    seq = pattern.sequence
    if (
        pattern.operator != "renfe"
        or pattern.group != "MD"
        or not pattern.dates
        or not pattern.dates <= CASTELLDEFELS
        or not set(pattern.trains) <= DIVERTED
        or "71700" in seq
        or "71600" not in seq
        or "71801" not in seq
        or abs(seq.index("71600") - seq.index("71801")) != 1
    ):
        raise ValueError(f"Tren o parada ajenos al desvío {pattern.key}")
    start, end = (
        ("71600", "72305") if seq.index("71600") < seq.index("71801") else ("72305", "71600")
    )
    station = "71600" if start == "71600" else "71801"
    common = axes["240"].cut(start, end)
    records = []
    for train, days in sorted(pattern.trains.items()):
        for day in sorted(days):
            refs = confirmed.get((train, day, station), set())
            records.append(
                (
                    pattern.key,
                    train,
                    day,
                    station,
                    "240",
                    "276" if refs else "",
                    " ".join(sorted(refs)),
                )
            )
    # Solo los días respaldados pueden aportar una dirección de recorrido a la 276.
    access = (
        axes["276-sants"].cut("72305", "71801")
        if station == "71600"
        else axes["276-sants"].cut("71801", "72305")
    )
    if not all(row[5] for row in records):
        return common, access, records, ()
    k = ("MD", *sorted((seq[0], seq[-1])))
    candidates = [
        Rule(
            r.kind,
            r.a,
            r.b,
            "-",
            r.axes.replace("71600 200-costa 71801", "71600 240 72305 276-sants 71801"),
        )
        for r in rules[k]
        if "71600 200-costa 71801" in r.axes
    ]
    if len(candidates) != 1 or not (full := candidates[0].travel(axes, seq)):
        raise ValueError(f"Vía acreditada sin recorrido continuo {pattern.key}")
    return common, access, records, full
