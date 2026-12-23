"""Fechas y extremos de los transbordos de Haro a partir de los horarios originales."""

import json
from collections import defaultdict
from datetime import date
from hashlib import sha256
from pathlib import Path

from horarios import read_trains

ORIGINALES = Path(__file__).resolve().parents[1] / "backend/data/raw/renfe"
HUELLAS = {
    "2026-11-08": "f3bd3b0edc2cec19f1c19244bb8f019e0772c3ff193e3d29f2633c9c064321eb",
    "2026-11-12": "d22a9f9df253b6ca80d5b844609d3758f9b871dd7686d0be768332181fd10613",
    "2026-11-17": "de9537400caad0e62835f4e922454a05b43331339468c368a7e3b2dd87760774",
}
CORTES = (date(2026, 11, 21), date(2026, 11, 22), date(2026, 12, 12), date(2026, 12, 13))
REGRESOS = (date(2026, 11, 23), date(2026, 11, 28), date(2026, 11, 29))
# Origen y destino del tren según el aviso, una vez descontado el autobús.
TREN = {
    "00437": ("81100", "71801"),
    "00438": ("71801", "81100"),
    "37437": ("81100", "04040"),
    "37438": ("04040", "81100"),
    "04687": ("17000", "11200"),
    "04786": ("11200", "17000"),
}


def por_dia(trenes):
    viajes = defaultdict(list)
    for t in trenes:
        if t.number not in TREN or "81002" not in t.sequence:
            continue
        for d in t.dates:
            viajes[d, t.number].append(t)
    return viajes


def tramo(viajes, d, n):
    opciones = viajes.get((d, n), [])
    if len(opciones) != 1:
        raise ValueError(f"{d} {n} tiene {len(opciones)} viajes con parada en Haro")
    t = opciones[0]
    a, b = TREN[n]
    if t.sequence.count(a) != 1 or t.sequence.count(b) != 1:
        raise ValueError(f"Falta un extremo del tren {n}")
    inicio, fin = t.sequence.index(a), t.sequence.index(b)
    if (
        inicio >= fin
        or "81002" in t.sequence[inicio : fin + 1]
        or (inicio and fin + 1 < len(t.calls))
    ):
        raise ValueError(f"El transbordo no está en el extremo de {n}")
    if d not in CORTES:
        return t.calls
    return t.calls[inicio : fin + 1]


def verificar(viajes):
    pasos = []
    for d in CORTES:
        numeros = {"00437", "00438", "37437", "37438", "04687" if d.weekday() == 5 else "04786"}
        if numeros != {n for dia, n in viajes if dia == d}:
            raise ValueError(f"Revisar las ofertas con parada en Haro el {d}")
        partes = {n: tramo(viajes, d, n) for n in sorted(numeros)}
        for billete, tren in [("37437", "00437"), ("37438", "00438")]:
            corto = partes[billete]
            largo = partes[tren]
            comun = largo[: len(corto)] if tren == "00437" else largo[-len(corto) :]
            if [(p.stop, p.arrival, p.departure) for p in corto[1:-1]] != [
                (p.stop, p.arrival, p.departure) for p in comun[1:-1]
            ] or (corto[0].stop, corto[0].departure, corto[-1].stop, corto[-1].arrival) != (
                comun[0].stop,
                comun[0].departure,
                comun[-1].stop,
                comun[-1].arrival,
            ):
                raise ValueError(f"No coinciden los horarios de {billete} y {tren} el {d}")
        for n, llamadas in partes.items():
            pasos.append(
                {
                    "día": d.isoformat(),
                    "número": n,
                    "tren": "00" + n[2:] if n.startswith("37") else n,
                    "paradas": [p.stop for p in llamadas],
                    "salida_s": llamadas[0].departure,
                    "llegada_s": llamadas[-1].arrival,
                }
            )
    for d in REGRESOS:
        for n in ["00437", "00438", "37437", "37438"]:
            if "81002" not in {p.stop for p in tramo(viajes, d, n)}:
                raise ValueError(f"Falta Haro el {d}")
    return pasos


def calcular(raiz=ORIGINALES):
    resultado = {}
    for edicion, huella in HUELLAS.items():
        p = raiz / f"google_transit_av_ld_md_{edicion}.zip"
        if sha256(p.read_bytes()).hexdigest() != huella:
            raise ValueError(f"Ha cambiado {p.name}")
        trenes, _, problemas = read_trains("renfe", p)
        if problemas:
            raise ValueError(f"Revisar {edicion}: {problemas}")
        resultado[edicion] = verificar(por_dia(trenes))
    return resultado


if __name__ == "__main__":
    print(json.dumps(calcular(), ensure_ascii=False, indent=2))
