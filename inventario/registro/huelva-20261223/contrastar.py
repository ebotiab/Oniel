"""Presencia de los trenes de Huelva en los ficheros diarios de posiciones de Renfe."""

import argparse
import csv
import gzip
import hashlib
import json
import sys
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path

BASE = Path(__file__).resolve().parent
RAIZ = BASE.parents[1]
FUENTES = BASE.parent / "acceso-sants-365" / "fuentes.json"
TRENES = ("02384", "02375", "02494", "13095")
HUELVA = "43019"


def contar(p, ref):
    assert hashlib.sha256(p.read_bytes()).hexdigest() == ref["sha256_gz"]
    registros = Counter()
    canales = Counter()
    nombres = set()
    otros = 0
    with gzip.open(p, "rb") as f:
        assert (
            next(f).rstrip()
            == b"received_at,reported_at,train_id,source,trip_id,lat,lon,status,stop_id,delay_s,speed_kmh,flags"
        )
        for fila in f:
            if b",renfe_ld," not in fila:
                if b"02384" in fila:
                    datos = fila.split(b",", 5)
                    if len(datos) > 4 and datos[4].startswith(b"02384"):
                        otros += 1
                continue
            datos = fila.rstrip().split(b",")
            assert (
                len(datos) == 12 and datos[3] == b"renfe_ld" and datos[2] == b"renfe_ld:" + datos[4]
            )
            n = datos[4][:5].decode()
            registros[n] += 1
            if datos[8] == b"43019":
                nombres.add(n)
                canales[n] += 1
    return {
        "día UTC": p.name[:10],
        "filas renfe_ld": registros.total(),
        **{n: registros[n] for n in TRENES},
        "prefijo 02384 en otras fuentes": otros,
        "filas con parada 43019": canales.total(),
        "números con parada 43019": " ".join(sorted(nombres)),
    }


def extraer(ruta):
    refs = json.loads(FUENTES.read_bytes())["archivos"]
    assert len(refs) == 8
    for dia, r in enumerate(refs, 15):
        nombre = f"2026-12-{dia:02}.csv.gz"
        assert r["url"] == "https://trenes.valfiguer.com/api/v1/historial/" + nombre
        yield contar(ruta / nombre, r)


def guardar(filas):
    tabla = list(filas)
    writer = csv.DictWriter(
        sys.stdout, fieldnames=tabla[0].keys(), delimiter="\t", lineterminator="\n"
    )
    writer.writeheader()
    writer.writerows(tabla)


def oferta():
    sys.path.insert(0, str(RAIZ))
    try:
        import horarios

        datos = horarios.combine(dict(horarios.inputs())["renfe"][0], Counter())
    finally:
        sys.path.pop(0)
    trenes = defaultdict(set)
    for t in datos:
        if t.number not in TRENES or HUELVA not in t.sequence:
            continue
        trenes[
            t.number,
            t.label,
            t.sequence[0],
            t.calls[0].departure,
            t.sequence[-1],
            t.calls[-1].arrival,
            "51003" in t.sequence,
        ].update(d.isoformat() for d in t.dates if date(2026, 12, 15) <= d <= date(2027, 1, 24))
    for k, dias in sorted(trenes.items()):
        if not dias:
            continue
        n, tipo, o, s, d, llegada, sevilla = k
        yield {
            "número": n,
            "producto": tipo,
            "origen": o,
            "salida": f"{s // 3600:02}:{s // 60 % 60:02}",
            "destino": d,
            "llegada": f"{llegada // 3600:02}:{llegada // 60 % 60:02}",
            "parada en Santa Justa": "sí" if sevilla else "no",
            "días": len(dias),
            "fechas": " ".join(sorted(dias)),
        }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--originales",
        type=Path,
        help="Ocho archivos completos de posiciones del 15 al 22 de diciembre de 2026",
    )
    args = parser.parse_args()
    guardar(extraer(args.originales) if args.originales else oferta())


if __name__ == "__main__":
    main()
