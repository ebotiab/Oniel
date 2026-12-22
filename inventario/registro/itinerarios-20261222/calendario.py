"""Servicios de Canfranc y trenes sin parada en Sevilla o en Montijo."""

import importlib
import sys
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]


def comprobar():
    sys.path.insert(0, str(RAIZ))
    try:
        h = importlib.import_module("horarios")
        datos = h.combine(dict(h.inputs())["renfe"][0], Counter())
    finally:
        sys.path.pop(0)
    grupos = defaultdict(set)
    for t in datos:
        seq = t.sequence
        if t.number in {"02384", "02375", "02494", "17031"} or {
            "74217",
            "74201",
            "74213",
        }.intersection(seq):
            k = t.number, seq[0], seq[-1], "74200" in seq, "51003" in seq
            grupos[k].update(d for d in t.dates if date(2026, 12, 15) <= d <= date(2027, 1, 24))
    casos = {k: len(v) for k, v in grupos.items() if v}
    if casos != {
        ("02375", "43019", "60000", False, True): 40,
        ("02384", "60000", "43019", False, False): 38,
        ("02494", "60000", "43019", False, True): 40,
        ("17031", "37606", "35400", False, False): 26,
        ("15640", "04040", "74217", True, False): 28,
        ("15642", "04040", "74217", True, False): 39,
        ("15645", "74217", "04040", True, False): 26,
        ("15648", "04040", "74217", True, False): 14,
        ("15653", "74217", "04040", True, False): 41,
        ("15655", "74217", "04040", True, False): 14,
    }:
        raise ValueError(f"Revisar el periodo de los trenes seleccionados: {casos}")
    print(
        "Zaragoza a Canfranc y vuelta, con parada en Huesca",
        sum(n for k, n in casos.items() if k[3]),
    )


if __name__ == "__main__":
    comprobar()
