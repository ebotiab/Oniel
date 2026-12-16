"""Contraste de las referencias con la copia descargada de producción.

Ninguna de las entradas de Oniel se emplea para construir los ejes esperados.
"""

from __future__ import annotations

import hashlib
import itertools
import json
import re
import subprocess
from collections import defaultdict
from pathlib import Path

import numpy as np
import shapely
from shapely import LineString, STRtree

from ejes import read_table
from horarios import ROOT
from red import project


def verify_release(path):
    archived = path.is_file()
    report = json.loads((path if archived else path / "acta.json").read_text())
    if (
        not re.fullmatch(r"[a-f0-9]{40}", report["commit"])
        or report["base"] != "https://oniel.vercel.app/data/"
    ):
        raise ValueError("Acta sin publicación identificable")
    manifest = {}
    for entry in report["ficheros"]:
        name = entry["ruta"]
        file = Path(name)
        if file.is_absolute() or ".." in file.parts or name in manifest:
            raise ValueError(f"Ruta de producción inválida o duplicada {name}")
        content = (
            subprocess.check_output(
                ["git", "show", f"{report['commit']}:frontend/public/data/{name}"], cwd=ROOT
            )
            if archived
            else (path / file).read_bytes()
        )
        if not entry["coincide"] or hashlib.sha256(content).hexdigest() != entry["sha256"]:
            raise ValueError(f"Fichero distinto al publicado {name}")
        manifest[name] = json.loads(content)
    ids = [line["id"] for line in manifest["index.json"]["lines"]]
    expected = {
        "coverage.json",
        "index.json",
        "alternatives.json",
        *(f"lines/{i}.json" for i in ids),
    }
    if not expected.issubset(manifest) or len(set(ids)) != len(ids):
        raise ValueError("Instantánea incompleta o con líneas repetidas")
    return report["commit"], manifest


def local_snapshot(data):
    """Prueba de una instantánea aún sin acta. Nunca le atribuye un SHA publicado."""

    def read(name):
        return json.loads((data / name).read_bytes())

    index = read("index.json")
    docs = {"index.json": index}
    for key in ["coverage.json", "alternatives.json"]:
        docs[key] = read(key)
    for line in index["lines"]:
        key = line["id"]
        if not re.fullmatch(r"[a-z0-9-]+", key) or f"lines/{key}.json" in docs:
            raise ValueError(f"Identificador repetido o inválido {key}")
        name = f"lines/{key}.json"
        docs[name] = read(name)
        if docs[name]["line"]["id"] != key:
            raise ValueError(f"Ficha ajena a la línea {key}")
    return docs


def matches(base=ROOT):
    result = {}
    for row in read_table("correspondencias", base):
        key = row["eje"]
        if key in result:
            raise ValueError(f"Correspondencia repetida de {key}")
        ids = row["línea_oniel"].split()
        if (
            not ids
            or len(ids) != len(set(ids))
            or any(not re.fullmatch(r"[a-z0-9-]+", line) for line in ids)
        ):
            raise ValueError(f"Referencia de línea vacía, repetida o inválida para el eje {key}")
        result[key] = ids
    return result


def segment_lines(data):
    segments = {s["seq"]: s for s in data["segments"]}
    if len(segments) != len(data["segments"]):
        raise ValueError("Secuencia de tramo duplicada")
    pieces = {}
    for f in data["segment_features"]["features"]:
        props = f["properties"]
        entry = segments[props["seq"]]
        key = entry["id"]
        if key in pieces or any(
            props[c] != entry[c] for c in ("from_node_id", "to_node_id", "line_id")
        ):
            raise ValueError(f"Tramo duplicado o con extremos inconsistentes {key}")
        pieces[key] = project(f)
    if len(pieces) != len(segments):
        raise ValueError(f"Falta la geometría de algún tramo de {data['line']['id']}")
    return pieces


def continuity(data):
    pieces = segment_lines(data)
    segments = sorted(data["segments"], key=lambda s: s["seq"])
    errors = []
    for a, b in itertools.pairwise(segments):
        if a["to_node_id"] != b["from_node_id"] or b["seq"] != a["seq"] + 1:
            errors.append(("secuencia", a["id"], b["id"]))
        else:
            last = shapely.Point(pieces[a["id"]].coords[-1])
            first = shapely.Point(pieces[b["id"]].coords[0])
            if last.distance(first) > 2:
                errors.append(
                    ("salto de la polilínea", a["id"], b["id"], round(last.distance(first), 1))
                )
    return errors


class LineGeometry:
    """Índice espacial de piezas cortas del trazado completo, sin simplificar."""

    def __init__(self, data, only=None):
        lines = []
        keys = []
        for line in data:
            for key, geometry in segment_lines(line).items():
                if only is not None and key != only:
                    continue
                if geometry.geom_type != "LineString":
                    raise ValueError(f"Geometría inesperada de {key}")
                pts = list(geometry.coords)
                for i in range(0, len(pts) - 1, 12):
                    lines.append(LineString(pts[i : i + 13]))
                    keys.append(key)
        self.index = STRtree(lines)
        self.keys = np.array(keys)

    def distances(self, geometry, centres):
        points = shapely.line_interpolate_point(geometry, centres, normalized=True)
        pair, distances = self.index.query_nearest(points, return_distance=True, all_matches=False)
        if len(pair[0]) != len(points) or len(set(pair[0])) != len(points):
            raise ValueError("Celdas sin referencia única")
        order = np.argsort(pair[0])
        return distances[order], self.keys[pair[1][order]]


def intervals(geometry, length, line, tolerance=40):
    """Tramos completos de hasta 25 m cuyo eje queda dentro del margen.

    La distancia del punto medio más la mitad de la longitud geométrica acota
    la distancia de cualquier punto de la celda al trazado. Los metros se
    calculan en la referencia del gestor y los huecos no se interpolan.
    """
    if geometry is None or line is None:
        return [], [], None
    n = max(1, int(np.ceil(geometry.length / 25)))
    distances, keys = line.distances(geometry, (np.arange(n) + 0.5) / n)
    radius = geometry.length / (2 * n)
    within = (distances + radius) <= tolerance
    identifiers = set(keys[within].tolist())
    deviation = float(distances.max())
    # Una celda ambigua puede estar íntegramente dentro del margen o
    # contener un hueco. Se comprueba cada parte sin relajar la cota.
    uncertain = np.flatnonzero(~within & (distances - radius <= tolerance))
    if len(uncertain):
        parts = 32
        indexes = (uncertain[:, None] * parts + np.arange(parts)).ravel()
        n *= parts
        distances, keys = line.distances(geometry, (indexes + 0.5) / n)
        deviation = max(deviation, float(distances.max()))
        accepted = (distances + radius / parts) <= tolerance
        identifiers.update(keys[accepted].tolist())
        within = np.repeat(within, parts)
        within[indexes] = accepted
    bounds = np.flatnonzero(np.diff(np.r_[False, within, False])).tolist()
    spans = []
    for a, b in zip(bounds[::2], bounds[1::2], strict=True):
        # Solo metros completos, con redondeo hacia el interior.
        start, end = (a * length + n - 1) // n, b * length // n
        if start < end:
            spans.append((start, end))
    return spans, sorted(identifiers) if spans else [], round(deviation, 1)


def total(spans):
    """Unión de intervalos en metros de la referencia. Ignora el sentido de marcha."""
    by_key = defaultdict(list)
    for key, start, end in spans:
        if start < 0 or end <= start:
            raise ValueError(f"Intervalo no válido en {key}")
        by_key[key].append((start, end))
    result = 0
    for intervals in by_key.values():
        covered = 0
        for start, end in sorted(intervals):
            result += max(0, end - max(covered, start))
            covered = max(end, covered)
    return result


def contrast(axes, manifest, links, identified=None):
    pinned = identified or {}
    unknown = set(links) - set(axes)
    if unknown:
        raise ValueError(f"Correspondencias sin eje {sorted(unknown)}")
    output = []
    for key, axis in axes.items():
        # La primera captura puede ser anterior a la publicación de una ficha.
        # Una correspondencia sin documento no aporta ningún metro a esa captura.
        lines = [line for line in links.get(key, []) if f"lines/{line}.json" in manifest]
        geo = LineGeometry([manifest[f"lines/{line}.json"] for line in lines]) if lines else None
        for step in axis.steps:
            part = step.part
            local = geo
            reference = pinned.get(part.section.key)
            if reference:
                # Dos ejes muy cercanos no pueden compartir el mejor ajuste.
                # La comprobación de la 500 solo admite la ficha de la 500.
                name = reference["tramo"].split(":")[0]
                local = (
                    LineGeometry([manifest[f"lines/{name}.json"]], reference["tramo"])
                    if name in lines
                    else None
                )
            spans, ids, max_d = intervals(part.geometry, part.length, local)
            ranges = [(part.section.key, part.start + a, part.start + b) for a, b in spans]
            output.append(
                dict(
                    eje=key,
                    sección=part.section.key,
                    origen=step.origin,
                    destino=step.destination,
                    desde=part.start,
                    hasta=part.end,
                    metros=part.length,
                    medidos=total(ranges),
                    intervalos=ranges,
                    desvío_m=max_d,
                    referencias=ids,
                    identificación=reference if reference and reference["tramo"] in ids else None,
                )
            )
    return output
