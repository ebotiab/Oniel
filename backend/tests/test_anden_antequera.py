"""Una estación, dos anchos y un recorrido regional que no llega a la topera."""

import json

import pytest
from conftest import DATA_DIR, LAV_GRANADA_SPEC

from oniel.network.build import build_network
from oniel.network.spec import load_network_spec


def test_la_468_termina_en_el_anden_de_ancho_iberico() -> None:
    spec = load_network_spec(DATA_DIR / "curated/antequera-av-las-maravillas.json")
    red = build_network(spec, DATA_DIR)
    alta = build_network(load_network_spec(LAV_GRANADA_SPEC), DATA_DIR)
    final = red.segments[-1]
    assert final.to_node.spec.id == "antequera-av"
    assert final.to_node.spec.shared
    assert alta.node("antequera-av").spec.adif_code == "02030"
    assert (red.spec.line.gauge_mm, alta.spec.line.gauge_mm) == (1668, 1435)
    assert final.from_node.spec.adif_code == "B0104"
    assert 2.186 < final.length_km < 2.188
    assert red.length_km == pytest.approx(16.834, abs=0.001)
    assert red.spec.line.reference_length_km == 17.077
    assert alta.length_km == pytest.approx(114.130, abs=0.001)

    elementos = json.loads(
        (DATA_DIR / "raw/osm/relation_20962535_maravillas_antequera_2026-12-18.json").read_bytes()
    )["elements"]
    nodos = {n["id"]: n for n in elementos if n["type"] == "node"}
    (via,) = [v for v in elementos if v["type"] == "way" and v["id"] == 958176877]
    assert via["tags"]["railway:track_ref"] == "11" and via["tags"]["gauge"] == "1668"
    anden, topera = [nodos[n] for n in via["nodes"][-2:]]
    assert anden["tags"]["public_transport"] == "stop_position"
    assert topera["tags"]["railway"] == "buffer_stop"
    assert final.coords[-1] == (anden["lon"], anden["lat"])
    assert (topera["lon"], topera["lat"]) not in final.coords
