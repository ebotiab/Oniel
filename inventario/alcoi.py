"""La oferta València–Alcoi durante la renovación de la 342.

El plan distingue la C2 de los dos recorridos en autobús. El cruce de
horas del fichero de Cercanías solo se hace en días comunes. No se utiliza
para alargar su calendario ni para añadir sus paradas al inventario.
"""

import argparse
import hashlib
import json
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path
from zipfile import ZipFile

from horarios import ROOT, calendars, read_trains, seconds
from recortar import rows

C2 = "65000 64203 64202 64201 64200 64107 64105 64104 64103 64102 64007 64100".split()
# En este corredor Silla también recibe regionales. Si cambia el servicio real
# en una de las otras nueve, recuperar la parada antes de publicar un inventario.
SOLO_C2 = frozenset(C2[1:-1]) - {"64200"}
RAPIDO = ["69002", "69006", "69008", "69011"]
TODAS = [f"69{i:03}" for i in range(1, 12)]
VENTAS = {f"{prefijo}{n}" for prefijo in ("144", "354") for n in range(10, 22)}
INICIO = date(2025, 3, 24)
FIN_CONTRASTADO = date(2027, 1, 24)


def venta(tren):
    """Una futura circulación ferroviaria o un plan nuevo deben revisarse."""
    if "69011" not in tren.sequence and tren.number not in VENTAS:
        return False
    if (
        tren.source != "renfe"
        or tren.label != "Regional"
        or tren.number not in VENTAS
        or not tren.dates
        or min(tren.dates) < INICIO
        or max(tren.dates) > FIN_CONTRASTADO
    ):
        raise ValueError(f"Revisar el servicio de Alcoi {tren.number}")
    previstas = C2 + (RAPIDO if tren.number.startswith("144") else TODAS)
    if int(tren.number) % 2 == 0:
        previstas.reverse()
    if tren.sequence != tuple(previstas):
        raise ValueError(f"Han cambiado las paradas del plan de Alcoi {tren.number}")
    enlace = tren.calls[tren.sequence.index("64100")]
    if enlace.departure <= enlace.arrival:
        raise ValueError(f"Comprobar el transbordo de Xàtiva del {tren.number}")
    return True


def contrastar(trenes, incidencias):
    resultado = []
    for tren in trenes:
        if venta(tren):
            incidencias[f"C2 y autobús de Alcoi {tren.number}"] += len(tren.dates)
        else:
            revisar = SOLO_C2.intersection(tren.sequence)
            if revisar:
                raise ValueError(f"Revisar parada de {tren.number} en {sorted(revisar)}")
            resultado.append(tren)
    return resultado


def tramo(llamadas):
    """En Xàtiva cuenta la hora del tren. La otra corresponde al autobús."""
    ids = [s for s, _, _ in llamadas]
    if "65000" not in ids or "64100" not in ids:
        return ()
    i, j = sorted((ids.index("65000"), ids.index("64100")))
    return tuple(
        (s, None if n == i else a, None if n == j else d)
        for n, (s, a, d) in enumerate(llamadas)
        if i <= n <= j
    )


def candidatos(cercanias):
    with ZipFile(cercanias) as z:
        lineas = {
            r["route_id"]
            for r in rows(z, "routes")
            if r["route_id"].startswith("40") and r["route_short_name"] == "C2"
        }
        dias = calendars(rows(z, "calendar"), rows(z, "calendar_dates"))
        viajes = {
            r["trip_id"]: r["service_id"] for r in rows(z, "trips") if r["route_id"] in lineas
        }
        paradas = defaultdict(list)
        for r in rows(z, "stop_times"):
            if r["trip_id"] in viajes:
                paradas[r["trip_id"]].append(
                    (
                        int(r["stop_sequence"]),
                        r["stop_id"],
                        seconds(r["arrival_time"]),
                        seconds(r["departure_time"]),
                    )
                )
    oferta = defaultdict(list)
    for t, servicio in viajes.items():
        recorrido = tramo([(p, a, d) for _, p, a, d in sorted(paradas[t])])
        if recorrido:
            for dia in dias[servicio]:
                oferta[dia, recorrido[0][0]].append(recorrido)
    return oferta


def diferencia(venta, c2):
    # La C2 puede indicar la parada 64210, ausente en el billete combinado.
    comun = tuple(x for x in c2 if x[0] != "64210")
    if [v[0] for v in venta] != [c[0] for c in comun]:
        return None
    desvios = [
        abs(h - k)
        for v, c in zip(venta, comun, strict=True)
        for h, k in zip(v[1:], c[1:], strict=True)
        if h is not None and k is not None
    ]
    return (max(desvios), sum(desvios), len(c2) - len(comun))


def cotejo(cercanias, regionales):
    oferta = candidatos(cercanias)
    fechas = {d for d, k in oferta}
    resumen = Counter()
    comprobadas = set()
    for tren in read_trains("renfe", regionales)[0]:
        if not venta(tren):
            continue
        paradas = tramo([(p.stop, p.arrival, p.departure) for p in tren.calls])
        for dia in tren.dates:
            comprobadas.add((dia, tren.number))
            if dia not in fechas:
                resumen["fuera del calendario de la C2"] += 1
                continue
            comparables = sorted(
                d for c in oferta[dia, paradas[0][0]] if (d := diferencia(paradas, c)) is not None
            )
            if not comparables or comparables[0][0] > 60:
                raise ValueError(f"Revisar la C2 el {dia} para {tren.number}")
            minimo, _, otra = comparables[0]
            resumen[
                "hasta un minuto de diferencia" if minimo else "mismas horas en las paradas comunes"
            ] += 1
            if otra:
                resumen["parada 64210 solo en la C2"] += 1
            if len(comparables) > 1 and comparables[1][:2] == comparables[0][:2]:
                resumen["varias coincidencias"] += 1
    return dict(
        fuente="https://ssl.renfe.com/ftransit/Fichero_CER_FOMENTO/fomento_transit.zip",
        consulta="2026-12-18",
        licencia="Renfe Viajeros. CC BY 4.0",
        huella_c2=hashlib.sha256(cercanias.read_bytes()).hexdigest(),
        huella_regionales=hashlib.sha256(regionales.read_bytes()).hexdigest(),
        calendario_c2=[min(fechas).isoformat(), max(fechas).isoformat()],
        dias_comerciales=len(comprobadas),
        numeros=sorted({n for d, n in comprobadas}),
        variantes_por_dia=dict(sorted(resumen.items())),
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--cercanias", type=Path, required=True)
    parser.add_argument(
        "--renfe", type=Path, default=ROOT / "originales/google_transit_av_ld_md_2026-12-18.zip"
    )
    opciones = parser.parse_args()
    print(json.dumps(cotejo(opciones.cercanias, opciones.renfe), ensure_ascii=False, indent=2))
