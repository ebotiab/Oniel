"""Tramificación común de Adif en GeoJSON. Los códigos conservan sus ceros iniciales."""

from __future__ import annotations

import gzip
import json
from dataclasses import dataclass
from functools import lru_cache
from itertools import pairwise
from pathlib import Path
from typing import Any

from oniel.geo import Coord, Polyline, haversine_km

# Tolerancia cartográfica en una dependencia compartida. Los saltos mayores exigen
# comprobar el acceso y documentarlo con una parte independiente.
MAX_OFFSET_M = 50.0


@dataclass(frozen=True)
class _Section:
    key: str
    ends: frozenset[str]
    coords: tuple[Coord, ...]


@lru_cache(maxsize=1)
def _features(path: Path, version: tuple[int, int]) -> dict[str, dict[str, Any]]:
    """Una lectura por edición aunque se construyan varias líneas con el mismo original."""
    with (
        gzip.open(path, "rt", encoding="utf-8")
        if path.suffix == ".gz"
        else path.open(encoding="utf-8") as src
    ):
        data = json.load(src)
    if data.get("type") != "FeatureCollection" or not data.get("features"):
        raise ValueError(f"{path.name}: se esperaba una colección de tramos de Adif")
    result = {}
    for entry in data["features"]:
        key = entry["properties"].get("CODTRAMO")
        if not isinstance(key, str) or not key or key in result:
            raise ValueError(f"{path.name}: código de tramo ausente o repetido {key}")
        result[key] = entry
    return result


def release_sections() -> None:
    """Libera el GeoJSON completo una vez construidas las líneas de la red."""
    _features.cache_clear()


def _section(data: dict[str, dict[str, Any]], key: str) -> _Section:
    if key not in data:
        raise ValueError(f"El original de Adif no contiene el tramo {key}")
    props = data[key]["properties"]
    geom = data[key].get("geometry") or {}
    if props.get("COD_ESTADO") != "EX" or props.get("FISICO") != "1":
        raise ValueError(f"El tramo {key} no figura como físico en servicio")
    ends = frozenset((props.get("DEPORIGEN"), props.get("DEPDESTINO")))
    if len(ends) != 2 or not all(isinstance(s, str) and s.strip() for s in ends):
        raise ValueError(f"Dependencias incorrectas en el tramo {key}")
    points = geom.get("coordinates") or []
    if geom.get("type") != "LineString" or len(points) < 2:
        raise ValueError(f"Geometría incorrecta en el tramo {key}")
    coords: list[Coord] = []
    for p in points:
        if (
            not isinstance(p, list)
            or len(p) != 2
            or not all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in p)
            or not (-180 <= p[0] <= 180 and -90 <= p[1] <= 90)
        ):
            raise ValueError(f"Coordenada incorrecta en el tramo {key}")
        # Siete tramos de la edición V68 repiten vértices consecutivos sin
        # cambiar de punto. Omitir solo esos duplicados evita tramos de 0 m.
        if not coords or coords[-1] != (p[0], p[1]):
            coords.append((p[0], p[1]))
    if coords[0] == coords[-1]:
        raise ValueError(f"Extremos coincidentes en el tramo {key}")
    return _Section(key, ends, tuple(coords))


def trace_sections(
    path: Path, keys: list[str], start: Coord, end: Coord, *, trim: bool
) -> list[Polyline]:
    """La dependencia del enlace y los dos extremos geográficos deben concordar.

    No se presupone que los vértices del GeoJSON vengan en el sentido de los PK.
    Cada tramo se entrega por separado para registrar los empalmes en el modelo lineal.
    """
    info = path.stat()
    data = _features(path, (info.st_mtime_ns, info.st_size))
    sections = [_section(data, key) for key in keys]
    backwards: dict[str, bool] = {}
    if len(sections) == 1:
        line = Polyline(list(sections[0].coords))
        backwards[keys[0]] = line.project(start).km > line.project(end).km
    previous = None
    for a, b in pairwise(sections):
        shared = a.ends & b.ends
        if len(shared) != 1 or previous in shared:
            raise ValueError(f"Dependencias discontinuas entre {a.key} y {b.key}")
        previous = next(iter(shared))
        # De las cuatro combinaciones solo vale la que junta el final con el principio.
        gap, i, j = min(
            (haversine_km(a.coords[i], b.coords[j]) * 1000, i, j) for i in (-1, 0) for j in (0, -1)
        )
        if a.key in backwards and backwards[a.key] != (i == 0):
            raise ValueError(f"El enlace entra y sale por el mismo extremo de {a.key}")
        if gap > MAX_OFFSET_M:
            raise ValueError(f"Empalme discontinuo entre {a.key} y {b.key} ({gap:.1f} m)")
        backwards[a.key] = i == 0
        backwards[b.key] = j == -1
    lines = [
        Polyline(list(reversed(s.coords)) if backwards[s.key] else list(s.coords)) for s in sections
    ]
    first, last = lines[0], lines[-1]
    if trim:
        x, y = first.project(start), last.project(end)
        if max(x.offset_m, y.offset_m) > MAX_OFFSET_M:
            raise ValueError("El recorte no cae sobre los tramos extremos de Adif")
        if x.km >= first.length_km or y.km <= 0 or (len(lines) == 1 and x.km >= y.km):
            raise ValueError("El recorte deja un tramo de Adif vacío")
        if len(lines) == 1:
            return [Polyline(first.slice(x.km, y.km))]
        lines[0] = Polyline(first.slice(x.km, first.length_km))
        lines[-1] = Polyline(last.slice(0, y.km))
    elif (
        max(haversine_km(start, first.coords[0]), haversine_km(end, last.coords[-1])) * 1000
        > MAX_OFFSET_M
    ):
        raise ValueError("Los extremos del trazado no coinciden con los tramos de Adif")
    return lines
