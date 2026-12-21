"""La referencia a tramos del gestor no depende del orden de las entidades y los vértices."""

from __future__ import annotations

import gzip
import json
from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest
from conftest import DATA_DIR

from oniel.network.adif import release_sections, trace_sections
from oniel.network.build import build_line_geometry
from oniel.network.spec import GeometryPart, GeometrySource, load_network_spec


def feature(code: str, a: str, b: str, start: float, end: float) -> dict[str, Any]:
    return {
        "type": "Feature",
        "properties": {
            "CODTRAMO": code,
            "DEPORIGEN": a,
            "DEPDESTINO": b,
            "COD_ESTADO": "EX",
            "FISICO": "1",
        },
        "geometry": {"type": "LineString", "coordinates": [[start, 40], [end, 40]]},
    }


def original(path: Path, *entries: dict[str, Any]) -> Path:
    raw = json.dumps({"type": "FeatureCollection", "features": entries}).encode()
    path.write_bytes(gzip.compress(raw) if path.suffix == ".gz" else raw)
    return path


def test_liberar_los_tramos_solo_obliga_a_leer_de_nuevo_el_original(tmp_path: Path) -> None:
    path = original(tmp_path / "red.geojson.gz", feature("001", "A", "B", 0, 1))
    pasos = ["001"]
    a, b = (0.25, 40.0), (0.75, 40.0)
    with patch("oniel.network.adif.gzip.open", wraps=gzip.open) as leer:
        ida = trace_sections(path, pasos, a, b, trim=True)
        vuelta = trace_sections(path, pasos, b, a, trim=True)
        assert leer.call_count == 1
        release_sections()
        assert [x.coords for x in trace_sections(path, pasos, a, b, trim=True)] == [
            x.coords for x in ida
        ]
        assert [x.coords for x in trace_sections(path, pasos, b, a, trim=True)] == [
            x.coords for x in vuelta
        ]
        assert leer.call_count == 2


def test_secuencia_recortada_en_ambos_sentidos(tmp_path: Path) -> None:
    path = original(
        tmp_path / "red.geojson.gz",
        feature("002", "B", "C", 2, 1),
        feature("003", "C", "D", 2, 3),
        feature("001", "A", "B", 0, 1),
    )
    steps = ["001", "002", "003"]
    a, b = (0.5, 40.0), (2.75, 40.0)
    forward = trace_sections(path, steps, a, b, trim=True)
    back = trace_sections(path, steps[::-1], b, a, trim=True)
    assert [r.coords for r in forward] == [[a, (1, 40)], [(1, 40), (2, 40)], [(2, 40), b]]
    assert [r.coords for r in back] == [r.coords[::-1] for r in forward[::-1]]
    assert trace_sections(path, ["002"], (1, 40), (2, 40), trim=False)[0].coords == [
        (1, 40),
        (2, 40),
    ]
    start, end = trace_sections(path, ["001"], a, (0.2, 40), trim=True)[0].coords
    assert start == a
    assert end == pytest.approx((0.2, 40), abs=1e-12)
    with pytest.raises(ValueError, match="extremos del trazado"):
        trace_sections(path, steps, a, b, trim=False)
    with pytest.raises(ValueError, match="no cae"):
        trace_sections(path, steps, (0, 41), b, trim=True)
    with pytest.raises(ValueError, match="vacío"):
        trace_sections(path, steps, (1, 40), b, trim=True)


def test_faltan_tramos_o_no_son_fisicos_en_servicio(tmp_path: Path) -> None:
    first = feature("001", "A", "B", 0, 1)
    path = original(tmp_path / "red.json", first)
    with pytest.raises(ValueError, match="no contiene el tramo 002"):
        trace_sections(path, ["002"], (0, 40), (1, 40), trim=False)
    # La misma ruta cambia de edición. Un índice de la anterior escondería el duplicado.
    original(path, first, first)
    with pytest.raises(ValueError, match="repetido"):
        trace_sections(path, ["001"], (0, 40), (1, 40), trim=False)
    for attr, value, why in (
        ("COD_ESTADO", "OB", "en servicio"),
        ("FISICO", "0", "físico"),
        ("DEPDESTINO", "A", "Dependencias"),
    ):
        row = feature("001", "A", "B", 0, 1)
        row["properties"][attr] = value
        with pytest.raises(ValueError, match=why):
            trace_sections(original(tmp_path / attr, row), ["001"], (0, 40), (1, 40), trim=False)
    for point in ([0, 93], [True, 40], [1, False], [None, 40]):
        first["geometry"]["coordinates"][1] = point
        with pytest.raises(ValueError, match="Coordenada"):
            trace_sections(original(path, first), ["001"], (0, 40), (1, 40), trim=False)
    first["geometry"]["coordinates"] = [[0, 40], [0, 40], [1, 40]]
    result = trace_sections(original(path, first), ["001"], (0, 40), (1, 40), trim=False)
    assert result[0].coords == [(0, 40), (1, 40)]
    first["geometry"]["coordinates"] = [[0, 40], [0, 40]]
    with pytest.raises(ValueError, match="coincidentes"):
        trace_sections(original(path, first), ["001"], (0, 40), (1, 40), trim=False)


def test_depende_del_enlace_y_de_su_geometria(tmp_path: Path) -> None:
    rows = [feature("001", "A", "B", 0, 1), feature("002", "B", "C", 2, 1)]
    for extra, why in [
        (feature("003", "B", "D", 2, 3), "Dependencias"),
        (feature("003", "Y", "Z", 2, 3), "Dependencias"),
        (feature("003", "C", "D", 2.01, 3), "Empalme"),
        (feature("003", "C", "D", 1, 3), "mismo extremo"),
    ]:
        path = original(
            tmp_path
            / (extra["properties"]["DEPORIGEN"] + str(extra["geometry"]["coordinates"][0][0])),
            *rows,
            extra,
        )
        with pytest.raises(ValueError, match=why):
            trace_sections(path, ["001", "002", "003"], (0, 40), (3, 40), trim=False)


def test_una_fuente_por_parte_sin_repetir_codigos() -> None:
    base = {
        "source_id": "adif",
        "file": "red.geojson",
        "from": [0, 40],
        "to": [2, 40],
        "adif_sections": ["020010001"],
    }
    assert GeometryPart.model_validate(base).adif_sections == ["020010001"]
    variants: list[dict[str, object]] = [
        {"adif_sections": []},
        {"adif_sections": ["020010001", "020010001"]},
        {"adif_sections": [""]},
        {"adif_sections": ["010"]},
        {"adif_sections": ["02001000X"]},
        {"adif_sections": ["０２００１０００１"]},
        {"geojson_id": "recorte"},
        {"relation_id": 12},
        {"way_ref": "060"},
    ]
    for change in variants:
        with pytest.raises(ValueError):
            GeometryPart.model_validate(base | change)


def test_geometria_mixta_con_fuente_y_velocidad_por_parte(tmp_path: Path) -> None:
    path = original(
        tmp_path / "red.geojson",
        feature("020010001", "A", "B", 1, 0),
        feature("020010002", "B", "C", 1.0001, 2),
    )
    osm = {
        "elements": [
            {"type": "node", "id": 1, "lon": 2, "lat": 40},
            {"type": "node", "id": 2, "lon": 3, "lat": 40},
            {
                "type": "way",
                "id": 3,
                "nodes": [1, 2],
                "tags": {"ref": "999", "railway": "rail", "maxspeed": "120"},
            },
        ]
    }
    (tmp_path / "puntos.json").write_text(json.dumps(osm))
    spec = load_network_spec(DATA_DIR / "curated/manzanares-ciudad-real.json")
    spec.line.geometry_source = GeometrySource.model_validate(
        {
            "source_id": "adif",
            "parts": [
                {
                    "source_id": "adif",
                    "file": path.name,
                    "from": [0, 40],
                    "to": [2, 40],
                    "adif_sections": ["020010001", "020010002"],
                },
                {
                    "source_id": "osm",
                    "file": "puntos.json",
                    "from": [2, 40],
                    "to": [3, 40],
                    "way_ref": "999",
                },
            ],
        }
    )
    line = build_line_geometry(spec, tmp_path)
    assert line.polyline.coords == [(0, 40), (1, 40), (1.0001, 40), (2, 40), (3, 40)]
    assert [p.source_id for p in line.part_spans] == ["adif", "adif", "osm"]
    assert len(line.joins_km) == 1 and 8 < line.joins_km[0] * 1000 < 9
    assert len(line.speed_spans) == 1 and line.speed_spans[0].maxspeed_kmh == 120
    assert line.speed_spans[0].km_from == pytest.approx(line.polyline.cum_km[-2])
