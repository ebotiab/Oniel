"""Comparación con el horario de SNCF del 18 de diciembre, incluidos ambos sentidos."""

import hashlib
import json
from datetime import date
from pathlib import Path

from ediciones_sncf import compare, expand

HERE = Path(__file__).resolve().parent
BASE = HERE.parents[1] / "originales" / "sncf_2026-12-18.zip"
UPDATE = HERE / "recorte.zip"


def check():
    meta = json.loads((HERE / "seleccion.json").read_bytes())
    for path, digest in (
        (BASE, "d58b5b4ccf1f0b36f9a4745c13b7e26c998eb3fa0ca82cbabeb703a12143fff3"),
        (UPDATE, meta["extracto"]),
    ):
        if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
            raise ValueError(f"Ha cambiado {path.name}")
    original, old_stops = expand(BASE)
    current, new_stops = expand(UPDATE)
    report = compare(original, current)
    if (
        old_stops != new_stops
        or report["altas"]
        or report["bajas"] != {"2026-12-18": 17, "2026-12-19": 19}
    ):
        raise ValueError("Revisar paradas, altas o bajas")
    changed = {k for k in current if original[k] != current[k]}
    key = date(2027, 5, 16), "9715"
    if changed != {key} or original[key][:2] != current[key][:2]:
        raise ValueError("Revisar los cambios de servicio")
    edits = [(a, b) for a, b in zip(original[key][2], current[key][2], strict=True) if a != b]
    [(before, after)] = edits
    if (
        before.stop != "StopPoint:OCETGV INOUI-87781005"
        or before.stop != after.stop
        or (before.arrival, before.departure, after.arrival, after.departure)
        != (68820, 69000, 68760, 68940)
        or before.boarding != after.boarding
        or before.alighting != after.alighting
    ):
        raise ValueError("El cambio ya no se limita a Béziers")
    return {**report, "circulaciones_en_periodo_común": len(current), "cambios_en_España": 0}


if __name__ == "__main__":
    print(json.dumps(check(), ensure_ascii=False, indent=2))
