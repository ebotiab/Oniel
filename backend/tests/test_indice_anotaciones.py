"""Las anotaciones conservan los mismos tramos en el visor estático y en la API."""

import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from oniel.domain.schemas import NetworkIndexOut
from oniel.export.snapshot import _compact_annotations

INDEX = Path(__file__).resolve().parents[2] / "frontend" / "public" / "data" / "index.json"


def test_el_indice_recupera_los_tramos_por_orden_sin_alterar_el_original() -> None:
    raw = json.loads(INDEX.read_bytes())
    features = raw["segment_features"]["features"]
    index = NetworkIndexOut.model_validate(raw)
    for a, note in zip(raw["annotations"], index.annotations, strict=True):
        assert all(type(i) is int for i in a["segment_ids"])
        assert note.segment_ids == [features[i]["id"] for i in a["segment_ids"]]
    assert index == NetworkIndexOut.model_validate_json(index.model_dump_json())
    assert raw == json.loads(INDEX.read_bytes())


def test_el_indice_rechaza_posiciones_invalidas_y_tramos_ambiguos() -> None:
    raw = json.loads(INDEX.read_bytes())
    features = raw["segment_features"]["features"]
    a = next(a for a in raw["annotations"] if a["segment_ids"])
    for i in (-1, len(features), 0.5, True):
        a["segment_ids"] = [i]
        with pytest.raises(ValidationError, match="Posición de tramo"):
            NetworkIndexOut.model_validate(raw)
    with pytest.raises(ValueError, match="Tramos repetidos"):
        _compact_annotations([], [features[0], features[0]])
