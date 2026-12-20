"""Pasos del 04515 y el 04384 por Conxo a partir de las posiciones de Renfe."""

import csv
import gzip
import hashlib
import io
import json
from collections import defaultdict
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from shapely import Point, STRtree

from horarios import ROOT
from red import TO_GRID, features, project

ZONA = ZoneInfo("Europe/Madrid")
INICIO = date(2026, 11, 8)
FIN = date(2026, 12, 19)
DIRECTORIO = ROOT / "originales" / "posiciones-conxo"
NOMBRE = "conxo-renfe_2026-12-20.csv.gz"
URL = "https://trenes.valfiguer.com/api/v1/historial/{}.csv.gz"
CITA = "Fuente: Renfe Data (data.renfe.com), CC BY 4.0. Datos normalizados por trenes.valfiguer.com (Valfiguer)"
CABECERA = b"received_at,reported_at,train_id,source,trip_id,lat,lon,status,stop_id,delay_s,speed_kmh,flags"
ENLACE = "068420010"
OURENSE = {"068220111", "068220114", "160820120", "160820117"}
VILAGARCIA = {"068240044"}
SANTIAGO = {"068220116", "068240053"}
NUMEROS = ("04515", "04384")


def dias():
    return [INICIO + timedelta(days=n) for n in range((FIN - INICIO).days + 1)]


def extraer(ruta: Path, destino: Path):
    """Extrae las filas completas de los dos AVE de cada CSV sin modificar ningún campo."""
    archivos = {}
    datos = bytearray()
    for dia in dias():
        fichero = ruta / (dia.strftime("%Y%m%d") + ".csv.gz")
        contenido = fichero.read_bytes()
        filas = bytearray()
        with gzip.open(fichero, "rb") as tabla:
            cabecera = next(tabla)
            if cabecera.rstrip() != CABECERA:
                raise ValueError(f"{dia} lleva otra cabecera")
            if not datos:
                datos.extend(cabecera)
            for fila in tabla:
                if b",renfe_ld,04515" in fila or b",renfe_ld,04384" in fila:
                    if fila.split(b",", 5)[3] != b"renfe_ld":
                        raise ValueError("Revisar el tipo de tren")
                    filas.extend(fila)
        archivos[dia.isoformat()] = {
            "url": URL.format(dia),
            "sha256_gz": hashlib.sha256(contenido).hexdigest(),
            "sha256_filas": hashlib.sha256(filas).hexdigest(),
            "filas": filas.count(b"\n"),
        }
        datos.extend(filas)
    registro = {
        "licencia": "https://creativecommons.org/licenses/by/4.0/",
        "fuente": CITA,
        "consulta": "2026-12-20",
        "selección": "Filas completas de renfe_ld del 04515 y 04384 en el orden de cada original, con una sola cabecera.",
        "sha256_csv": hashlib.sha256(datos).hexdigest(),
        "días": archivos,
    }
    destino.mkdir()
    (destino / NOMBRE).write_bytes(gzip.compress(datos, mtime=0))
    (destino / "fuentes.json").write_text(json.dumps(registro, ensure_ascii=False, indent=2) + "\n")


def leer(directorio=DIRECTORIO):
    registro = json.loads((directorio / "fuentes.json").read_bytes())
    datos = gzip.decompress((directorio / NOMBRE).read_bytes())
    if registro["fuente"] != CITA or registro["sha256_csv"] != hashlib.sha256(datos).hexdigest():
        raise ValueError("Revisar el origen y el extracto de Valfiguer")
    with io.BytesIO(datos) as crudo:
        if next(crudo).rstrip() != CABECERA:
            raise ValueError("Revisar las columnas")
        for dia in dias():
            ref = registro["días"][dia.isoformat()]
            bloque = b"".join(next(crudo) for _ in range(ref["filas"]))
            if (
                ref["url"] != URL.format(dia)
                or hashlib.sha256(bloque).hexdigest() != ref["sha256_filas"]
            ):
                raise ValueError(f"Revisar las posiciones de {dia}")
        if crudo.read():
            raise ValueError("Hay posiciones sin referencia")
    for fila in csv.DictReader(io.StringIO(datos.decode())):
        numero = fila["trip_id"][:5]
        if (
            numero not in NUMEROS
            or fila["source"] != "renfe_ld"
            or fila["train_id"] != "renfe_ld:" + fila["trip_id"]
        ):
            raise ValueError("La posición no corresponde a uno de los dos trenes")
        instante = datetime.fromtimestamp(int(fila["received_at"]), ZONA)
        if INICIO <= instante.date() <= FIN and 11 <= instante.hour <= 22:
            yield instante, numero, fila


def catalogo():
    registros = json.loads((ROOT / "fuentes.json").read_bytes())
    adif = features(registros, "tramos", "CODTRAMO")
    tramos = {k: project(v) for k, v in adif.items()}
    return tramos, STRtree(list(tramos.values()))


def localizar(tramos, arbol, claves, fila):
    x, y = float(fila["lon"]), float(fila["lat"])
    if not (-8.824 < x < -7.87 and 42.306 < y < 42.944):
        return None
    p = Point(*TO_GRID(x, y))
    distancias = sorted(
        (p.distance(tramos[claves[i]]), claves[i])
        for i in arbol.query(p, predicate="dwithin", distance=450)
    )
    if not distancias or distancias[0][0] > 12:
        return None
    distancia, tramo = distancias[0]
    otra = distancias[1][0] if len(distancias) > 1 else 450
    return tramo, distancia, otra, tramos[tramo].project(p)


def elegir(registros, numero):
    """Los puntos del enlace y los de las dos ramas deben corresponder al mismo viaje."""
    antes, despues = (OURENSE, VILAGARCIA) if numero == "04515" else (VILAGARCIA, OURENSE)
    if any(
        tramo in SANTIAGO and margen > 50 and abscisa > 500
        for _, tramo, _, margen, abscisa, _ in registros
    ):
        return None
    for hora, tramo, d, margen, _, viaje in sorted(registros, key=lambda x: -x[3]):
        if tramo != ENLACE or d > 5 or margen <= 50:
            continue
        previos = [t for t, k, *_, v in registros if k in antes and v == viaje and t < hora]
        siguientes = [t for t, k, *_, v in registros if k in despues and v == viaje and t > hora]
        if previos and siguientes and min(siguientes) - max(previos) <= timedelta(minutes=10):
            return viaje, max(previos), hora, min(siguientes), round(d, 1), round(margen, 1)
    return None


def pasos(directorio=DIRECTORIO):
    tramos, arbol = catalogo()
    claves = list(tramos)
    por_tren = defaultdict(list)
    for hora, numero, fila in leer(directorio):
        lugar = localizar(tramos, arbol, claves, fila)
        if lugar:
            por_tren[hora.date(), numero].append((hora, *lugar, fila["trip_id"]))
    return {k: paso for k, a in sorted(por_tren.items()) if (paso := elegir(a, k[1])) is not None}


if __name__ == "__main__":
    for (dia, numero), (viaje, antes, enlace, despues, d, margen) in pasos().items():
        print(dia, numero, viaje, antes.time(), enlace.time(), despues.time(), d, margen)
