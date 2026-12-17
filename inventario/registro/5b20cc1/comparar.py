"""Ejecutar desde backend con uv run --locked python - y el programa por entrada estándar."""

import hashlib
import json
import time
from runpy import run_path

import oniel.routing.graph as g

data = run_path("tests/test_routing.py")
grafo = data["graph"].__wrapped__(data["network"].__wrapped__())
orig = g._walk
counts = []


def measure(*a, **kw):
    x = orig(*a, **kw)
    counts.append(len(x))
    return x


g._walk = measure
cases = json.loads(data["PARITY"].read_text())["routes"]
tests = [
    "madrid-puerta-de-atocha barcelona-sants",
    "madrid-puerta-de-atocha cordoba",
    "sevilla-santa-justa manzanares",
    "barcelona-sants barcelona-estacio-de-franca",
    "sant-vicenc-de-calders barcelona-sants",
    "tarragona vilanova-i-la-geltru",
]
for pair in tests:
    for a, b in (pair.split(), pair.split()[::-1]):
        for ratio in (None, 1.0, 1.5, 2.0):
            cases.append(dict(**{"from": a}, to=b, max_changes=None, max_ratio=ratio, scenario=""))
print("origen\tdestino\tescenario\tcambios\tproporción\trecorridos\thuella\tcandidatos\tcpu_ms")
for test in cases:
    a, b = test["from"], test["to"]
    scenario = g.Scenario.from_code(test["scenario"])
    counts.clear()
    t = time.process_time()
    out = g.find_routes(
        grafo, a, b, scenario, max_ratio=test["max_ratio"], max_changes=test["max_changes"]
    )
    d = time.process_time() - t
    digest = hashlib.sha256(
        json.dumps([r.model_dump(mode="json") for r in out], sort_keys=True).encode()
    ).hexdigest()
    print(
        a,
        b,
        test["scenario"],
        test["max_changes"],
        test["max_ratio"],
        len(out),
        digest,
        sum(counts),
        round(1000 * d, 3),
        sep="\t",
        flush=True,
    )
