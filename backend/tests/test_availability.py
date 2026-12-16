"""Cobertura de horarios cuando un fichero vence antes del siguiente refresco."""

from __future__ import annotations

import datetime as dt
import json
from pathlib import Path
from typing import Any

import pytest
from conftest import DATA_DIR, SOURCES, SPECS

from oniel.domain.availability import Period, missing_ids, reference_period, unavailable
from oniel.domain.schemas import DatasetOut
from oniel.validate import FeedSummary, validate_operators

BEFORE = dt.date(2026, 12, 12)
AFTER = dt.date(2026, 12, 13)
RETRIEVED = dt.date(2026, 12, 16)
END = dt.date(2027, 4, 30)


def test_no_se_unen_fechas_disjuntas_ni_se_inventa_vigencia() -> None:
    old = Period(dt.date(2026, 6, 26), BEFORE, dt.date(2026, 11, 12))
    current = Period(AFTER, END, RETRIEVED)
    assert reference_period([]) is None
    assert reference_period([old]) == old
    assert reference_period([old, current]) == Period(RETRIEVED, END, RETRIEVED)
    assert reference_period([Period(old.start, BEFORE, RETRIEVED)]) is None
    # Dos fuentes a futuro con periodos incompatibles exigen revisión.
    assert (
        reference_period([current, Period(dt.date(2027, 5, 1), dt.date(2027, 6, 1), RETRIEVED)])
        is None
    )


def test_el_relevo_y_el_historico_no_ocultan_un_hueco() -> None:
    old = DatasetOut(
        id="a",
        source_id="fuente",
        operator_id="operador",
        file="a.zip",
        sha256="a",
        retrieved_on=BEFORE,
        valid_from=BEFORE,
        valid_to=BEFORE,
    )
    new = old.model_copy(
        update={"id": "b", "retrieved_on": RETRIEVED, "valid_from": RETRIEVED, "valid_to": END}
    )
    for datasets in ([old, new], [new, old]):
        assert unavailable(datasets, BEFORE) == []
        assert unavailable(datasets, AFTER) == [new]
        assert unavailable(datasets, END) == []
        assert missing_ids([new, new], ["operador"]) == ["operador"]
        assert missing_ids([new], ["otro"]) == []


@pytest.mark.parametrize("confirmation", [None, "2026-12-11", "2026-12-12", "2026-12-13"])
def test_solo_se_acepta_la_caducidad_confirmada_contra_el_calendario(
    tmp_path: Path, confirmation: str | None
) -> None:
    data = json.loads(SOURCES.read_text())
    feeds: dict[str, dict[str, Any]] = {f["source_id"]: f for f in data["feeds"]}
    summaries = {}
    for feed in feeds.values():
        ouigo = feed["operator_id"] == "ouigo"
        feed.pop("confirmed_expiry", None)
        if ouigo and confirmation:
            feed["confirmed_expiry"] = confirmation
        feed["retrieved_on"] = (BEFORE if ouigo else RETRIEVED).isoformat()
        summaries[(DATA_DIR / feed["file"]).resolve()] = FeedSummary(
            BEFORE if ouigo else AFTER, BEFORE if ouigo else END, frozenset()
        )
    data["feeds"] = list(feeds.values())
    path = tmp_path / "sources.json"
    path.write_text(json.dumps(data))
    report = validate_operators(SPECS, path, DATA_DIR, summaries=summaries)
    assert report["expired_sources"] == ["ouigo-gtfs-nap"]
    assert report["common_validity"] is None
    assert report["reference_validity"] == [RETRIEVED.isoformat(), END.isoformat()]
    if confirmation == BEFORE.isoformat():
        assert report["problems"] == []
    else:
        assert any("ouigo-gtfs-nap caducó el 2026-12-12" in p for p in report["problems"])
