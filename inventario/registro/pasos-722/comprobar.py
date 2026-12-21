"""Cruza ocho dependencias con las paradas de las ediciones de Renfe conservadas."""

import csv
import hashlib
import io
import json
import subprocess
from pathlib import Path
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[2]
VERSION = "69c05a7a3b54a94b85a727b6a42981e338ed9b4b"
FECHAS = ("11-08", "11-12", "11-17", "12-16", "12-17", "12-18", "12-19")
CODIGOS = {"15301", "22202", "22203", "22401", "31004", "31007", "31111", "54301"}


def buscar(original):
    with ZipFile(io.BytesIO(original)) as z:

        def filas(tabla):
            with (
                z.open(tabla + ".txt") as contenido,
                io.TextIOWrapper(contenido, encoding="utf-8-sig") as f,
            ):
                yield from csv.DictReader(f)

        nombres = {r["stop_id"] for r in filas("stops")}
        viajes = {r["trip_id"] for r in filas("trips")}
        secuencias = set()
        control = 0
        total = 0
        for parada in filas("stop_times"):
            cod, viaje = parada["stop_id"], parada["trip_id"]
            if cod not in nombres or viaje not in viajes:
                raise ValueError(f"Referencia desconocida en {viaje} {cod}")
            if cod in CODIGOS:
                raise ValueError(f"Revisar el paso por {cod} del viaje {viaje}")
            secuencias.add(viaje)
            total += 1
            if cod == "22200":
                control += 1
        if not control or secuencias != viajes:
            raise ValueError("Falta un viaje o la parada de control en Guillarei")
        return {
            "sha256": hashlib.sha256(original).hexdigest(),
            "viajes": len(viajes),
            "filas_de_parada": total,
            "en_guillarei": control,
            "de_los_ocho_en_stops": sorted(nombres & CODIGOS),
            "filas_de_los_ocho_en_stop_times": 0,
        }


def main():
    resultados = {}
    for fecha in FECHAS:
        nombre = "google_transit_av_ld_md_2026-" + fecha + ".zip"
        ruta = VERSION + ":backend/data/raw/renfe/" + nombre
        original = subprocess.check_output(["git", "show", ruta], cwd=ROOT)
        resultados[nombre] = buscar(original)
    meta = json.loads((ROOT / "registro/renfe-20261221-0203/fuente.json").read_text())
    ruta = ROOT / meta["archivo"]
    ultimo = buscar(ruta.read_bytes())
    if ultimo["sha256"] != meta["sha256"]:
        raise ValueError("La descarga del 21 no corresponde al original de la consulta")
    resultados[ruta.name] = ultimo
    print(
        json.dumps(
            {"instantánea": VERSION, "dependencias": sorted(CODIGOS), "archivos": resultados},
            indent=2,
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()
