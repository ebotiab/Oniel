import pytest

from oniel.geo import Polyline
from oniel.network.build import (
    BuiltNetwork,
    ChainedLine,
    PartSpan,
    SpeedSpan,
    chain_osm_relation,
    other_geometry_sources,
    speed_summary,
)


def test_line_is_continuous_and_matches_adif_length(built: BuiltNetwork) -> None:
    assert not built.line.gaps_km
    assert abs(built.line.polyline.length_km - 471.8) < 3.0


@pytest.mark.parametrize(
    ("node_id", "reference_pk"),
    [
        ("urda", 119.7),
        ("ciudad-real", 170.7),
        ("puertollano", 209.4),
        ("villanueva-de-cordoba", 285.2),
        ("cordoba", 343.7),
        ("bif-malaga", 358.0),
        ("sevilla-santa-justa", 470.5),
    ],
)
def test_nodes_sit_on_adif_kilometre_points(
    built: BuiltNetwork, node_id: str, reference_pk: float
) -> None:
    node = built.node(node_id)
    assert abs(node.km - reference_pk) < 1.0
    assert node.offset_m < 200


def test_segments_are_consecutive_and_cover_the_line(built: BuiltNetwork) -> None:
    segs = built.segments
    assert segs[0].km_from == pytest.approx(0.0)
    for a, b in zip(segs, segs[1:], strict=False):
        assert a.km_to == pytest.approx(b.km_from)
        assert a.to_node.spec.id == b.from_node.spec.id
    assert segs[-1].to_node.spec.id == "sevilla-santa-justa"
    assert all(s.max_speed_kmh is not None for s in segs)


def test_chain_reverses_ways_when_needed() -> None:
    raw = {
        "elements": [
            {"type": "node", "id": 1, "lon": 0.0, "lat": 0.0},
            {"type": "node", "id": 2, "lon": 0.01, "lat": 0.0},
            {"type": "node", "id": 3, "lon": 0.02, "lat": 0.0},
            {"type": "way", "id": 10, "nodes": [1, 2], "tags": {"maxspeed": "200"}},
            {"type": "way", "id": 11, "nodes": [3, 2], "tags": {"maxspeed": "160"}},  # al revés
            {
                "type": "relation",
                "id": 99,
                "members": [
                    {"type": "way", "ref": 10, "role": ""},
                    {"type": "way", "ref": 11, "role": ""},
                ],
            },
        ]
    }
    line = chain_osm_relation(raw, 99)
    assert line.polyline.coords == [(0.0, 0.0), (0.01, 0.0), (0.02, 0.0)]
    assert not line.gaps_km
    assert [s.maxspeed_kmh for s in line.speed_spans] == [200, 160]


@pytest.mark.parametrize("centro", [None, 90])
def test_la_velocidad_del_tramo_vecino_no_pasa_un_limite_compartido(centro: int | None) -> None:
    # Dos sumas de la misma distancia en la aguja norte de Antequera-Santa Ana.
    inicio = 117.76495680495968
    fin = 119.2405167701426
    izq, der = inicio + 3e-14, fin - 3e-14
    linea = ChainedLine(
        Polyline([(-6.0, 37.0), (-4.0, 37.0)]),
        [SpeedSpan(0, izq, 155), SpeedSpan(inicio, fin, centro), SpeedSpan(der, 121, 160)],
        part_spans=[
            PartSpan(0, izq, "antes"),
            PartSpan(inicio, fin, "anden"),
            PartSpan(der, 121, "despues"),
        ],
    )
    assert izq > inicio and der < fin
    assert speed_summary(linea, inicio, fin) == (centro, centro)
    assert other_geometry_sources(linea, inicio, fin, "anden") == []
    assert speed_summary(linea, 0, inicio) == (155, 155)
    assert speed_summary(linea, fin, 121) == (160, 160)


def test_un_metro_real_cuenta_para_la_maxima_pero_no_predomina() -> None:
    linea = ChainedLine(
        Polyline([(-5.0, 38.0), (-4.9, 38.0)]),
        [SpeedSpan(0, 1.001, 155), SpeedSpan(1.001, 3, 90)],
        part_spans=[PartSpan(0, 1.001, "entrada"), PartSpan(1.001, 3, "anden")],
    )
    assert speed_summary(linea, 1, 3) == (155, 90)
    assert other_geometry_sources(linea, 1, 3, "anden") == ["entrada"]
