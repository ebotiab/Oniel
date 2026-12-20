"""Contraste de una descarga diaria con la última publicación y su antecesora."""

from __future__ import annotations

import argparse
import hashlib
import json
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path
from zipfile import ZipFile

from ediciones_renfe import compare, expand
from horarios import read_trains, rows


def cargar(path):
    viajes, paradas, errores = read_trains("renfe", path)
    if errores:
        raise ValueError(f"{path.name}: {errores}")
    oferta = expand(viajes)
    if not oferta:
        raise ValueError(f"El calendario de {path.name} está vacío")
    fechas = Counter(dia for dia, numero in oferta)
    with ZipFile(path) as z:
        excepciones = Counter(r["exception_type"] for r in rows(z, "calendar_dates"))
    datos = {
        "archivo": path.name,
        "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        "variantes": len(viajes),
        "paradas_declaradas": len(paradas),
        "primera_fecha": min(fechas).isoformat(),
        "última_fecha": max(fechas).isoformat(),
        "números_día": len(oferta),
        "excepciones": dict(sorted(excepciones.items())),
        "por_fecha": {d.isoformat(): n for d, n in sorted(fechas.items())},
    }
    return datos, oferta, viajes


def bloques(viajes, desde):
    """Los fragmentos ligados por bloque deben conservar la misma composición."""
    grupos = defaultdict(Counter)
    sin_bloque = Counter()
    for tren in viajes:
        for dia in tren.dates:
            if dia >= desde:
                patron = tren.number, tren.label, tren.calls
                if tren.block:
                    grupos[dia, tren.block][patron] += 1
                else:
                    sin_bloque[dia, patron] += 1
    return sin_bloque, Counter((d, frozenset(g.items())) for (d, _), g in grupos.items())


def conciliar(anterior, publicada, descarga, desde, numeros):
    info_a, antes, _ = cargar(anterior)
    info_p, visor, trenes_p = cargar(publicada)
    info_d, nueva, trenes_d = cargar(descarga)
    ayer = compare(antes, visor, desde)
    actual = compare(visor, nueva, desde)
    todo = compare(visor, nueva, date.min)
    comunes = sorted(k for k in visor.keys() & nueva.keys() if k[0] >= desde)
    return {
        "ediciones": [info_a, info_p, info_d],
        "comparación_desde_el_corte": actual,
        "días_previos": {d: x for d, x in todo["por_fecha"].items() if d < desde.isoformat()},
        "igual_composición_de_bloques": bloques(trenes_p, desde) == bloques(trenes_d, desde),
        "números_día_comunes": len(comunes),
        "por_número_de_control": {
            n: {
                "días_en_ambas": sum(numero == n for dia, numero in comunes),
                "diferencias_vigentes": actual["por_número"].get(n, {}),
                "diferencias_previas": todo["por_número"].get(n, Counter())
                - actual["por_número"].get(n, Counter()),
            }
            for n in sorted(numeros)
        },
        "cambios_entre_anterior_y_publicada": ayer["por_número"],
        "cambios_entre_anterior_y_descarga": compare(antes, nueva, desde)["por_número"],
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("anterior", type=Path)
    parser.add_argument("publicada", type=Path)
    parser.add_argument("descarga", type=Path)
    parser.add_argument("--desde", required=True, type=date.fromisoformat)
    parser.add_argument("--numero", action="append", default=[])
    args = parser.parse_args()
    informe = conciliar(args.anterior, args.publicada, args.descarga, args.desde, args.numero)
    print(json.dumps(informe, ensure_ascii=False, indent=2))
