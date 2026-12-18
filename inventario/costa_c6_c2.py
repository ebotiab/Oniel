"""Comprueba la oferta de las cercanías en los regionales entre Oviedo, Llanes y Santander."""

import argparse
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path
from zipfile import ZipFile

from horarios import ROOT, calendars, read_trains, seconds
from recortar import rows

NUMEROS = set("71820 71821 71822 71823 71831 71833 71850 71852".split())


def leer_ofertas(cercanias: Path, regionales: Path, numeros, corredores):
    locales = {}
    with ZipFile(cercanias) as z:
        calendario = calendars(rows(z, "calendar"), rows(z, "calendar_dates"))
        lineas = {
            r["route_id"]: r["route_short_name"]
            for r in rows(z, "routes")
            if (r["route_id"][:2], r["route_short_name"]) in corredores
        }
        viajes = {
            r["trip_id"]: (r["block_id"].strip()[-5:], r["service_id"], lineas[r["route_id"]])
            for r in rows(z, "trips")
            if r["route_id"] in lineas and r["block_id"].strip()[-5:] in numeros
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
        for viaje, (numero, servicio, zona) in viajes.items():
            secuencia = [(p, llega, sale) for _, p, llega, sale in sorted(paradas[viaje])]
            for dia in calendario[servicio]:
                clave = (numero, dia, zona)
                if clave in locales:
                    raise ValueError(f"Duplicado en Cercanías para {clave}")
                locales[clave] = secuencia
    inicio = min(f for n, f, _ in locales)
    fin = max(f for n, f, _ in locales)
    regionales_por_dia = {}
    for tren in read_trains("renfe", regionales)[0]:
        if tren.number not in numeros:
            continue
        for dia in tren.dates:
            if not inicio <= dia <= fin:
                continue
            clave = (tren.number, dia)
            if clave in regionales_por_dia:
                raise ValueError(f"Dos regionales para {clave}")
            regionales_por_dia[clave] = tren

    return locales, regionales_por_dia, inicio, fin


def cotejo(cercanias: Path, regionales: Path):
    locales, regionales_por_dia, inicio, fin = leer_ofertas(
        cercanias, regionales, NUMEROS, {("20", "C6"), ("62", "C2")}
    )
    comparados = Counter()
    diferencias = Counter()
    vistos = set()
    for (n, d, local), secuencia in sorted(locales.items()):
        t = regionales_por_dia.get((n, d))
        if t is None or not secuencia:
            raise ValueError(f"Sin pareja de trenes para {n} {d} {local}")
        cabecera = "15211" if local == "C6" else "14223"
        if cabecera not in {t.sequence[0], t.sequence[-1]}:
            raise ValueError(f"Revisar la cabecera de {n} {d} {local}")
        tramo = (
            t.calls[: len(secuencia)] if t.sequence[0] == cabecera else t.calls[-len(secuencia) :]
        )
        if [r[0] for r in secuencia] != [c.stop for c in tramo]:
            raise ValueError(f"Revisar las paradas de {n} {d} {local}")
        vistos.add((n, d, local))
        comparados[n, local, len(secuencia)] += 1
        for (estacion, a, b), c in zip(secuencia, tramo, strict=True):
            for nombre, hora_local, hora_regional in (
                ("llegada", a, c.arrival),
                ("salida", b, c.departure),
            ):
                if hora_local != hora_regional:
                    diferencias[n, local, estacion, nombre, hora_local, hora_regional] += 1
    esperados = {
        (n, d, c)
        for (n, d), t in regionales_por_dia.items()
        for c in (("C6", "C2") if "14223" in t.sequence else ("C6",))
    }
    if vistos != esperados:
        raise ValueError(f"Cruces pendientes entre las dos ofertas {vistos ^ esperados}")
    return dict(
        fuente="https://ssl.renfe.com/ftransit/Fichero_CER_FOMENTO/fomento_transit.zip",
        huella_cercanias=hashlib.sha256(cercanias.read_bytes()).hexdigest(),
        huella_regionales=hashlib.sha256(regionales.read_bytes()).hexdigest(),
        desde=inicio.isoformat(),
        hasta=fin.isoformat(),
        regionales_por_numero_y_dia=len(regionales_por_dia),
        registros_locales=len(locales),
        servicios_compartidos=[
            dict(numero=n, linea=k, paradas=p, dias=d)
            for (n, k, p), d in sorted(comparados.items())
        ],
        diferencias_de_hora=[
            dict(
                numero=n,
                linea=k,
                parada=p,
                tipo=r,
                segundos_locales=hora_l,
                segundos_regionales=b,
                dias=d,
            )
            for (n, k, p, r, hora_l, b), d in sorted(diferencias.items())
        ],
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cercanias", type=Path)
    parser.add_argument(
        "--renfe", type=Path, default=ROOT / "originales/google_transit_av_ld_md_2026-12-18.zip"
    )
    args = parser.parse_args()
    print(json.dumps(cotejo(args.cercanias, args.renfe), ensure_ascii=False, indent=2))
