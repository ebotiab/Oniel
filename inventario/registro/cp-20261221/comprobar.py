"""Cotejar la oferta del Raiano con la selección del visor y con la API de Badajoz."""

import argparse
import csv
import hashlib
import io
import json
import zipfile
from pathlib import Path

import raiano
from recorte_cp import build

HUELLA_CP = "8ae6810bf8230971b3f7bd2d0a051a6850d58317b39b13771dfc85c6c89d8c4b"
HUELLA_CUADRO = "9cd9c07d594740d1acd42118509090dfc15e25d604830086d889eacbd01e68cf"
HUELLA_PUBLICADA = "ba13af42909adf89f7043842d9b0005edf553b7a1af78e4b7c9af8c3948552f1"
DIAS = (
    "2026-12-12",
    "2026-12-13",
    "2026-12-18",
    "2026-12-19",
    "2026-12-21",
    "2026-12-24",
    "2026-12-25",
    "2026-12-26",
    "2027-01-01",
    "2027-03-28",
    "2027-07-03",
    "2027-10-31",
    "2027-12-11",
    "2027-12-12",
)


def huella(datos):
    return hashlib.sha256(datos).hexdigest()


def verificar_oferta(gtfs, cuadro):
    if huella(gtfs.read_bytes()) != HUELLA_CP or huella(cuadro.read_bytes()) != HUELLA_CUADRO:
        raise ValueError("La edición del GTFS o del cuadro cambió. Se necesita un nuevo cotejo.")
    fichas = raiano.facts(edition="20261219")
    patrones = raiano.expected(fichas)
    raiano.feed_check(gtfs, fichas, patrones)
    raiano.check_board(cuadro, fichas)
    archivo = io.BytesIO()
    tablas = build(gtfs, fichas)
    with zipfile.ZipFile(archivo, "w") as destino:
        for nombre, contenido in tablas.items():
            texto = io.StringIO(newline="")
            csv.writer(texto, lineterminator="\n").writerows(contenido)
            destino.writestr(
                zipfile.ZipInfo(nombre + ".txt"),
                texto.getvalue().encode(),
                compress_type=zipfile.ZIP_DEFLATED,
            )
    seleccion = huella(archivo.getvalue())
    if seleccion != HUELLA_PUBLICADA:
        raise ValueError("La selección de la frontera ha cambiado")
    return {
        "gtfs": HUELLA_CP,
        "cuadro": HUELLA_CUADRO,
        "selección": seleccion,
        "tablas": sorted(tablas),
        "circulaciones": {n: len(fechas) for n, (fechas, _) in sorted(patrones.items())},
        "desde_el_21_de_diciembre": {
            n: sum(d.isoformat() >= "2026-12-21" for d in fechas)
            for n, (fechas, _) in sorted(patrones.items())
        },
    }


def verificar_dia(dia, datos):
    fuera = dia < "2026-12-13" or dia > "2027-12-11"
    navidad = dia == "2026-12-25"
    faltan = datos.get("missing_operator_ids") or []
    parcial = datos.get("partial_operator_ids") or []
    if faltan != (["cp"] if fuera else []) or parcial != (["cp"] if navidad else []):
        raise ValueError(f"{dia} disponibilidad de CP distinta")
    pasos = datos["passes"]
    if any(p["service"]["operator_id"] != "cp" or p.get("later_passes") for p in pasos):
        raise ValueError(f"{dia} revisar el operador o el sentido")
    numeros = [] if fuera else ["485", "486"] if navidad else ["481", "482", "485", "486"]
    if [p["service"]["train_number"] for p in pasos] != numeros:
        raise ValueError(f"{dia} faltan o sobran servicios")
    horas = {"481": "12:55", "482": "14:09", "485": "17:31", "486": "19:41"}
    for n, p in zip(numeros, pasos, strict=True):
        sale = n in ("482", "486")
        if p["km_increasing"] is not sale or p["enter" if sale else "exit"] != horas[n]:
            raise ValueError(f"{dia} comprobar Badajoz en el {n}")
        publicado = n in ("481", "482") and dia >= "2026-12-19"
        if p["kind"] != ("publicado" if publicado else "estimado"):
            raise ValueError(f"{dia} comprobar si hay hora publicada para el {n}")
        if publicado and p["exit" if sale else "enter"] != ("14:14" if sale else "12:50"):
            raise ValueError(f"{dia} comprobar la hora de cruce en el {n}")
    return {
        "día": dia,
        "faltan": faltan,
        "parcial": parcial,
        "pasos": [
            [n, p["kind"], p["enter"], p["exit"], p["km_increasing"]]
            for n, p in zip(numeros, pasos, strict=True)
        ],
    }


def verificar_app(ruta):
    publicado = json.loads((ruta / "coverage.json").read_bytes())
    (edicion,) = [e for e in publicado["datasets"] if e["source_id"] == "cp-raiano"]
    if (edicion["id"], edicion["valid_from"], edicion["valid_to"], edicion["sha256"]) != (
        "cp-raiano-2026-12-19",
        "2026-12-19",
        "2027-12-11",
        HUELLA_PUBLICADA,
    ):
        raise ValueError("Ha cambiado la edición que muestra el visor")
    return [verificar_dia(dia, json.loads((ruta / f"{dia}.json").read_bytes())) for dia in DIAS]


if __name__ == "__main__":
    opciones = argparse.ArgumentParser(description=__doc__)
    opciones.add_argument("gtfs", type=Path)
    opciones.add_argument("cuadro", type=Path)
    opciones.add_argument("respuestas", type=Path)
    args = opciones.parse_args()
    oferta = verificar_oferta(args.gtfs, args.cuadro)
    oferta["producción"] = verificar_app(args.respuestas)
    print(json.dumps(oferta, ensure_ascii=False, indent=2))
