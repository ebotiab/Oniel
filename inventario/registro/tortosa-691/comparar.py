"""Cotejo por día del cuadro de Navidad y la oferta de Renfe. No atribuye identidades por hora."""

import argparse
import csv
import hashlib
import re
import subprocess
import sys
from datetime import date, timedelta
from pathlib import Path

from horarios import combine, read_trains
from r16 import brazo, completar, por_fecha

FUENTES = Path(__file__).resolve().parents[2] / "originales"
PDF = "8123915b1277f77a9ea32775e9a2c12e39038a54b3cc81acc64de530d7c96945"
INICIO = date(2026, 12, 22)
FIN = date(2027, 1, 6)
V = "65312"
T = "65400"
A = "65402"
U = "65314"
# Candidatos por orden de paradas. No se asignan entre sí los trenes de números distintos.
PAREJAS = {
    "33718": "14018",
    "30722": "14022",
    "33704": "14304",
    "30720": "14020",
    "30702": "14302",
    "30716": "14016",
    "18052": "18054",
    "18055": "18055",
    "18093": "18093",
    "18096": "18096",
    "18868": "35869",
    "08968": "35968",
    **{str(i): str(i) for i in range(18120, 18136)},
}
SUSPENSION = {("18135", date(2026, 12, 24)), ("18120", date(2026, 12, 25))}
PARTES = {"18054": "18052", "18055": "18056", "18096": "18096", "18093": "18094"}


def filas(path):
    if hashlib.sha256(path.read_bytes()).hexdigest() != PDF:
        raise ValueError("Ha cambiado el PDF de Rodalies")
    texto = subprocess.check_output(["pdftotext", "-layout", str(path), "-"], text=True)
    datos = {}
    texto = re.sub(r"(18120\s+RE\s+5\.44)\s+C\s+", r"\1 ", texto)
    for linea in texto.splitlines():
        m = re.search(r"\b(\d{5})\b\s+(?:RE|\*)\s+", linea)
        if not m:
            continue
        numero = m[1]
        if numero in datos:
            raise ValueError(numero)
        datos[numero] = tuple(
            f"{int(h):02}:{minuto}" for h, minuto in re.findall(r"\b(\d{1,2})\.(\d{2})\b", linea)
        )
    if set(datos) != set(PAREJAS):
        raise ValueError(f"Revisar el cuadro impreso {sorted(set(datos) ^ set(PAREJAS))}")
    return datos


def fuente(id, nombre, numeros):
    t, _, avisos = read_trains(id, FUENTES / nombre)
    return por_fecha(x for x in combine(t, avisos) if x.number in numeros)


def hhmm(s):
    if s % 60:
        raise ValueError(s)
    return f"{s // 3600:02}:{s // 60 % 60:02}"


def extraer(renfe, local, fecha, numero):
    tren = renfe.get((fecha, numero))
    if tren is None:
        return []
    paradas = tren.calls
    if numero in ("18054", "18055"):
        prolongacion = "18084" if numero == "18054" else "18189"
        paradas = brazo(tren, renfe[fecha, prolongacion])
    if numero in PARTES and (fecha, PARTES[numero]) in local:
        paradas = completar(paradas, local[fecha, PARTES[numero]].calls)
    if numero in ("18093", "18096") or numero.startswith("14"):
        if numero == "18093" or (numero.startswith("14") and tren.calls[0].stop == T):
            paradas = paradas[: next(i for i, c in enumerate(paradas) if c.stop == V) + 1]
        else:
            paradas = paradas[next(i for i, c in enumerate(paradas) if c.stop == V) :]
    return [(c.stop, hhmm(c.departure if c is not tren.calls[-1] else c.arrival)) for c in paradas]


EDICION_23 = date(2026, 12, 23)
ORIGINALES_23 = {
    "renfe-20261223/originales/google_transit_av_ld_md_2026-12-23.zip": (
        "85f292039b52c73ec7b92a1f655c80a9ea23ec89ed108a8a90899f319727a6b1"
    ),
    "regionales-20261223/originales/rodalies_2026-12-23.zip": (
        "be8702dc23b554f0cccd5c92c5c65a0333e8cc560cf9e214c8f7e59040d07864"
    ),
}


def edicion_23():
    archivos = []
    for nombre, sha in ORIGINALES_23.items():
        archivo = Path(__file__).resolve().parents[1] / nombre
        if hashlib.sha256(archivo.read_bytes()).hexdigest() != sha:
            raise ValueError(f"Ha cambiado {nombre}")
        archivos.append(archivo)
    return tuple(archivos)


def edicion_22():
    nacional = (
        Path(__file__).resolve().parents[1]
        / "renfe-20261222/originales/google_transit_av_ld_md_2026-12-22.zip"
    )
    regional = FUENTES / "rodalies_2026-12-18.zip"
    for archivo, sha in (
        (nacional, "a83acae490ceb152d58da573d56558cc31be3d94bcd46dce9c99ab665e2c402e"),
        (regional, "900f48a050bcb5bcbf40df970713af0d8274a442d5cc564ebbe16d44d0919711"),
    ):
        if hashlib.sha256(archivo.read_bytes()).hexdigest() != sha:
            raise ValueError(f"Ha cambiado {archivo.name}")
    return nacional, regional


def calendario(nacional, regional):
    renfe = fuente(
        "renfe",
        nacional,
        set(PAREJAS.values()) | {"18084", "18189", "14014"},
    )
    local = fuente("rodalies", regional, set(PARTES.values()))
    return renfe, local


def main(path, edicion=None):
    datos = filas(path)
    if edicion == EDICION_23:
        primera = calendario(*edicion_22())
        resto = calendario(*edicion_23())
    elif edicion is None:
        primera = resto = calendario(
            "google_transit_av_ld_md_2026-12-20.zip", "rodalies_2026-12-18.zip"
        )
    else:
        raise ValueError(f"Edición no contrastada: {edicion}")
    tabla = csv.writer(sys.stdout, quoting=csv.QUOTE_ALL, delimiter="\t", lineterminator="\n")
    tabla.writerow(
        [
            "fecha",
            "número_cuadro",
            "número_candidato",
            "horas_cuadro",
            "horas_GTFS",
            "estado",
            "diferencias_en_orden",
        ]
    )
    for d in range((FIN - INICIO).days + 1):
        fecha = INICIO + timedelta(days=d)
        renfe, local = primera if fecha == INICIO else resto
        for impreso, numero in sorted(PAREJAS.items()):
            ref = datos[impreso]
            estaciones = extraer(renfe, local, fecha, numero)
            diferencias = []
            if (numero, fecha) in SUSPENSION:
                estado = "supresión expresa"
            elif (impreso == "30716" and fecha.weekday() == 5) or (
                impreso == "33718" and fecha.weekday() == 6
            ):
                if estaciones:
                    raise ValueError(f"{numero}: candidato en día excluido por el cuadro")
                estado = "exclusión semanal concordante"
            elif not estaciones:
                estado = "sin salida del candidato en el fichero"
            elif len(ref) != len(estaciones):
                estado = "revisar las paradas"
            else:
                for (codigo, hora), publicada in zip(estaciones, ref, strict=True):
                    if hora != publicada:
                        diferencias.append(f"{codigo} {publicada}/{hora}")
                estado = "horas distintas" if diferencias else "horas iguales"
            tabla.writerow(
                [fecha, impreso, numero, len(ref), len(estaciones), estado, ", ".join(diferencias)]
            )
        if (fecha, "14014") in renfe:
            tabla.writerow(
                [
                    fecha,
                    "",
                    "14014",
                    "",
                    len(extraer(renfe, local, fecha, "14014")),
                    "sin fila propia en el cuadro",
                    "",
                ]
            )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cuadro", type=Path)
    parser.add_argument("--edicion", type=date.fromisoformat, choices=[EDICION_23])
    args = parser.parse_args()
    main(args.cuadro, args.edicion)
