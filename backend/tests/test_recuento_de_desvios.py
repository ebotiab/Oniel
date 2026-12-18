"""Recuento de itinerarios al cambiar de vía a mitad de un recorrido con baipás."""

import pytest

from oniel.routing.graph import Edge, Graph, GraphNode, closure_detours
from oniel.routing.scenario import Scenario


@pytest.mark.parametrize("inverso", [False, True])
def test_la_rama_que_sale_en_mitad_del_rodeo_no_es_el_baipas(inverso: bool) -> None:
    # En cada tramo hay tres caminos distintos. El baipás sustituye la línea
    # principal entera, pero no al tren que se desvía en su estación intermedia.
    lines = {"base": ["n0", "n3"]}
    bypasses = {}
    for i in range(3):
        a, p, b = f"n{i}", f"p{i}", f"n{i + 1}"
        lines[f"principal{i}"] = [a, p, b]
        lines[f"baipas{i}"] = [a, b]
        lines[f"ramal{i}"] = [p, b]
        lines[f"otra{i}"] = [a, b]
        bypasses[f"baipas{i}"] = f"principal{i}"
    nodes = {n: GraphNode(n, n, "estacion", "principal") for ns in lines.values() for n in ns}
    edges = tuple(
        Edge(f"{line}:{j}", line, a, b, 3.0 if line.startswith("otra") else 1.0, 100, 1)
        for line, ns in lines.items()
        for j, (a, b) in enumerate(zip(ns[:-1], ns[1:], strict=True))
    )
    g = Graph(
        nodes,
        edges[::-1] if inverso else edges,
        {line: line for line in lines},
        {line: {n: float(i) for i, n in enumerate(ns)} for line, ns in lines.items()},
        bypass_of=bypasses,
    )
    for cerrado, total, minimo in [
        (None, 27, 3.0),
        ("baipas1:0", 27, 4.0),
        ("ramal1:0", 18, 3.0),
        ("principal1:0", 18, 3.0),
    ]:
        scenario = Scenario(closures=[cerrado]) if cerrado else None
        all_routes = closure_detours(g, "base:0", scenario, max_ratio=None)
        assert len(all_routes.detours) == 12
        assert all_routes.omitted == total - 12
        assert all_routes.detours[0].route.length_km == minimo
        if cerrado is None:
            assert all_routes.detours[0].route.segment_ids == [
                "baipas0:0",
                "baipas1:0",
                "baipas2:0",
            ]
            assert any("ramal1:0" in r.route.segment_ids for r in all_routes.detours)
        best = closure_detours(g, "base:0", scenario, max_ratio=1)
        assert best.omitted + len(best.detours) == total
        assert best.detours[0] == all_routes.detours[0]
        assert all(r.route.length_km == minimo for r in best.detours)
