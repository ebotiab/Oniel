"""Distingue dos variantes por horarios originales, avisos y posiciones, antes de medir la app."""

from __future__ import annotations

import argparse
import hashlib
import json
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path
from zipfile import ZipFile

from ejes import corridors, read_table
from horarios import ROOT, calendars, inputs, seconds
from posiciones import positions
from programa import patterns
from recortar import rows
from red import Network

CARPETA = Path(__file__).resolve().parent
INICIO = date(2026, 12, 15)
FIN = date(2027, 1, 24)
CORTE = date(2026, 12, 21)
NORTE = {"74204", "74206", "74207", "74208", "74209", "74211", "74213", "74214", "74216", "74217"}
HENARES = {
    "70100",
    "70101",
    "70102",
    "70103",
    "70104",
    "70105",
    "70107",
    "70108",
    "70109",
    "70111",
    "70112",
    "70200",
    "70300",
    "70302",
    "84101",
    "82100",
}


def segmento(filas):
    ids = [p[0] for p in filas]
    if "18000" not in ids or "70200" not in ids:
        return ()
    a, b = sorted((ids.index("18000"), ids.index("70200")))
    return tuple(filas[a : b + 1])


def cercanias(archivo, fuente):
    if (
        hashlib.sha256(archivo.read_bytes()).hexdigest()
        != json.loads((ROOT / "fuentes.json").read_bytes())[fuente]["original_sha256"]
    ):
        raise ValueError("Ha cambiado la fuente de control")
    with ZipFile(archivo) as z:
        cal = calendars(rows(z, "calendar"), rows(z, "calendar_dates"))
        lineas = {
            r["route_id"]: r["route_short_name"]
            for r in rows(z, "routes")
            if r["route_id"].startswith("10") and "Guadalajara" in r["route_long_name"]
        }
        viajes = {
            r["trip_id"]: r["service_id"] for r in rows(z, "trips") if r["route_id"] in lineas
        }
        llamadas = defaultdict(list)
        for t in rows(z, "stop_times"):
            if t["trip_id"] in viajes:
                llamadas[t["trip_id"]].append(
                    (
                        int(t["stop_sequence"]),
                        t["stop_id"],
                        seconds(t["arrival_time"]),
                        seconds(t["departure_time"]),
                    )
                )
        por_dia = defaultdict(list)
        for ident, servicio in viajes.items():
            enlace = segmento([r[1:] for r in sorted(llamadas[ident])])
            if enlace:
                for dia in cal[servicio]:
                    por_dia[dia].append((ident, enlace))
    return lineas, por_dia


def secuencia(norte):
    return (
        ["022040020", "022120010", "120700055"]
        if not norte
        else ["120700055", "022120010", "022040020"]
    )


def infraestructura():
    claves = {k for v in read_table("ejes") for k in v["secuencia"].split()[::2]}
    red = Network.read(claves)
    ejes = corridors(red)
    base = {}
    for clave in ["930", "200-centro", "204-directa", "204"]:
        e = ejes[clave]
        base[clave] = {"m": e.length, "tramos": [p.part.section.key for p in e.steps]}
    if base["204"]["tramos"][:3] != secuencia(True) or base["204-directa"]["tramos"] != [
        "022040010"
    ]:
        raise ValueError("Revisar el acceso a Canfranc")
    observaciones = {
        "15640": ["095959", "100111", "100511", "100559"],
        "15645": ["084206", "084318", "084606", "085118", "085718", "085918"],
    }
    registros = list(positions(red))
    hallados = {}
    for tren, horas in observaciones.items():
        pasos = []
        for hora in horas:
            datos = {
                v[5]
                for v in registros
                if v[2] == "posiciones-2026-12-17_" + hora and v[3].startswith(tren)
            }
            if len(datos) != 1:
                raise ValueError(f"Posición ambigua de {tren} a las {hora}")
            pasos.append(datos.pop())
        comprimido = [k for i, k in enumerate(pasos) if i == 0 or k != pasos[i - 1]]
        if comprimido[:3] != secuencia(tren == "15640") or "022040010" in pasos:
            raise ValueError(f"Revisar el paso de {tren} por la 212")
        hallados[tren] = dict(zip(horas, pasos, strict=True))
    return base, hallados


def contar(trenes):
    datos = {}
    for n, d in sorted(trenes):
        resumen = datos.setdefault(
            n, {"fechas": 0, "desde": d.isoformat(), "desde_el_corte": 0, "fines_de_semana": 0}
        )
        resumen["fechas"] += 1
        resumen["hasta"] = d.isoformat()
        resumen["desde_el_corte"] += int(d >= CORTE)
        resumen["fines_de_semana"] += int(d.isoweekday() > 5)
    return datos


def similar(oferta, lista):
    # Se contrastan las horas en el interior del tramo. Guadalajara admite
    # tiempos de enlace. Los extremos se registran aparte sin ajustar relojes.
    paradas = [p[0] for p in oferta]
    candidatos = []
    for _, trayecto in lista:
        if paradas != [p[0] for p in trayecto]:
            continue
        diferencias = tuple(a[2] - b[2] for a, b in zip(oferta, trayecto, strict=True))
        if len(diferencias) < 3:
            continue
        interior = diferencias[1:-1]
        candidatos.append((max(map(abs, interior)), sum(map(abs, interior)), diferencias))
    if not candidatos:
        return None
    candidatos.sort()
    if len(candidatos) > 1 and candidatos[0][:2] == candidatos[1][:2]:
        raise ValueError("Más de un candidato para el mismo enlace")
    return candidatos[0][2]


def versiones(archivos):
    # Cada fecha se consulta en la edición efectiva más reciente.
    dias = {}
    nombres = {}
    for fuente, archivo in zip(
        ("rodalies-20261216", "rodalies-20261217", "rodalies"), archivos, strict=True
    ):
        lineas, por_dia = cercanias(archivo, fuente)
        nombres.update(lineas)
        if not por_dia:
            raise ValueError(f"No hay controles para {fuente}")
        inicio = min(por_dia)
        dias = {d: v for d, v in dias.items() if d < inicio}
        dias.update(por_dia)
    return nombres, dias


def medir(archivos):
    lineas, por_dia = versiones(archivos)
    if set(lineas.values()) != {"C2"}:
        raise ValueError("Revisar la oferta de Cercanías de Guadalajara")
    raw = next(trenes for s, (trenes, _, _) in inputs() if s == "renfe")
    ofertas = {}
    huesca = set()
    jalon = set()
    for t in raw:
        dias = {(t.number, d) for d in t.dates if INICIO <= d <= FIN}
        if not dias:
            continue
        if NORTE.intersection(t.sequence):
            if "74200" not in t.public_stops or "78200" not in t.sequence:
                raise ValueError(f"Contrastar una posible vía directa en {t.number}")
            orden = [p for p in t.sequence if p in {"78200", "74200", "74204"}]
            if orden not in (["78200", "74200", "74204"], ["74204", "74200", "78200"]):
                raise ValueError(f"Revisar el orden de las estaciones en {t.number}")
            huesca.update(dias)
        if HENARES.intersection(t.sequence):
            jalon.update(dias)
            tramo = segmento([(c.stop, c.arrival, c.departure) for c in t.calls])
            if tramo:
                for dia in dias:
                    if ofertas.setdefault(dia, tramo) != tramo:
                        raise ValueError(f"Dos horarios para la misma oferta {dia}")
    resumen = Counter()
    fuera = set()
    for (n, d), tramo in sorted(ofertas.items()):
        if d not in por_dia:
            fuera.add((n, d))
            continue
        dif = similar(tramo, por_dia[d])
        if dif is None or max(map(abs, dif[1:-1])) > 120:
            raise ValueError(f"Revisar por separado {n} del {d}")
        resumen[(n, tramo[0][0], len(tramo), min(dif[1:-1]), max(dif[1:-1]), dif[0], dif[-1])] += 1
    if not (huesca and ofertas and resumen):
        raise ValueError("El contraste no admite conjuntos vacíos")
    salida = []
    for (n, origen, paradas, desde, hasta, primera, ultima), dias in sorted(resumen.items()):
        salida.append(
            dict(
                numero=n,
                desde=origen,
                paradas=paradas,
                dias=dias,
                min_s=desde,
                max_s=hasta,
                diferencia_origen_s=primera,
                diferencia_destino_s=ultima,
            )
        )
    programados = set()
    ids = []
    for p in patterns()[0]:
        if p.operator != "renfe":
            continue
        activos = {(n, d) for n, fechas in p.trains.items() for d in fechas if INICIO <= d <= FIN}
        if not activos:
            continue
        if HENARES.intersection(p.sequence):
            raise ValueError(f"Revisar el patrón ferroviario {p.key} hacia el Henares")
        if NORTE.intersection(p.sequence):
            ids.append(p.key)
            programados.update(activos)
    if programados != huesca:
        raise ValueError(
            "El número y día de los trenes de Canfranc difiere entre fuentes y catálogo"
        )
    return dict(
        desde=INICIO.isoformat(),
        hasta=FIN.isoformat(),
        corte=CORTE.isoformat(),
        canfranc=contar(huesca),
        patrones_canfranc=sorted(ids),
        ofertas_henares=len(jalon),
        ofertas_por_vallecas=contar(ofertas),
        inicio_c2=min(por_dia).isoformat(),
        fin_c2=max(por_dia).isoformat(),
        dias_c2=len(por_dia),
        cotejo=salida,
        sin_fecha_comun=contar(fuera),
    )


def principal():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "cercanias",
        type=Path,
        nargs=3,
        help="Descargas completas del 16, 17 y 18 de diciembre, en ese orden",
    )
    p.add_argument("--comprobar", action="store_true")
    args = p.parse_args()
    base, pasos = infraestructura()
    datos = medir(args.cercanias)
    valor = dict(ejes=base, posiciones_20261217=pasos, horarios=datos)
    if args.comprobar and json.loads((CARPETA / "medicion.json").read_text()) != valor:
        raise SystemExit("Ha cambiado la comparación de las alternativas")
    print(json.dumps(valor, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    principal()
