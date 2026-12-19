"""Archivo de observaciones de Renfe con una copia original por posición distinta."""

import gzip
import hashlib
import json
from contextlib import ExitStack
from datetime import datetime
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo
from zoneinfo import ZoneInfo

ZONA = ZoneInfo("Europe/Madrid")


def guardar(carpeta, destino, hasta, posiciones):
    """Conservar originales completos. Cada punto distinto escoge la primera captura."""
    if destino.exists():
        raise ValueError(f"Ya existe {destino}")
    vistos = set()
    fuentes = {}
    meta = []
    for p in carpeta.glob("renfe-geo-*.json.meta"):
        d = json.loads(p.read_bytes())
        if (
            str(d["status"]).split(" ", 1)[0] != "200"
            or d["url"] != "https://gtfsrt.renfe.com/vehicle_positions_LD.json"
        ):
            continue
        fecha = datetime.fromisoformat(d["when"]).astimezone(ZONA)
        if "2026-12-16" <= fecha.isoformat() <= hasta:
            meta.append((fecha, p, d))
    destino.mkdir(parents=True)
    with ExitStack() as pila:
        paquetes = {}
        for fecha, p, d in sorted(meta):
            f = p.with_suffix("")
            if f.exists():
                raw = f.read_bytes()
            else:
                raw = gzip.decompress(f.with_suffix(".json.gz").read_bytes())
            if hashlib.sha256(raw).hexdigest() != d["sha256"]:
                raise ValueError(f"Huella incorrecta en {p}")
            datos = json.loads(raw)
            if not datos.get("entity"):
                continue
            puntos = {(t.date(), n, xy) for t, n, _, _, xy in posiciones(datos)}
            if not puntos - vistos:
                continue
            vistos.update(puntos)
            k = fecha.strftime("renfe-%Y-%m-%d_%H%M%S")
            if k in fuentes:
                raise ValueError(f"Dos capturas de la misma fecha {fecha}")
            dia = str(fecha.date()) + ".zip"
            if dia not in paquetes:
                paquetes[dia] = pila.enter_context(ZipFile(destino / dia, "x"))
            archivo = k + ".json"
            paquetes[dia].writestr(
                ZipInfo(archivo, fecha.timetuple()[:6]), raw, compress_type=ZIP_DEFLATED
            )
            fuentes[k] = {
                "paquete": dia,
                "archivo": archivo,
                "autor": "Renfe Viajeros",
                "ficha": "https://data.renfe.com/dataset/posicion-vehiculos-av-ld-md",
                "licencia": "CC BY 4.0",
                "condiciones": "https://creativecommons.org/licenses/by/4.0/",
                "origen": d["url"],
                "consulta": fecha.isoformat(),
                "sha256": d["sha256"],
            }
    if not fuentes:
        raise ValueError("No se encontraron posiciones en la selección")
    (destino / "fuentes.json").write_text(json.dumps(fuentes, indent=2, ensure_ascii=False) + "\n")


def leer_paquetes(carpeta, posiciones):
    archivo = json.loads((carpeta / "fuentes.json").read_bytes())
    with ExitStack() as pila:
        paquetes = {}
        for clave, info in sorted(archivo.items()):
            dia = info["paquete"]
            if dia not in paquetes:
                paquetes[dia] = pila.enter_context(ZipFile(carpeta / dia))
            datos = paquetes[dia].read(info["archivo"])
            if hashlib.sha256(datos).hexdigest() != info["sha256"]:
                raise ValueError(f"Huella incorrecta en {clave}")
            for row in posiciones(json.loads(datos)):
                yield *row, clave, info["consulta"]
