"""Cruzar las posiciones de Renfe con la V68 y las secuencias de paso consultadas."""

import hashlib
import json
import zipfile
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from posiciones import TO_GRID, Point, STRtree
from red import Network

BASE = Path(__file__).parent
MADRID = ZoneInfo("Europe/Madrid")
RAMAL = "027020010"


def check():
    red = Network.read(set())
    tramos = [s for s in red.sections.values() if s.path is not None]
    tree = STRtree([s.path for s in tramos])
    ramal = red.sections[RAMAL]
    assert (ramal.origin, ramal.destination) == ("70706", "81209")
    datos = json.loads((BASE / "secuencias.json").read_text())
    via = ["B4015", "70715", "A7070", "70706", "81209"]
    alvia = ["37805", "B5101", "B5102", "B5119", "51003"]
    assert datos["secuencias"] == [via, via[::-1], alvia, alvia[::-1]]
    assert len(datos["respuestas"]) == 184
    assert not datos["sin_lectura"]
    assert "02384" not in datos["huelva"]
    visitas = Counter()
    for item in datos["respuestas"]:
        assert len(item["sha256"]) == 64 and item["consulta"].startswith("2026-12-20")
        for numero, sentido in item["coincidencias"]:
            assert numero != "02384" and sentido in range(4)
            visitas[numero, sentido] += 1
    origen = json.loads((BASE / "fuentes.json").read_text())
    m = defaultdict(list)
    sevilla = []
    with zipfile.ZipFile(BASE / "posiciones.zip") as archivos:
        assert len(origen["respuestas"]) == len(archivos.namelist()) == 81
        for item in origen["respuestas"]:
            raw = archivos.read(item["archivo"])
            assert hashlib.sha256(raw).hexdigest() == item["sha256"]
            feed = json.loads(raw)
            for trip, hora in item["observaciones"]:
                numero = trip[:5]
                fila = [
                    e["vehicle"]
                    for e in feed["entity"]
                    if e["id"] == "VP_" + numero and e["vehicle"]["trip"]["tripId"] == trip
                ]
                assert len(fila) == 1
                v = fila[0]
                stamp = v.get("timestamp") or feed["header"]["timestamp"]
                assert datetime.fromtimestamp(int(stamp), MADRID).isoformat() == hora
                p = v["position"]
                xy = Point(*TO_GRID(p["longitude"], p["latitude"]))
                cerca = tree.query(xy, predicate="dwithin", distance=10)
                assert len(cerca) == 1
                tramo = tramos[cerca[0]]
                assert xy.distance(tramo.path) < 1
                if numero == "02494":
                    sevilla.append([hora, tramo.key])
                else:
                    assert tramo.key == RAMAL
                    m[numero].append((hora, round(tramo.path.project(xy))))
    assert {n for n, s in visitas if s < 2} == m.keys()
    assert [t for _, t in sorted(sevilla)] == ["044420010", "044540010", "044420010"]
    assert visitas["02494", 2] > 0 and visitas["02375", 3] > 0
    cuadro = {}
    for numero, puntos in sorted(m.items()):
        puntos.sort()
        assert len(puntos) == len(set(puntos))
        a, b = puntos[0][1], puntos[-1][1]
        sentido = int(a > b)
        assert (
            abs(b - a) > 1000 and visitas[numero, sentido] > 0 and not visitas[numero, 1 - sentido]
        )
        cuadro[numero] = dict(
            observaciones=len(puntos),
            inicio=puntos[0],
            fin=puntos[-1],
            destino=datos["secuencias"][sentido][-1],
            consultas=visitas[numero, sentido],
        )
    assert len(cuadro) == 7 and sum(map(len, m.values())) == 87
    return {
        "pasos_702": cuadro,
        "observaciones_02494": sorted(sevilla),
        "consultas_02494": visitas["02494", 2],
        "consultas_02375": visitas["02375", 3],
    }


if __name__ == "__main__":
    print(json.dumps(check(), indent=2, ensure_ascii=False))
