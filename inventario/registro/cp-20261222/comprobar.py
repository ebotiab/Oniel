"""Cotejar los cuatro trenes de CP en dos originales y en el cuadro de viajeros."""

import argparse
import csv
import hashlib
import json
from collections import Counter
from datetime import date
from pathlib import Path
from zipfile import ZipFile

import raiano
from horarios import calendars
from recortar import rows

ORIGINALES = (
    "8ae6810bf8230971b3f7bd2d0a051a6850d58317b39b13771dfc85c6c89d8c4b",
    "97e8f9c4cbbff982488aec315e67260de8832e6707ae05f883f30a3ef4332fbe",
    "9cd9c07d594740d1acd42118509090dfc15e25d604830086d889eacbd01e68cf",
)
CORTE = date(2026, 12, 22)


def leer(ruta):
    """Expandir días reales y conservar los segundos de las cabeceras y de Elvas."""
    with ZipFile(ruta) as z:
        if {v["agency_timezone"] for v in rows(z, "agency")} != {"Europe/Lisbon"}:
            raise ValueError("Revisar el huso horario")
        dias = calendars(rows(z, "calendar"), rows(z, "calendar_dates"))
        lineas = {
            r["route_id"]: r
            for r in rows(z, "routes")
            if raiano.BORDER in r["route_id"] or raiano.BADAJOZ in r["route_id"]
        }
        if any((v["route_type"], v["route_short_name"]) != ("2", "R") for v in lineas.values()):
            raise ValueError("Hay que clasificar otra oferta internacional")
        viajes = [v for v in rows(z, "trips") if v["route_id"] in lineas]
        paradas = {v["trip_id"]: [] for v in viajes}
        if len(paradas) != len(viajes) or set(lineas) != {v["route_id"] for v in viajes}:
            raise ValueError("Viaje repetido o ruta sin tren")
        for p in rows(z, "stop_times"):
            if p["trip_id"] in paradas:
                paradas[p["trip_id"]].append(p)
    oferta = {}
    puntos = {}
    for viaje in viajes:
        numero = viaje["trip_short_name"]
        vuelta = numero in {"482", "486"}
        marcas = sorted(
            paradas[viaje["trip_id"]], key=lambda v: int(v["stop_sequence"]), reverse=vuelta
        )
        ids = [p["stop_id"] for p in marcas]
        if len(set(ids)) != len(ids) or raiano.BADAJOZ in ids or ids[0] != raiano.ENTRONCAMENTO:
            raise ValueError(f"Revisar las cabeceras del {numero}")
        frontera = None
        ruta = raiano.TOWARDS_ENTRONCAMENTO if vuelta else raiano.TOWARDS_BADAJOZ
        if raiano.BORDER in ids:
            ruta = raiano.FROM_BORDER if vuelta else raiano.TO_BORDER
            p = marcas.pop()
            if p["stop_id"] != raiano.BORDER or p["arrival_time"] != p["departure_time"]:
                raise ValueError(f"Punto horario inesperado en el {numero}")
            frontera = p["arrival_time"]
        if viaje["route_id"] != ruta or marcas[-1]["stop_id"] != raiano.ELVAS:
            raise ValueError(f"Revisar la continuidad entre Elvas y Badajoz del {numero}")
        eventos = tuple(
            (
                p["stop_id"],
                p["arrival_time"],
                p["departure_time"],
                p["pickup_type"],
                p["drop_off_type"],
            )
            for p in (marcas[0], marcas[-1])
        )
        for dia in dias[viaje["service_id"]]:
            clave = numero, dia
            if clave in oferta:
                raise ValueError(f"Solapamiento en {clave}")
            oferta[clave] = eventos
            if frontera:
                puntos[clave] = frontera
    return oferta, puntos


def comprobar(antes, ahora, cuadro):
    if (
        tuple(hashlib.sha256(p.read_bytes()).hexdigest() for p in (antes, ahora, cuadro))
        != ORIGINALES
    ):
        raise ValueError("Los ficheros difieren del corte. Hay que volver a comprobarlos.")
    with Path(__file__).with_name("hechos.tsv").open(encoding="utf-8") as f:
        fichas = list(csv.DictReader(f, delimiter="\t"))
    raiano.check_board(cuadro, fichas)
    objetivo = raiano.expected(fichas)
    previo, pasos = leer(antes)
    actual, nuevos = leer(ahora)
    if previo != actual or set(actual) != {
        (n, d) for n, (dias, _) in objetivo.items() for d in dias
    }:
        raise ValueError("Han cambiado las fechas, las horas o los permisos")
    esperados = {}
    for ficha in fichas:
        n = ficha["tren"]
        for d in objetivo[n][0]:
            p = actual[n, d][-1]
            if p[1:3] != (ficha["llegada_elvas_pt"], ficha["salida_elvas_pt"]) or "1" in p[3:]:
                raise ValueError(f"Revisar la parada del {n} en Elvas")
            if ficha["paso_frontera_pt"]:
                esperados[n, d] = ficha["paso_frontera_pt"]
    if pasos != esperados or nuevos or not pasos:
        raise ValueError("Revisar los puntos horarios de frontera")
    return {
        "consulta": CORTE.isoformat(),
        "días_por_tren": dict(sorted(Counter(n for n, _ in actual).items())),
        "combinaciones": len(actual),
        "trenes_el_25_de_diciembre": sorted(n for n, d in actual if d == date(2026, 12, 25)),
        "pasos_retirados_desde_el_corte": dict(
            sorted(Counter(n for n, d in pasos if d >= CORTE).items())
        ),
        "último_día": max(d for n, d in actual).isoformat(),
        "huellas": ORIGINALES,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for nombre in ("antes", "ahora", "cuadro"):
        parser.add_argument(nombre, type=Path)
    args = parser.parse_args()
    print(json.dumps(comprobar(args.antes, args.ahora, args.cuadro), indent=2, ensure_ascii=False))
