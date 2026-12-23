"""Extractos verificables de las posiciones históricas de Renfe conservadas por Valfiguer."""

import csv
import gzip
import hashlib
import io
import json
from datetime import UTC, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

ZONA = ZoneInfo("Europe/Madrid")
URL = "https://trenes.valfiguer.com/api/v1/historial/{}.csv.gz"
CITA = "Fuente: Renfe Data (data.renfe.com), CC BY 4.0. Datos normalizados por trenes.valfiguer.com (Valfiguer)"
CABECERA = b"received_at,reported_at,train_id,source,trip_id,lat,lon,status,stop_id,delay_s,speed_kmh,flags"


def seleccion(numeros):
    primero, segundo = ", ".join(numeros[:-1]), numeros[-1]
    return f"Filas completas de renfe_ld del {primero} y {segundo} en el orden de cada original, con una sola cabecera."


def extraer(ruta: Path, destino: Path, nombre, numeros, dias, consulta):
    claves = tuple(f",renfe_ld,{numero}".encode() for numero in numeros)
    archivos = {}
    datos = bytearray()
    for dia in dias:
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
                if any(clave in fila for clave in claves):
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
        "consulta": consulta,
        "selección": seleccion(numeros),
        "sha256_csv": hashlib.sha256(datos).hexdigest(),
        "días": archivos,
    }
    destino.mkdir()
    (destino / nombre).write_bytes(gzip.compress(datos, mtime=0))
    (destino / "fuentes.json").write_text(json.dumps(registro, ensure_ascii=False, indent=2) + "\n")


def leer(directorio, nombre, numeros, dias, *, dias_utc=False):
    registro = json.loads((directorio / "fuentes.json").read_bytes())
    datos = gzip.decompress((directorio / nombre).read_bytes())
    if (
        registro["fuente"] != CITA
        or registro["licencia"] != "https://creativecommons.org/licenses/by/4.0/"
        or registro["selección"] != seleccion(numeros)
        or set(registro["días"]) != {dia.isoformat() for dia in dias}
        or registro["sha256_csv"] != hashlib.sha256(datos).hexdigest()
    ):
        raise ValueError("Revisar el origen y el extracto de Valfiguer")
    with io.BytesIO(datos) as crudo:
        if next(crudo).rstrip() != CABECERA:
            raise ValueError("Revisar las columnas")
        for dia in dias:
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
            numero not in numeros
            or fila["source"] != "renfe_ld"
            or fila["train_id"] != "renfe_ld:" + fila["trip_id"]
        ):
            raise ValueError("La posición no corresponde a los trenes seleccionados")
        instante = datetime.fromtimestamp(int(fila["received_at"]), ZONA)
        # Los CSV diarios se agrupan por fecha UTC. El día del tren se
        # determina después en hora local y puede ser el anterior al del paso.
        if dias_utc and instante.astimezone(UTC).date() not in dias:
            raise ValueError("Fecha distinta a la del archivo diario de Valfiguer")
        if dias_utc or instante.date() in dias:
            yield instante, numero, fila
