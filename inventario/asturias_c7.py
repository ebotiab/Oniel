"""Comprueba la oferta de la C7 en el itinerario de los regionales hasta Oviedo."""

import argparse
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path
from zipfile import ZipFile

from ferrol import NUMEROS
from horarios import ROOT, calendars, read_trains, seconds
from recortar import rows


def cotejo(cercanias: Path, regionales: Path):
    locales = {}
    with ZipFile(cercanias) as z:
        calendario = calendars(rows(z, "calendar"), rows(z, "calendar_dates"))
        lineas = {
            r["route_id"]
            for r in rows(z, "routes")
            if r["route_id"].startswith("20") and r["route_short_name"] == "C7"
        }
        viajes = {
            r["trip_id"]: (r["block_id"].strip()[-5:], r["service_id"])
            for r in rows(z, "trips")
            if r["route_id"] in lineas and r["block_id"].strip()[-5:] in NUMEROS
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
        for viaje, (numero, servicio) in viajes.items():
            secuencia = [(p, llega, sale) for _, p, llega, sale in sorted(paradas[viaje])]
            for dia in calendario[servicio]:
                clave = (numero, dia)
                if clave in locales:
                    raise ValueError(f"Duplicado en la C7 para {clave}")
                locales[clave] = secuencia
    inicio = min(f for n, f in locales)
    fin = max(f for n, f in locales)
    regionales_por_dia = {}
    for tren in read_trains("renfe", regionales)[0]:
        if tren.number not in NUMEROS:
            continue
        for dia in tren.dates:
            if not inicio <= dia <= fin:
                continue
            clave = (tren.number, dia)
            if clave in regionales_por_dia:
                raise ValueError(f"Dos regionales para {clave}")
            regionales_por_dia[clave] = tren
    compartidos = Counter()
    sin_paradas = []
    diferencias = Counter()
    for clave, paradas in locales.items():
        tren = regionales_por_dia[clave]
        if not paradas:
            if "15211" in tren.sequence or "05193" not in {tren.sequence[0], tren.sequence[-1]}:
                raise ValueError(f"Contrastar el regional corto de {clave}")
            sin_paradas.append((clave[0], clave[1].isoformat()))
            continue
        if set((tren.sequence[0], tren.sequence[-1])) != {"15211", "21010"}:
            raise ValueError(f"Revisar la continuidad de {clave}")
        tramo = (
            tren.calls[: len(paradas)]
            if tren.sequence[0] == "15211"
            else tren.calls[-len(paradas) :]
        )
        if [r[0] for r in paradas] != [c.stop for c in tramo]:
            raise ValueError(f"Revisar las paradas de {clave}")
        for (estacion, a, b), c in zip(paradas, tramo, strict=True):
            for nombre, local, regional in (("llegada", a, c.arrival), ("salida", b, c.departure)):
                if local != regional:
                    diferencias[f"{clave[0]} {estacion} {nombre} {local - regional} s"] += 1
        compartidos[(clave[0], len(paradas))] += 1
    return dict(
        fuente="https://ssl.renfe.com/ftransit/Fichero_CER_FOMENTO/fomento_transit.zip",
        huella_c7=hashlib.sha256(cercanias.read_bytes()).hexdigest(),
        huella_regionales=hashlib.sha256(regionales.read_bytes()).hexdigest(),
        desde=inicio.isoformat(),
        hasta=fin.isoformat(),
        servicios_compartidos=[
            dict(numero=n, paradas=p, dias=d) for (n, p), d in sorted(compartidos.items())
        ],
        diferencias_de_hora=dict(sorted(diferencias.items())),
        registros_locales_sin_paradas_con_regional_limitado_a_ribadeo=sorted(sin_paradas),
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cercanias", type=Path)
    parser.add_argument(
        "--renfe", type=Path, default=ROOT / "originales/google_transit_av_ld_md_2026-12-18.zip"
    )
    args = parser.parse_args()
    print(json.dumps(cotejo(args.cercanias, args.renfe), ensure_ascii=False, indent=2))
