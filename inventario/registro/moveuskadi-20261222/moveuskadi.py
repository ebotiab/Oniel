"""Contraste de horarios del Gobierno Vasco con otras dos distribuciones."""

import csv
import hashlib
import io
import json
from collections import Counter
from pathlib import Path
from zipfile import ZipFile

from contraste_euskotren import filas, paradas, tabla
from contraste_fgv import calendario

BASE = Path(__file__).parent
HENDAIA = BASE.parent / "hendaia-20261222"
TREN = "ES:Euskotren:Journey:15791310:"


def original(nombre):
    meta = json.loads((BASE / "fuentes.json").read_bytes())[nombre]
    f = BASE / meta["fichero"]
    if hashlib.sha256(f.read_bytes()).hexdigest() != meta["sha256"]:
        raise ValueError(f"Original alterado en {nombre}")
    return f


def tabla_unica(z, nombre, clave):
    d = {}
    for x in filas(z, nombre):
        k = tuple(x[c] for c in clave.split())
        if k in d:
            raise ValueError(f"Clave duplicada en {nombre}")
        d[k] = x
    return d


def cotejar(a, b, n, clave):
    x = tabla_unica(a, n, clave)
    y = tabla_unica(b, n, clave)
    if x.keys() != y.keys():
        raise ValueError(f"Filas distintas en {n}")
    diferencias = Counter()
    for k, i in x.items():
        j = y[k]
        for c in i.keys() & j.keys():
            if i[c] == j[c]:
                continue
            diferencias[c] += 1
            if c == "shape_dist_traveled" and abs(float(i[c]) - float(j[c])) <= 0.015:
                continue
            if c in ("stop_lat", "shape_pt_lat") and abs(float(i[c]) - float(j[c])) <= 0.00001:
                continue
            if c in ("location_type", "wheelchair_boarding") and (i[c], j[c]) == ("0", ""):
                continue
            if c == "stop_name" and i[c].strip() == j[c].strip():
                continue
            if c == "route_text_color" and (i[c], j[c]) == ("000000", ""):
                continue
            raise ValueError(f"Revisar {n} {k} {c}, {i[c]} frente a {j[c]}")
    return {"filas": len(x), "diferencias_en_campos_comunes": dict(sorted(diferencias.items()))}


def contrastar():
    informe = {}
    trans = json.loads((HENDAIA / "fuentes.json").read_bytes())["euskotren-20261222"]
    copia = HENDAIA / trans["fichero"]
    if hashlib.sha256(copia.read_bytes()).hexdigest() != trans["sha256"]:
        raise ValueError("Ha cambiado la copia de Transitous")
    with ZipFile(original("euskotren")) as oficial, ZipFile(copia) as secundario:
        for nombre, clave in (
            ("routes", "route_id"),
            ("trips", "trip_id"),
            ("calendar", "service_id"),
            ("calendar_dates", "service_id date"),
            ("stops", "stop_id"),
            ("stop_times", "trip_id stop_sequence"),
            ("shapes", "shape_id shape_pt_sequence"),
        ):
            informe[nombre] = cotejar(oficial, secundario, nombre, clave)
        est = tabla(oficial, "stops", "stop_id")
        ficha = tabla(oficial, "trips", "trip_id")[TREN]
        producto = tabla(oficial, "routes", "route_id")[ficha["route_id"]]
        fechas = calendario(
            list(filas(oficial, "calendar")), list(filas(oficial, "calendar_dates"))
        )
        llamadas = []
        permisos = Counter()
        for f in filas(oficial, "stop_times"):
            permisos[f["pickup_type"], f["drop_off_type"]] += 1
            if f["trip_id"] == TREN:
                llamadas.append(f)
        stops = paradas(llamadas, est)
        [i] = [i for i, v in enumerate(stops) if v[2] == "Pasaia"]
        if any(f["pickup_type"] != "0" or f["drop_off_type"] != "0" for f in llamadas):
            raise ValueError("Revisar permisos de embarque")
        info = {
            "viaje": TREN,
            "ruta": producto["route_short_name"],
            "fechas": sorted(map(str, fechas[ficha["service_id"]])),
            "paradas": len(stops),
            "origen": stops[0][2:],
            "destino": stops[-1][2:],
            "parada_en_altzola": [s[2:] for s in stops if s[2] == "Altzola-Elgoibar"],
            "desde_pasaia_con_subida_y_bajada": [r[1:] for r in stops[i:]],
        }
    with ZipFile(original("renfe_media")) as z:

        def registros(n):
            return csv.DictReader(
                s.rstrip() for s in io.TextIOWrapper(z.open(n + ".txt"), encoding="utf-8-sig")
            )

        renfe = json.loads((BASE / "fuentes.json").read_bytes())["renfe"]
        tablas = {n: hashlib.sha256(z.read(n)).hexdigest() for n in sorted(z.namelist())}
        if tablas != renfe["tablas"] or len(tablas) != 7:
            raise ValueError("El contenido de Moveuskadi difiere del de Renfe")
        productos = {r["route_id"]: r["route_short_name"] for r in registros("routes")}
        recuento = Counter(productos[r["route_id"]] for r in registros("trips"))
    return {
        "comparación_euskotren": informe,
        "permisos_de_subida_y_bajada": [[a, b, n] for (a, b), n in sorted(permisos.items())],
        "viaje_de_interés": info,
        "tablas_iguales_a_las_de_renfe": sorted(tablas),
        "viajes_de_renfe_por_marca_en_el_original": dict(sorted(recuento.items())),
    }


if __name__ == "__main__":
    print(json.dumps(contrastar(), ensure_ascii=False, indent=2))
