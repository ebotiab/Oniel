"""Los extremos y el orden del eje de una fuente no se corrigen por proximidad."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from oniel.network.geojson import read_axis
from oniel.network.spec import GeometryPart

A = (2.0, 41.0)
B = (2.2, 42.0)


def test_comprueba_la_entidad_los_extremos_y_el_sentido(tmp_path: Path) -> None:
    path = tmp_path / "eje.geojson"
    path.write_text(
        json.dumps(
            {
                "type": "Feature",
                "id": "abc",
                "geometry": {"type": "LineString", "coordinates": [A, B]},
            }
        )
    )
    line = read_axis(path, "abc", A, B)
    assert line.coords == [A, B]
    with pytest.raises(ValueError, match="entidad"):
        read_axis(path, "otra", A, B)
    with pytest.raises(ValueError, match="extremos"):
        read_axis(path, "abc", B, A)
    with pytest.raises(ValueError, match="extremos"):
        read_axis(path, "abc", A, (2.21, 42.0))


@pytest.mark.parametrize(
    "puntos", [[], [A], [A, [12, 94], B], [A, [181, 41], B], [A, A, B], [A, ["2", 41], B]]
)
def test_coordenadas_incorrectas(tmp_path: Path, puntos: list[object]) -> None:
    path = tmp_path / "eje.geojson"
    path.write_text(
        json.dumps(
            {
                "type": "Feature",
                "id": "abc",
                "geometry": {"type": "LineString", "coordinates": puntos},
            }
        )
    )
    with pytest.raises(ValueError):
        read_axis(path, "abc", A, B)


def test_el_eje_no_se_puede_mezclar_con_otro_origen_o_recortar() -> None:
    part = {"file": "eje.geojson", "source_id": "rtt", "geojson_id": "abc", "from": A, "to": B}
    assert GeometryPart.model_validate(part).geojson_id == "abc"
    for extra in ({"relation_id": 2}, {"way_ref": "abc"}, {"trim": True}):
        with pytest.raises(ValueError):
            GeometryPart.model_validate(part | extra)
