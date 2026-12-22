"""Contrasta las mediciones de PostgreSQL, incluidas las sustituciones intermedias."""

import json
from pathlib import Path

HERE = Path(__file__).parent
sample = json.loads((HERE / "medidas.json").read_bytes())
assert sample["tablas"] == [17, 35420, 424410, 329556, 681629, 3571, 1119]
assert [s[:4] for s, _, _ in sample["pasos"]] == [
    "0025",
    "0026",
    "0027",
    "0028",
    "0029",
]
before = sample["inicio"]
for (version, ms, after), affected in zip(
    sample["pasos"], ((0, 1), (2, 3), (2, 3), (4,), (5,)), strict=True
):
    assert 0 < ms < 10000 and len(before) == len(after) == len(sample["indices"])
    assert all(value >= 0 and value % 8192 == 0 for value in after)
    assert sum(value != 0 for value in after) == 4
    assert (
        tuple(i for i, (x, y) in enumerate(zip(before, after, strict=True)) if x != y)
        == affected
    )
    print(version, ms, sum(after), sum(before) - sum(after))
    before = after
assert sample["final"] == before
assert sample["final"][0] == sample["final"][3] == 0
assert sum(sample["inicio"]) - sum(sample["final"]) == 16_719_872
