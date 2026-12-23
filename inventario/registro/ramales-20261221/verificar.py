"""Cruza posiciones de Renfe con los cuatro grupos de alternativas de Adif y OSM."""

import csv
import gzip
import hashlib
import io
import json
from collections import Counter, defaultdict
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from extraer import ARCHIVO, CABECERA, DIAS
from shapely import Point, STRtree

from ejes import read_table
from red import TO_GRID, Network

BASE = Path(__file__).resolve().parent
MADRID = ZoneInfo("Europe/Madrid")
CLAVES = {
    "Moreda": ("044140010", "044160010", "044100040"),
    "Maravillas": ("044200010",),
    "Villallana": ("061300170", "130-VILLALLANA-I"),
    "Padrún": ("061320010", "061320020", "061300190"),
}


def filas(base, fichero="posiciones_2026-12-21.csv.gz"):
    datos = json.loads((base / "fuentes.json").read_bytes())
    original = gzip.decompress((base / fichero).read_bytes())
    if hashlib.sha256(original).hexdigest() != datos["sha256_csv"]:
        raise ValueError("Ha cambiado el extracto de posiciones")
    f = io.BytesIO(original)
    if next(f).rstrip() != CABECERA or list(datos["días"]) != DIAS:
        raise ValueError("Edición o cabecera distinta")
    for dia, r in datos["días"].items():
        trozo = b"".join(next(f) for _ in range(r["filas"]))
        if (
            r["url"] != ARCHIVO.format(date.fromisoformat(dia))
            or hashlib.sha256(trozo).hexdigest() != r["sha256_filas"]
        ):
            raise ValueError("El original de " + dia + " no coincide")
        for t in csv.DictReader(io.StringIO((CABECERA + b"\n" + trozo).decode("utf8"))):
            if t["source"] != "renfe_ld":
                raise ValueError("Servicio no previsto")
            x, y = float(t["lon"]), float(t["lat"])
            (zona,) = [
                k for k, (a, b, c, d) in datos["ventanas"].items() if a <= x <= c and b <= y <= d
            ]
            instante = datetime.fromtimestamp(int(t["reported_at"]), MADRID)
            yield zona, instante, t["trip_id"][:5], x, y
    if f.read():
        raise ValueError("Sobran posiciones")


def cerca(pt, red, arbol):
    # Toda la red del catálogo. No basta con ganar por proximidad entre dos
    # variantes si al lado hay una tercera rama igual de próxima.
    vias = [red[int(i)] for i in arbol.query(pt.buffer(200))]
    distancias = sorted((p.path.distance(pt), p.key, p.path.project(pt)) for p in vias)
    if not distancias or distancias[0][0] > 10 or (len(distancias) > 1 and distancias[1][0] <= 80):
        return None
    d, clave, pk = distancias[0]
    if clave == "061300170" and not 3680 < pk < 6910:
        return None
    return clave, round(pk, 1), round(d, 2)


def evaluar(base=BASE, fichero="posiciones_2026-12-21.csv.gz"):
    modelo = Network.read({k for v in read_table("ejes") for k in v["secuencia"].split()[::2]})
    red = [s for s in modelo.sections.values() if s.path is not None]
    arbol = STRtree([p.path for p in red])
    anteriores = {}
    total = Counter()
    for sitio, fecha, n, x, y in filas(base, fichero):
        total[sitio] += 1
        k = sitio, fecha.date().isoformat(), n, x, y
        anteriores[k] = min(fecha, anteriores.get(k, fecha))
    grupos = defaultdict(list)
    for (sitio, d, n, x, y), tiempo in anteriores.items():
        hallado = cerca(Point(*TO_GRID(x, y)), red, arbol)
        if hallado and hallado[0] in CLAVES[sitio]:
            grupos[sitio, d, n].append((tiempo.isoformat(), *hallado))
    registros = []
    for (sitio, d, n), lista in sorted(grupos.items()):
        lista.sort()
        tramos = [x[1] for x in lista]
        if sitio == "Padrún":
            a, b, c = CLAVES[sitio]
            if c in tramos and (a in tramos or b in tramos):
                estado = "contradictorio"
            elif a in tramos and b in tramos:
                if max(t[0] for t in lista if t[1] == a) < min(t[0] for t in lista if t[1] == b):
                    estado = "132 hacia Ablaña"
                elif max(t[0] for t in lista if t[1] == b) < min(t[0] for t in lista if t[1] == a):
                    estado = "132 hacia Oviedo"
                else:
                    estado = "orden ambiguo"
            elif c in tramos:
                estado = "130"
            else:
                estado = "solo una sección"
        else:
            estado = tramos[0] if len(set(tramos)) == 1 else "revisar"
        registros.append(dict(lugar=sitio, fecha=d, numero=n, resultado=estado, puntos=lista))
    cuentas = Counter(t[1] for fila in registros for t in fila["puntos"])
    return dict(
        filas=dict(total),
        posiciones={k: cuentas[k] for zona in CLAVES.values() for k in zona},
        circulaciones=registros,
    )


if __name__ == "__main__":
    print(json.dumps(evaluar(), indent=2, ensure_ascii=False))
