"""Indicios históricos del paso por la curva durante octubre de 2026."""

import gzip
import json

from shapely import Point, STRtree

from barrido import samples
from horarios import ROOT
from red import TO_GRID, checked_path, features, project

ARCHIVE = ROOT / "originales/posiciones-perales"
NUMBERS = {"03932", "03933", "03940", "03941", "03942", "03943", "03990", "03991"}


def interior():
    sources = json.loads((ROOT / "fuentes.json").read_bytes())
    sections = features(sources, "tramos", "CODTRAMO")
    branch = project(sections.pop("120680010"))
    rest = STRtree([project(f) for f in sections.values()])
    records = json.loads((ARCHIVE / "fuentes.json").read_bytes())
    for name, data in sorted(records.items()):
        with gzip.open(checked_path(records, name, ARCHIVE)) as f:
            for (stamp, num, start, end), coords in samples(json.load(f), data["fecha_utc"]):
                if num not in NUMBERS:
                    continue
                point = Point(TO_GRID(*coords))
                if point.distance(branch) >= 1:
                    continue
                other = point.distance(rest.geometries[rest.nearest(point)])
                if other <= 10:
                    continue
                yield (
                    stamp.isoformat(),
                    num,
                    start,
                    end,
                    round(branch.project(point)),
                    round(point.distance(branch), 2),
                    round(other, 2),
                )


if __name__ == "__main__":
    print("fecha_madrid", "número", "origen", "destino", "avance_m", "al_eje_m", "otro_m", sep="\t")
    for row in interior():
        print(*row, sep="\t")
