"""Cruce independiente de las posiciones y los accesos a Sants, del 15 al 21 de diciembre."""

import argparse
import csv
import gzip
import hashlib
import io
import json
import sys
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from shapely import Point, box
from shapely.geometry import shape

from red import ROOT, TO_GRID, features, project

BASE = Path(__file__).resolve().parent
ZONA = ZoneInfo("Europe/Madrid")
ACCESO = "022760200"
COMUN = "022400130"
CAJA = (2.075, 41.32, 2.15, 41.41)
SANTS = (2.139723, 41.379074)
PUBLICADO = BASE.parent / "revision-141" / "vilafranca.tsv"


def huella(datos):
    return hashlib.sha256(datos).hexdigest()


def clave(numero, recibido):
    hora = datetime.fromtimestamp(recibido, ZONA)
    return numero, (hora.date() - timedelta(days=hora.hour < 3)).isoformat()


def seleccion(ruta, pares):
    """Filas completas en el orden de cada fichero UTC. La hora se ha normalizado en origen."""
    numeros = {n.encode() for n, _ in pares}
    with gzip.open(ruta, "rb") as f:
        cabecera = next(f)
        assert cabecera.split(b",")[:5] == [
            b"received_at",
            b"reported_at",
            b"train_id",
            b"source",
            b"trip_id",
        ]
        yield cabecera
        for fila in f:
            if b",renfe_ld," not in fila:
                continue
            campos = fila.split(b",", 5)
            if campos[3] != b"renfe_ld" or campos[4][:5] not in numeros:
                continue
            assert campos[2] == b"renfe_ld:" + campos[4]
            if clave(campos[4][:5].decode(), int(campos[0])) in pares:
                yield fila


def leer(pares, originales):
    fuentes = json.loads((BASE / "fuentes.json").read_bytes())["archivos"]
    assert len(fuentes) == 8
    for dia, ref in enumerate(fuentes, 15):
        nombre = f"2026-12-{dia:02}.csv.gz"
        assert ref["url"] == "https://trenes.valfiguer.com/api/v1/historial/" + nombre
        filas = gzip.decompress((BASE / "originales" / nombre).read_bytes())
        assert huella(filas) == ref["sha256_csv_seleccion"]
        if originales:
            ruta = originales / nombre
            assert huella(ruta.read_bytes()) == ref["sha256_gz"]
            assert b"".join(seleccion(ruta, pares)) == filas
        registros = list(csv.DictReader(io.StringIO(filas.decode())))
        assert len(registros) == ref["filas"]
        for r in registros:
            assert r["source"] == "renfe_ld" and r["train_id"] == "renfe_ld:" + r["trip_id"]
            assert r["flags"] == "hora_de_cabecera|reloj_fuente_corregido_1h"
            k = clave(r["trip_id"][:5], int(r["received_at"]))
            assert k in pares
            yield k, r


def lineas():
    red = features(json.loads((ROOT / "fuentes.json").read_bytes()), "tramos", "CODTRAMO")
    zona = box(*CAJA).buffer(0.001)
    mapa = {
        c: project(f)
        for c, f in red.items()
        if f["geometry"] and zona.intersects(shape(f["geometry"]))
    }
    tramo = mapa[ACCESO]
    assert Point(tramo.coords[-1]).distance(mapa[COMUN]) < 0.1
    assert Point(tramo.coords[0]).distance(mapa[COMUN]) > 3500
    return mapa


def secuencias(puntos, signo):
    """Separar huecos y cambios de sentido antes de medir el desplazamiento."""
    partes = []
    for p in puntos:
        if partes:
            q = partes[-1][-1]
            if (
                0 < p[0] - q[0] <= 45
                and p[1] > q[1]
                and signo * (q[2] - p[2]) > 30
                and p[3] == q[3]
            ):
                partes[-1].append(p)
                continue
        partes.append([p])
    return [s for s in partes if len(s) >= 2 and signo * (s[0][2] - s[-1][2]) >= 100]


def examen(registros, mapa, origen):
    oeste, sur, este, norte = CAJA
    locales = []
    candidatas = []
    referencias = Counter()
    for r in registros:
        if not r["lat"] or not r["lon"]:
            continue
        x, y = float(r["lon"]), float(r["lat"])
        if not (oeste < x < este and sur < y < norte):
            continue
        locales.append(r)
        p = Point(*TO_GRID(x, y))
        dist = {k: eje.distance(p) for k, eje in mapa.items()}
        t = int(r["received_at"])
        f = int(r["reported_at"])
        if (x, y) == SANTS:
            referencias["fijas"] += 1
        elif dist[COMUN] < 1:
            referencias["común"] += 1
            if dist[ACCESO] < 1:
                referencias["empalme"] += 1
        else:
            referencias["otras"] += 1
        if (
            dist[ACCESO] >= 1
            or min(v for k, v in dist.items() if k != ACCESO) <= 10
            or not 0 <= t - f <= 20
        ):
            continue
        candidatas.append((t, f, mapa[ACCESO].project(p), r["trip_id"]))
    assert origen in ("71600", "71801")
    signo = 1 if origen == "71600" else -1
    series = secuencias(candidatas, signo)
    if series:
        estado = "276"
    elif not registros:
        estado = "sin filas"
    elif not locales:
        estado = "fuera de la zona"
    elif referencias["otras"] == 0 and referencias["fijas"] and not candidatas:
        estado = "sin posición intermedia que distinga el acceso"
    else:
        estado = "revisar"

    def hora(t):
        return datetime.fromtimestamp(t, ZONA).isoformat()

    intervalos = " | ".join(f"{hora(s[0][0])} a {hora(s[-1][0])}" for s in series)
    return {
        "filas": len(registros),
        "en la zona": len(locales),
        "coordenada de Sants": referencias["fijas"],
        "240": referencias["común"],
        "de ellas en el empalme": referencias["empalme"],
        "276 exclusivas": len(candidatas),
        "series": len(series),
        "intervalos": intervalos,
        "resultado": estado,
    }


def auditar(originales=None):
    with PUBLICADO.open() as f:
        filas = list(csv.DictReader(f, delimiter="\t"))
    pares = {(r["número"], r["salida"]): r for r in filas}
    assert len(pares) == len(filas) == 56
    grupos = defaultdict(list)
    for k, r in leer(pares, originales):
        grupos[k].append(r)
    mapa = lineas()
    for k, r in sorted(pares.items()):
        valores = examen(grupos[k], mapa, r["desde"])
        acceso = valores["resultado"]
        assert acceso != "revisar", (k, valores)
        assert r["acceso"] == ("276" if acceso == "276" else ""), (k, valores, r["acceso"])
        yield {"número": k[0], "salida": k[1], "desde": r["desde"], **valores}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--originales",
        type=Path,
        help="Ficheros diarios completos de Valfiguer con nombre AAAA-MM-DD.csv.gz",
    )
    args = parser.parse_args()
    tabla = list(auditar(args.originales))
    salida = csv.DictWriter(
        sys.stdout, fieldnames=tabla[0].keys(), delimiter="\t", lineterminator="\n"
    )
    salida.writeheader()
    salida.writerows(tabla)


if __name__ == "__main__":
    main()
