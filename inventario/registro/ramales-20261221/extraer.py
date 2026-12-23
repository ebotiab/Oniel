"""Selecciona el entorno de cuatro ramales. Mantiene filas originales completas de Renfe."""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
from datetime import date
from pathlib import Path

from pyproj import Transformer

from ejes import read_table
from red import Network

CABECERA = b"received_at,reported_at,train_id,source,trip_id,lat,lon,status,stop_id,delay_s,speed_kmh,flags"
ARCHIVO = "https://trenes.valfiguer.com/api/v1/historial/{}.csv.gz"
CITA = "Fuente: Renfe Data (data.renfe.com), CC BY 4.0. Datos normalizados por trenes.valfiguer.com (Valfiguer)"
VENTANAS = {
    "Moreda": ["044140010", "044160010", "044100040"],
    "Maravillas": ["044200010"],
    "Villallana": ["130-VILLALLANA-I"],
    "Padrún": ["061320010", "061320020"],
}
DIAS = [f"202612{d:02}" for d in range(12, 21)]


def limites():
    claves = {k for v in read_table("ejes") for k in v["secuencia"].split()[::2]}
    red = Network.read(claves)
    a_lonlat = Transformer.from_crs(25830, 4326, always_xy=True)
    cajas = {}
    for zona, tramos in VENTANAS.items():
        bordes = [red.sections[k].path.bounds for k in tramos]
        x, y = a_lonlat.transform(
            min(t[0] for t in bordes) - 1000, min(t[1] for t in bordes) - 1000
        )
        xx, yy = a_lonlat.transform(
            max(t[2] for t in bordes) + 1000, max(t[3] for t in bordes) + 1000
        )
        cajas[zona] = [round(v, 5) for v in [x, y, xx, yy]]
    return cajas


def capturar(carpeta):
    cajas = limites()
    filas = bytearray(CABECERA + b"\n")
    registro = {
        "fuente": CITA,
        "consulta": "2026-12-21",
        "licencia": "https://creativecommons.org/licenses/by/4.0/",
        "ventanas": cajas,
        "selección": "Filas completas de renfe_ld con posición dentro de las ventanas, en orden de fecha y de aparición. Una sola cabecera.",
        "días": {},
    }
    for dia in DIAS:
        origen = carpeta / (dia + ".csv.gz")
        datos = bytearray()
        with gzip.open(origen, "rb") as f:
            if next(f).rstrip() != CABECERA:
                raise ValueError(f"{dia} lleva otra cabecera")
            for fila in f:
                if b",renfe_ld," not in fila:
                    continue
                entrada = fila.rstrip().split(b",")
                if len(entrada) != 12 or entrada[3] != b"renfe_ld":
                    raise ValueError(f"Revisar el formato de {dia}")
                if not entrada[5] or not entrada[6]:
                    continue
                y, x = float(entrada[5]), float(entrada[6])
                if any(a <= x <= c and b <= y <= d for a, b, c, d in cajas.values()):
                    datos.extend(fila)
        registro["días"][dia] = {
            "url": ARCHIVO.format(date.fromisoformat(dia)),
            "sha256_gz": hashlib.sha256(origen.read_bytes()).hexdigest(),
            "sha256_filas": hashlib.sha256(datos).hexdigest(),
            "filas": datos.count(b"\n"),
        }
        filas.extend(datos)
    registro["sha256_csv"] = hashlib.sha256(filas).hexdigest()
    return registro, filas


def principal():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("originales", type=Path)
    p.add_argument("destino", type=Path)
    args = p.parse_args()
    registro, filas = capturar(args.originales)
    args.destino.mkdir()
    (args.destino / "fuentes.json").write_text(
        json.dumps(registro, indent=2, ensure_ascii=False) + "\n"
    )
    (args.destino / "posiciones_2026-12-21.csv.gz").write_bytes(gzip.compress(filas, mtime=0))


if __name__ == "__main__":
    principal()
