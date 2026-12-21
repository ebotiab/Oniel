"""Las recargas reconstruyen todas las cifras a partir de un documento completo."""

from typing import Any

import pytest

from oniel.gtfs.history import encode_stats, restore_stats


def sample() -> dict[str, Any]:
    return {
        "dataset": {"id": "renfe-1", "sha256": "abc", "reused": True},
        "lines": {"sur": {"trips": 3}, "norte": {"trips": 0}},
        "unmapped_stops": {"XYZ": 1},
    }


def test_repeated_stats_only_reference_the_original() -> None:
    base = sample()
    assert encode_stats(sample(), 7, base) == {"base_run": 7}
    assert restore_stats({"base_run": 7}, base) == sample()
    assert restore_stats(base, None) == sample()


def test_keep_zeroes_new_lines_and_stops_that_are_now_mapped() -> None:
    base = sample()
    new = sample()
    new["lines"].update(sur={"trips": 0}, este={"trips": 8})
    new["unmapped_stops"] = {}
    delta = encode_stats(new, 7, base)
    assert delta == {
        "base_run": 7,
        "lines": {"sur": {"trips": 0}, "este": {"trips": 8}},
        "unmapped_stops": {},
    }
    assert restore_stats(delta, base) == new
    assert base == sample()


def test_removed_lines_or_schema_changes_start_a_new_base() -> None:
    new = sample()
    del new["lines"]["sur"]
    assert encode_stats(new, 7, sample()) == new
    del new["unmapped_stops"]
    assert encode_stats(new, 7, sample()) == new


def test_reject_dangling_or_chained_references() -> None:
    with pytest.raises(ValueError, match="original"):
        restore_stats({"base_run": 7}, None)
    with pytest.raises(ValueError, match="original"):
        restore_stats({"base_run": 7}, {"base_run": 6})
    with pytest.raises(ValueError, match="encadenar"):
        encode_stats(sample(), 7, {"base_run": 6})
