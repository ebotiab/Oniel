"""Solo se retiran los dos trenes expresamente señalados en el cuadro de Navidad."""

import datetime as dt
from collections import Counter

import pytest
from conftest import DATA_DIR, SOURCES
from pydantic import ValidationError

from oniel.gtfs.changes import keep_rail
from oniel.gtfs.reader import GtfsStopTime, GtfsTrip, read_feed
from oniel.network.spec import CancelledTrain, TripChange, load_feeds

START = dt.date(2026, 12, 22)
END = dt.date(2027, 1, 6)
EVE = dt.date(2026, 12, 24)
CHRISTMAS = dt.date(2026, 12, 25)


def test_dos_supresiones_del_cuadro_de_navidad_sin_extenderlas_a_fin_de_ano() -> None:
    ediciones = [f for f in load_feeds(SOURCES) if f.source_id == "renfe-gtfs-av-ld-md"][-2:]
    assert [f.active_from for f in ediciones] == [START, dt.date(2026, 12, 23)]
    numbers = {str(n) for n in range(18120, 18136)} | {"18054", "18055"}
    seen: Counter[tuple[str, dt.date]] = Counter()
    for spec in ediciones:
        assert spec.active_from is not None
        feed = read_feed(
            DATA_DIR / spec.file, trip_changes=spec.trip_changes, active_from=spec.active_from
        )
        hasta = START if spec == ediciones[0] else END
        for t in feed.trips.values():
            if t.train_number not in numbers:
                continue
            for day in feed.service_dates[t.service_id]:
                if spec.active_from <= day <= hasta:
                    seen[t.train_number, day] += 1
                    assert {"65400", "71600", "79400"} <= {c.stop_id for c in t.stop_times}
    omitted = {("18135", EVE), ("18120", CHRISTMAS)}
    assert seen == {
        (n, d): 1
        for n in numbers
        for i in range((END - START).days + 1)
        if (n, (d := START + dt.timedelta(days=i))) not in omitted
    }


def test_solo_se_retira_esa_salida_del_calendario_compartido() -> None:
    calls = [GtfsStopTime(i, s, t, t, 0, 0) for i, (s, t) in enumerate([("a", 30), ("b", 60)], 1)]

    def trips() -> dict[str, GtfsTrip]:
        return {
            k: GtfsTrip(k, "r", "s", n, "Regional", calls) for k, n in [("x", "11"), ("y", "12")]
        }

    expected = CancelledTrain(
        number="11", origin="a", destination="b", departure_s=30, arrival_s=60
    )
    change = TripChange(
        source_id="cuadro", trip_ids=["x"], cancelled_train=expected, period=(EVE, EVE)
    )
    dates = {"s": {EVE, CHRISTMAS}}
    table = trips()
    keep_rail(table, [change], dates)
    assert dates[table["x"].service_id] == {CHRISTMAS}
    assert dates[table["y"].service_id] == {EVE, CHRISTMAS}
    assert len(table) == 2
    table = trips()
    keep_rail(table, [change], {"s": {EVE}})
    assert set(table) == {"y"}
    for field, value in (
        ("number", "12"),
        ("origin", "b"),
        ("destination", "a"),
        ("departure_s", 31),
        ("arrival_s", 59),
    ):
        wrong = expected.model_copy(update={field: value})
        with pytest.raises(ValueError, match="supresión"):
            keep_rail(trips(), [change.model_copy(update={"cancelled_train": wrong})], {"s": {EVE}})
    with pytest.raises(ValueError, match="ningún día"):
        keep_rail(trips(), [change], {"s": {CHRISTMAS}})
    for fields in (
        {"period": None},
        {"period": (EVE, CHRISTMAS)},
        {"trip_ids": ["x", "y"]},
        {"road": "todo"},
    ):
        with pytest.raises(ValidationError):
            TripChange.model_validate(change.model_dump() | fields)
