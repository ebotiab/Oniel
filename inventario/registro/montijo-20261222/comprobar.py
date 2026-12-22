"""Contrastar la posición del 17031, sin interpolar ni corregir sus relojes."""

import csv
import gzip
import hashlib
import importlib
import io
import json
import sys
import zipfile
from collections import Counter
from datetime import datetime
from itertools import pairwise
from pathlib import Path

CARPETA = Path(__file__).resolve().parent
RAIZ = CARPETA.parents[1]
sys.path.insert(0, str(RAIZ))
try:
    m = importlib.import_module("montijo")
finally:
    sys.path.pop(0)


def fecha(segundos):
    return datetime.fromtimestamp(int(segundos), m.ZONA)


def posiciones():
    doc = json.loads(gzip.decompress((CARPETA / "renfe-17031_2026-12-22.json.gz").read_bytes()))
    datos = gzip.decompress((CARPETA / "valfiguer-17031_2026-12-21.csv.gz").read_bytes())
    assert hashlib.sha256(datos).hexdigest() == doc["dia21"]["sha256_seleccion"]
    for row in csv.DictReader(io.StringIO(datos.decode())):
        assert row["source"] == "renfe_ld" and row["trip_id"].startswith("17031")
        yield (
            fecha(row["received_at"]),
            fecha(row["reported_at"]),
            row["trip_id"],
            float(row["lon"]),
            float(row["lat"]),
        )
    for toma in doc["dia22"]["datos"]:
        assert toma["posicion"]["id"] == "VP_17031" and len(toma["sha256"]) == 64
        coche = toma["posicion"]["vehicle"]
        p = coche["position"]
        yield (
            datetime.fromisoformat(toma["consulta"]),
            fecha(toma["cabecera"]["timestamp"]),
            coche["trip"]["tripId"],
            p["longitude"],
            p["latitude"],
        )


def comprobar_calendario():
    gtfs = (
        Path(m.__file__).resolve().parent
        / "registro/renfe-20261222/originales/google_transit_av_ld_md_2026-12-22.zip"
    )
    with zipfile.ZipFile(gtfs) as z:

        def filas(tabla):
            return csv.DictReader(
                map(
                    str.rstrip,
                    io.TextIOWrapper(z.open(tabla + ".txt"), encoding="utf-8-sig"),
                )
            )

        (viaje,) = (v for v in filas("trips") if v["trip_id"] == "1703112026-12-21")
        sid = viaje["service_id"]
        (base,) = (s for s in filas("calendar") if s["service_id"] == sid)
        assert base["start_date"] == "20261221" and base["end_date"] == "20261231"
        assert all(
            base[k] == "1"
            for k in (
                "monday",
                "tuesday",
                "wednesday",
                "thursday",
                "friday",
                "saturday",
                "sunday",
            )
        )
        excepciones = [
            (r["date"], r["exception_type"])
            for r in filas("calendar_dates")
            if r["service_id"] == sid
        ]
        assert sorted(excepciones) == [(f"202612{d}", "2") for d in (25, 26, 27)]
        return viaje["trip_id"]


def contrastar():
    esperado = comprobar_calendario()
    via = m.referencia()
    vistos, conteo, serie, completos = set(), Counter(), [], []
    for t, reloj, viaje, x, y in posiciones():
        assert viaje == esperado
        zona = m.intervalo(x, y)
        if -6.86 < x < -6.32 and 38.88 < y < 38.99:
            completos.append((t, reloj, x, y, m.Point(*m.TO_GRID(x, y))))
        if zona is None or (t.date(), x, y) in vistos:
            continue
        vistos.add((t.date(), x, y))
        punto = m.Point(*m.TO_GRID(x, y))
        eje, tramo, d, otro = m.asignar(punto, via)
        conteo[t.day, zona, eje] += 1
        serie.append((t, reloj, x, y, punto, eje))
        yield [t.isoformat(), reloj.isoformat(), viaje, x, y, zona, eje, tramo, d, otro]
    for k, v in sorted(conteo.items()):
        print(*k, v, file=sys.stderr)
    print(
        "Saltos entre consultas consecutivas, incluidos los puntos fuera de ventana",
        file=sys.stderr,
    )
    for a, b in pairwise(completos):
        if a[0].date() == b[0].date() and a[4].distance(b[4]) > 2000:
            print(
                a[0].isoformat(),
                b[0].isoformat(),
                a[2],
                b[2],
                round(a[4].distance(b[4])),
                (b[0] - a[0]).total_seconds(),
                (b[1] - a[1]).total_seconds(),
                file=sys.stderr,
            )
    print(
        "Cambios entre ventanas y retrocesos con longitud mayor que 0,01 grados",
        file=sys.stderr,
    )
    for a, b in pairwise(serie):
        if a[0].date() == b[0].date() and (a[-1] != b[-1] or b[2] < a[2] - 0.01):
            print(
                a[0].isoformat(),
                b[0].isoformat(),
                a[2],
                b[2],
                round(a[4].distance(b[4])),
                (b[0] - a[0]).total_seconds(),
                (b[1] - a[1]).total_seconds(),
                file=sys.stderr,
            )


if __name__ == "__main__":
    tabla = csv.writer(sys.stdout, delimiter="\t", lineterminator="\n")
    tabla.writerow(
        [
            "consulta",
            "hora_fuente",
            "viaje",
            "lon",
            "lat",
            "ventana",
            "eje",
            "tramo",
            "metros",
            "otro_eje_m",
        ]
    )
    tabla.writerows(contrastar())
