"""Contraste independiente de cuatro llegadas por L’Hospitalet con la cartografía V68."""

import csv
import gzip
import io
import json
from collections import defaultdict
from datetime import datetime, timedelta
from hashlib import sha256
from itertools import pairwise
from pathlib import Path
from zoneinfo import ZoneInfo

from shapely import Point

from red import ROOT, TO_GRID, features, project

BASE = Path(__file__).resolve().parent
ZONA = ZoneInfo("Europe/Madrid")
EJES = ("022000560", "022000570", "022400130", "022500010", "022760190", "022760200", "120500220")
EJE = "022760200"
ESPERADAS = {
    ("15032", "2026-12-16"): ("1503212026-12-15", 2),
    ("17050", "2026-12-19"): ("1705012026-12-18", 9),
    ("17056", "2026-12-19"): ("1705612026-12-18", 10),
    ("18096", "2026-12-19"): ("1809612026-12-18", 7),
}


def filas():
    control = json.loads((BASE / "fuentes.json").read_text())
    datos = gzip.decompress((BASE / "hospitalet-renfe_2026-12-21.csv.gz").read_bytes())
    if sha256(datos).hexdigest() != control["sha256_csv"]:
        raise ValueError("El extracto no coincide con la consulta")
    with io.BytesIO(datos) as crudo:
        next(crudo)
        for dia, ref in sorted(control["días"].items()):
            bloque = b"".join(next(crudo) for _ in range(ref["filas"]))
            if (
                sha256(bloque).hexdigest() != ref["sha256_filas"]
                or ref["url"] != "https://trenes.valfiguer.com/api/v1/historial/" + dia + ".csv.gz"
            ):
                raise ValueError("Comprobar el bloque del día " + dia)
        if crudo.read():
            raise ValueError("Quedan filas sin origen")
    return csv.DictReader(io.StringIO(datos.decode()))


def resumen(serie, cantidad):
    if len(serie) != cantidad or cantidad < 2:
        raise ValueError("Faltan posiciones o hay duplicados")
    for a, b in pairwise(serie):
        if not (0 < b[0] - a[0] <= 45 and b[1] > a[1]):
            raise ValueError("Secuencia temporal discontinua")
        if a[2] - b[2] <= 30:
            raise ValueError("No avanza hacia Sants")
    inicio, fin = serie[0], serie[-1]
    if inicio[2] - fin[2] < 100:
        raise ValueError("Recorrido insuficiente")
    return {
        "muestras": cantidad,
        "desde": datetime.fromtimestamp(inicio[0], ZONA).isoformat(),
        "hasta": datetime.fromtimestamp(fin[0], ZONA).isoformat(),
        "desplazamiento_m": round(inicio[2] - fin[2], 1),
        "máxima_distancia_eje_m": round(max(f[3] for f in serie), 3),
        "mínima_distancia_otro_eje_m": round(min(f[4] for f in serie), 3),
    }


def medir():
    red = features(json.loads((ROOT / "fuentes.json").read_text()), "tramos", "CODTRAMO")
    tramos = {k: project(red[k]) for k in EJES}
    tramo = tramos.pop(EJE)
    if (
        Point(tramo.coords[-1]).distance(tramos["022400130"]) > 0.1
        or Point(tramo.coords[0]).distance(tramos["022400130"]) < 3500
    ):
        raise ValueError("Comprobar el extremo de L’Hospitalet")
    aportes = defaultdict(list)
    for fila in filas():
        viaje = fila["trip_id"]
        if fila["source"] != "renfe_ld" or fila["train_id"] != "renfe_ld:" + viaje:
            raise ValueError("Identificador del tren incompatible")
        t = int(fila["received_at"])
        h = datetime.fromtimestamp(t, ZONA)
        clave = (viaje[:5], (h.date() - timedelta(days=h.hour < 3)).isoformat())
        if clave not in ESPERADAS or not fila["lon"] or not fila["lat"]:
            continue
        p = Point(*TO_GRID(float(fila["lon"]), float(fila["lat"])))
        d = p.distance(tramo)
        if d >= 1:
            continue
        alternativa = min(p.distance(otra) for otra in tramos.values())
        if alternativa <= 10:
            continue
        publicado = int(fila["reported_at"])
        if viaje != ESPERADAS[clave][0] or not 0 <= t - publicado <= 20:
            raise ValueError("Comprobar el viaje o el tiempo de recepción")
        aportes[clave].append((t, publicado, tramo.project(p), d, alternativa))
    return [
        {"número": n, "salida": f, "viaje": v, **resumen(aportes[n, f], cantidad)}
        for (n, f), (v, cantidad) in ESPERADAS.items()
    ]


if __name__ == "__main__":
    print(json.dumps(medir(), ensure_ascii=False, indent=2))
