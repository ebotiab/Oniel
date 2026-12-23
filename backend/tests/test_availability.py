"""Cobertura de horarios cuando un fichero vence antes del siguiente refresco."""

from __future__ import annotations

import datetime as dt
import json
from pathlib import Path
from typing import Any

import pytest
from conftest import DATA_DIR, SOURCES, SPECS

from oniel.domain.availability import (
    Period,
    availability,
    calendar_limits,
    missing_ids,
    reference_period,
    unavailable,
)
from oniel.domain.schemas import CalendarLimit, DatasetOut
from oniel.validate import FeedSummary, validate_operators

BEFORE = dt.date(2026, 12, 12)
AFTER = dt.date(2026, 12, 13)
RETRIEVED = dt.date(2026, 12, 16)
END = dt.date(2027, 4, 30)


def test_no_se_unen_fechas_disjuntas_ni_se_inventa_vigencia() -> None:
    old = Period(dt.date(2026, 6, 26), BEFORE, dt.date(2026, 11, 12))
    current = Period(AFTER, END, RETRIEVED)
    empty = calendar_limits("euskotren-e1-gtfs", AFTER, END, {})
    assert [(x.start, x.end, x.kind) for x in empty] == [(AFTER, END, "unavailable")]
    assert reference_period([Period(AFTER, END, RETRIEVED, empty)]) is None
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
        # Simulamos un servicio diario. Una tabla vacía sería un hueco real en la E1.
        start, end = (BEFORE, BEFORE) if ouigo else (AFTER, END)
        daily = {start + dt.timedelta(days=i): 1 for i in range((end - start).days + 1)}
        summaries[(DATA_DIR / feed["file"]).resolve()] = FeedSummary(start, end, frozenset(), daily)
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


def test_el_aviso_mide_numeros_de_la_edicion_nacional_y_distingue_lagunas() -> None:
    days = [BEFORE + dt.timedelta(days=i) for i in range(9)]
    daily = dict(zip(days, [1, 2, 1000, 100, 99, 0, 0, 3, 800], strict=True))
    del daily[days[6]]
    limits = calendar_limits("renfe-gtfs-av-ld-md", days[0], days[-1], daily)
    assert [(x.start, x.end, x.kind, x.min_numbers, x.max_numbers) for x in limits] == [
        (days[0], days[1], "partial", 1, 2),
        (days[4], days[4], "partial", 99, 99),
        (days[5], days[6], "unavailable", 0, 0),
        (days[7], days[7], "partial", 3, 3),
    ]
    assert not calendar_limits("otro-horario", days[0], days[-1], daily)
    assert not calendar_limits("renfe-gtfs-av-ld-md", days[0], days[1], {days[0]: 1, days[1]: 90})
    # El primer intervalo continuo se conserva a ambos lados de la laguna según la descarga.
    for index in (0, 2, 4, 6, 8):
        period = Period(days[0], days[-1], days[index], limits)
        expected = (2, 3) if index < 4 else (8, 8)
        assert reference_period([period]) == Period(
            days[expected[0]], days[expected[1]], days[index]
        )
    assert reference_period([Period(days[4], days[7], days[4], limits)]) is None


def test_la_edicion_activa_decide_la_advertencia_aunque_se_solapen_los_calendarios() -> None:
    older = DatasetOut(
        id="a",
        source_id="fuente",
        operator_id="op",
        file="a.zip",
        sha256="a",
        retrieved_on=BEFORE,
        valid_from=BEFORE,
        valid_to=END,
    )
    newer = older.model_copy(
        update={
            "id": "b",
            "sha256": "b",
            "valid_from": AFTER,
            "retrieved_on": RETRIEVED,
            "calendar_limits": [
                CalendarLimit(start=AFTER, end=AFTER, kind="partial", min_numbers=1, max_numbers=1),
                CalendarLimit(start=END, end=END, kind="unavailable", min_numbers=0, max_numbers=0),
            ],
        }
    )
    for data in ([older, newer], [newer, older]):
        assert not availability(data, BEFORE).partial
        assert availability(data, AFTER).warnings(["op"]) == {
            "partial_operator_ids": ["op"],
            "missing_operator_ids": [],
        }
        assert not availability(data, AFTER).warnings(["ajeno"])["partial_operator_ids"]
        assert not unavailable(data, AFTER)
        assert unavailable(data, END) == [newer]
        assert not availability(data, RETRIEVED).partial
        fresh = older.model_copy(update={"id": "c", "retrieved_on": END})
        assert not availability([fresh, *data], AFTER).partial
        assert not unavailable([fresh, *data], END)


def test_la_supresion_en_portbou_no_deja_sin_horario_a_los_tgv() -> None:
    publicacion = dt.date(2026, 12, 22)
    dia = dt.date(2026, 12, 23)
    fuente = DatasetOut(
        id="sncf-horarios-abiertos-2026-12-22",
        source_id="sncf-horarios-abiertos",
        operator_id="sncf",
        file="raw/sncf/gtfs_sncf_espagne_2026-12-22.zip",
        sha256="6cd7e8048dc242151ce1023f9454aba8cd189edb7a9bbcbf7972d2bc9b91a636",
        retrieved_on=publicacion,
        valid_from=publicacion,
        valid_to=dt.date(2027, 5, 31),
    )
    for lugar in (
        "portbou",
        "frontera-portbou-estandar",
        "portbou-estandar",
        "portbou-estandar:portbou:frontera-portbou-estandar",
    ):
        estado = availability([fuente], dia, location=lugar)
        assert estado.missing == [fuente] and not estado.partial
        for fecha in (publicacion, dt.date(2026, 12, 24)):
            assert not availability([fuente], fecha, location=lugar).missing
        otra = fuente.model_copy(update={"sha256": "a" * 64})
        assert not availability([otra], dia, location=lugar).missing
    for eje in (
        "portbou-iberico",
        "llers-frontera-pertus",
        "barcelona-girona-portbou",
        "girona",
        None,
    ):
        assert not availability([fuente], dia, location=eje).missing
