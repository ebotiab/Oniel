"""Eje proporcionado por una fuente cartográfica, recortado a la parte declarada."""

from __future__ import annotations

from itertools import pairwise
from pathlib import Path
from typing import Annotated, Literal

from pydantic import BaseModel, Field

from oniel.geo import Coord, Polyline


class _Axis(BaseModel):
    type: Literal["LineString"]
    coordinates: list[
        tuple[
            Annotated[float, Field(ge=-180, le=180, strict=True)],
            Annotated[float, Field(ge=-90, le=90, strict=True)],
        ]
    ] = Field(min_length=2)


class _Feature(BaseModel):
    type: Literal["Feature"]
    id: str
    geometry: _Axis


def read_axis(path: Path, identifier: str, start: Coord, end: Coord) -> Polyline:
    """Lee un único eje en WGS84. La ficha fija el identificador, los extremos y el sentido."""
    feature = _Feature.model_validate_json(path.read_bytes())
    if feature.id != identifier:
        raise ValueError(f"{path.name}: se esperaba la entidad {identifier}")
    points = feature.geometry.coordinates
    if points[0] != start or points[-1] != end or start == end:
        raise ValueError(f"{identifier}: extremos del eje GeoJSON distintos de los declarados")
    if any(a == b for a, b in pairwise(points)):
        raise ValueError(f"{identifier}: puntos consecutivos repetidos")
    return Polyline(points)
