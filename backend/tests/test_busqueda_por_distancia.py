"""El límite de recorridos se aplica tras ordenar y comparar los desvíos."""

import pytest

from oniel.routing.graph import Edge, Graph, GraphNode, find_routes


@pytest.mark.parametrize("origen,destino", [("a", "b"), ("b", "a")])
def test_el_atajo_no_fija_el_radio_si_hay_que_cambiar_de_linea(origen: str, destino: str) -> None:
    # La cota sin restricciones mide 1 km. En una sola línea hay que recorrer
    # 17 km. Al permitir un rodeo mayor aparecen los dos empates de 63 km.
    tramos = [
        Edge("salida", "inicio", "a", "x", 0.5, 100, 1),
        Edge("llegada", "fin", "x", "b", 0.5, 100, 1),
    ]
    for via, km in [("larga", 64.0), ("zeta", 63.0), ("alfa", 63.0), ("media", 17.0)]:
        tramos.extend(
            [
                Edge(f"{via}:a", via, "a", via, km / 2, 100, 1),
                Edge(f"{via}:b", via, via, "b", km / 2, 100, 1),
            ]
        )
    nodos = {n: GraphNode(n, n, "estacion", "principal") for t in tramos for n in (t.a, t.b)}
    distancias = {"inicio": {"a": 0.0, "x": 0.5}, "fin": {"x": 0.0, "b": 0.5}}
    for tramo in tramos[2::2]:
        distancias[tramo.b] = {"a": 0.0, tramo.b: tramo.length_km, "b": 2 * tramo.length_km}
    red = Graph(nodos, tuple(tramos), {k: k for k in distancias}, distancias)

    def vias(cambios: int | None, razon: float | None) -> list[str]:
        rutas = find_routes(red, origen, destino, max_changes=cambios, max_ratio=razon)
        return [r.node_ids[1] for r in rutas]

    assert vias(None, 2.0) == ["x"]
    assert vias(0, 2.0) == ["media"]
    assert vias(0, 63 / 17) == ["media", "alfa", "zeta"]
    assert vias(None, 100.0) == ["x", "media", "alfa", "zeta", "larga"]
    assert vias(0, None) == ["media", "alfa", "zeta", "larga"]
