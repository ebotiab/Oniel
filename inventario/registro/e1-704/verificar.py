"""Reproducir la identificación de los cortos con el GTFS completo del operador."""

import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path
from zipfile import ZipFile

from contraste_euskotren import filas as leer_filas
from contraste_euskotren import paradas as paradas_de
from contraste_euskotren import tabla
from contraste_fgv import calendario, exigir

CARPETA = Path(__file__).parent
ORIGINAL = CARPETA / "eusko_2026-12-21_0003.zip"
ANTERIOR = CARPETA.parents[1] / "originales/euskotren_2026-12-20_1703.zip"
INICIO = ("Durango", "Elgoibar", "06:09:00")
REGRESO = ("Elgoibar", "Durango", "07:19:00")
NOCHE = ("Eibar", "Durango", "20:41:00")
HABITUAL = ("Eibar", "Matiko-Bilbao", "20:41:00")


def leer(p, sha):
    exigir(hashlib.sha256(p.read_bytes()).hexdigest() == sha, "Ha cambiado la edición")
    with ZipFile(p) as z:
        (meta,) = leer_filas(z, "feed_info")
        exigir(meta["feed_version"] == "20261219043158", "Revisar la edición")
        vias = tabla(z, "routes", "route_id")
        empresa = tabla(z, "agency", "agency_id")
        etiquetas = [
            k
            for k, v in vias.items()
            if v["route_type"] == "2"
            and v["route_short_name"] == "E1"
            and empresa[v["agency_id"]]["agency_name"] == "Euskotren Trena"
        ]
        (e1,) = etiquetas
        dias = calendario(list(leer_filas(z, "calendar")), list(leer_filas(z, "calendar_dates")))
        estaciones = tabla(z, "stops", "stop_id")
        trenes = {k: v for k, v in tabla(z, "trips", "trip_id").items() if v["route_id"] == e1}
        secuencias = defaultdict(list)
        for t in leer_filas(z, "stop_times"):
            if t["trip_id"] in trenes:
                secuencias[t["trip_id"]].append(t)
    for k, v in trenes.items():
        p = paradas_de(secuencias[k], estaciones)
        cuatro = tuple((s[2], s[3], s[4]) for s in p)
        exigir(bool(dias[v["service_id"]]), "Faltan fechas")
        for dia in dias[v["service_id"]]:
            yield (k, dia.isoformat()), cuatro


def verificar():
    fuentes = json.loads((CARPETA.parent / "euskotren-375/fuentes.json").read_text())
    fuente = fuentes["transitous19"]["sha256"]
    todos = dict(leer(ORIGINAL, fuente))
    previos = dict(
        leer(ANTERIOR, "9dfa67e18261f0841daa152c05e4417c04a1fc70dbe07a21a18f5c0ce8564b02")
    )
    exigir(
        len(previos) == 971 and previos.items() <= todos.items(),
        "Hay diferencias en los horarios previos",
    )
    seleccionados = defaultdict(list)
    for k, paradas in todos.items():
        clave = paradas[0][0], paradas[-1][0], paradas[0][2]
        if clave in (INICIO, REGRESO, NOCHE, HABITUAL):
            exigir((k in previos) == (clave == HABITUAL), "Revisar el extracto previo")
            seleccionados[clave].append((k, paradas))
    exigir(
        Counter({k: len(v) for k, v in seleccionados.items()})
        == Counter({INICIO: 8, REGRESO: 6, NOCHE: 2, HABITUAL: 6}),
        "Oferta diferente",
    )
    salida = []
    for clave, filas in sorted(seleccionados.items()):
        (horas,) = {h for k, h in filas}
        fechas = sorted(k[1] for k, h in filas)
        exigir(len(set(fechas)) == len(fechas), "Salida duplicada")
        salida.append(
            {
                "origen": clave[0],
                "destino": clave[1],
                "fechas": fechas,
                "viajes": sorted({k[0] for k, h in filas}),
                "paradas_llegadas_salidas": horas,
            }
        )
    exigir(
        len({p[:11] for q in (NOCHE, HABITUAL) for _, p in seleccionados[q]}) == 1,
        "Los trenes de Eibar no coinciden",
    )
    exigir(
        {k[1] for k, _ in seleccionados[NOCHE]} == {"2026-12-24", "2026-12-31"}, "Fechas distintas"
    )
    ida = tuple(s[0] for s in seleccionados[INICIO][0][1])
    exigir(
        len(ida) == 13 and ida[::-1] == tuple(s[0] for s in seleccionados[REGRESO][0][1]),
        "Trayectos distintos",
    )
    exigir(
        ida[10::-1] == tuple(s[0] for s in seleccionados[NOCHE][0][1]), "Trayecto corto distinto"
    )
    nuevas = {k for q in (INICIO, REGRESO, NOCHE) for k, p in seleccionados[q]}
    exigir(len(nuevas) == 16 and len({k[0] for k in nuevas}) == 8, "Revisar los días añadidos")
    return {
        "original": fuente,
        "edicion": "20261219043158",
        "previos": len(previos),
        "nuevos": len(nuevas),
        "relaciones": salida,
    }


if __name__ == "__main__":
    print(json.dumps(verificar(), ensure_ascii=False, indent=2))
