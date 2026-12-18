"""Distingue el billete de El Chorro, el regional y las dos prolongaciones de la C2.

Para repetir el cotejo, ejecutar «python el_chorro.py fomento_transit.zip».
La salida contiene las claves cotejadas y las cifras, sin horarios de Cercanías.
"""

import argparse
import hashlib
import json
from collections import defaultdict
from datetime import date
from pathlib import Path
from zipfile import ZipFile

from horarios import ROOT, Train, calendars, read_trains, seconds
from recortar import rows

C2 = {"10303": "23157C2", "10312": "23156C2", "10403": "23167C2", "10412": "23166C2"}
PARCIALES = {
    "38900": "13900",
    "38902": "13902",
    "38903": "13903",
    "38904": "13904",
    "38905": "13905",
    "38906": "13906",
    "38907": "13907",
    "38908": "13908",
    "38909": "13909",
}
VIA = ("54413", "54404", "54403")


def coincide(parcial: Train, completo: Train) -> bool:
    """En Las Mellizas y Álora se puede publicar solo la hora de salida."""
    if len(parcial.calls) < 2 or len(parcial.calls) >= len(completo.calls):
        return False
    if {parcial.calls[0].stop, parcial.calls[-1].stop} != {"54413", "54403"}:
        return False
    inicio = 0 if parcial.calls[0].stop == "54413" else len(completo.calls) - len(parcial.calls)
    for i, (x, y) in enumerate(
        zip(parcial.calls, completo.calls[inicio : inicio + len(parcial.calls)], strict=True)
    ):
        if x.stop != y.stop:
            return False
        if i and x.arrival != y.arrival:
            solo_salida = (
                x.stop in {"54404", "54405"}
                and x.arrival == x.departure == y.departure == y.arrival + 60
            )
            if not solo_salida:
                return False
        if i + 1 < len(parcial.calls) and x.departure != y.departure:
            return False
    return True


def contrastar(trenes, incidencias):
    """Exigir un solo regional que respalde cada día y cada oferta parcial."""
    largos = defaultdict(list)
    for tren in trenes:
        if tren.number in PARCIALES.values():
            for fecha in tren.dates:
                largos[tren.number, fecha].append(tren)
    resultado = []
    for tren in trenes:
        if tren.number in C2 and tren.sequence not in (VIA, VIA[::-1]):
            raise ValueError(f"Volver a contrastar las paradas de {tren.number} con la C2")
        if tren.number not in PARCIALES:
            resultado.append(tren)
            continue
        numero = PARCIALES[tren.number]
        for fecha in tren.dates:
            candidatos = largos[numero, fecha]
            if fecha == date(2026, 12, 15) and tren.number in {"38906", "38907"} and not candidatos:
                # Primera descarga el 16. Dos billetes del día previo sin tren de respaldo.
                incidencias["oferta anterior al corte sin regional de respaldo en El Chorro"] += 1
                continue
            if sum(coincide(tren, otro) for otro in candidatos) != 1:
                raise ValueError(
                    f"{fecha}: revisar el billete {tren.number} y el regional {numero}"
                )
            incidencias[f"billete {tren.number} del regional {numero} de El Chorro"] += 1
    return resultado


def cotejo_c2(cercanias: Path, larga_distancia: Path):
    """Comprueba días, estación, hora exacta, sentido y continuación por Álora."""
    oferta = {}
    with ZipFile(cercanias) as z:
        calendario = calendars(rows(z, "calendar"), rows(z, "calendar_dates"))
        lineas = {
            r["route_id"]
            for r in rows(z, "routes")
            if r["route_short_name"] == "C2" and r["route_id"].startswith("32")
        }
        viajes = {
            r["trip_id"]: r["service_id"]
            for r in rows(z, "trips")
            if r["route_id"] in lineas and r["trip_id"].endswith(tuple(C2.values()))
        }
        paradas = defaultdict(dict)
        for parada in rows(z, "stop_times"):
            clave = parada["trip_id"]
            if clave in viajes and parada["stop_id"] in {"54405", "54500", "54517"}:
                lugar = parada["stop_id"]
                if lugar in paradas[clave]:
                    raise ValueError(f"Parada repetida en {clave}")
                paradas[clave][lugar] = (
                    int(parada["stop_sequence"]),
                    seconds(parada["arrival_time"]),
                    seconds(parada["departure_time"]),
                )
        for clave, id_servicio in viajes.items():
            for dia in calendario[id_servicio]:
                identificador = (clave[-7:], dia)
                if identificador in oferta:
                    raise ValueError(f"Más de una oferta C2 para {identificador}")
                oferta[identificador] = paradas[clave]
    fechas = defaultdict(set)
    for tren in read_trains("renfe", larga_distancia)[0]:
        if tren.number not in C2:
            continue
        salida = tren.sequence == VIA
        if tren.sequence not in (VIA, VIA[::-1]):
            raise ValueError(f"Paradas inesperadas en {tren.number}")
        for dia in tren.dates:
            p = oferta.get((C2[tren.number], dia), {})
            if set(p) != {"54517", "54500", "54405"}:
                raise ValueError(f"Sin correspondencia en la C2 para {tren.number} el {dia}")
            centro, zambrano, alora = p["54517"], p["54500"], p["54405"]
            mellizas = tren.calls[1]
            if salida:
                encaja = (
                    centro[0] < zambrano[0] < alora[0]
                    and zambrano[2] == tren.calls[0].departure
                    and 0 < mellizas.arrival - alora[2] <= 600
                )
            else:
                encaja = (
                    alora[0] < zambrano[0] < centro[0]
                    and alora[0] == 3
                    and zambrano[1] == tren.calls[-1].arrival
                    and 0 < alora[1] - mellizas.departure <= 600
                )
            if not encaja:
                raise ValueError(f"No encaja {tren.number} el {dia}")
            fechas[tren.number].add(dia)
    if set(fechas) != C2.keys():
        raise ValueError("Ha cambiado la oferta de El Chorro")
    return {
        "huella_cercanias": hashlib.sha256(cercanias.read_bytes()).hexdigest(),
        "huella_av_ld_md": hashlib.sha256(larga_distancia.read_bytes()).hexdigest(),
        "contraste": [
            {
                "oferta": n,
                "viaje_c2": C2[n],
                "primero": min(d).isoformat(),
                "ultimo": max(d).isoformat(),
                "dias": len(d),
            }
            for n, d in sorted(fechas.items())
        ],
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cercanias", type=Path)
    parser.add_argument(
        "--renfe", type=Path, default=ROOT / "originales/google_transit_av_ld_md_2026-12-18.zip"
    )
    args = parser.parse_args()
    print(json.dumps(cotejo_c2(args.cercanias, args.renfe), ensure_ascii=False, indent=2))
