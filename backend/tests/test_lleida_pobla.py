"""La RL2 llega a La Pobla. En el tramo cerca de Lleida se excluye la RL1."""

from __future__ import annotations

import datetime as dt
import zipfile
from collections import Counter
from pathlib import Path

import pytest
from conftest import DATA_DIR, SOURCES

from oniel.gtfs.reader import GtfsFeed, read_feed
from oniel.gtfs.trips import select_trips_for_spec
from oniel.network.build import build_network
from oniel.network.spec import load_feeds, load_network_spec

LINE = DATA_DIR / "curated" / "lleida-la-pobla.json"
ZIP = DATA_DIR / "raw" / "fgc" / "gtfs_fgc_rl2_2026-12-16.zip"


def _read(path: Path = ZIP) -> GtfsFeed:
    config = next(f for f in load_feeds(SOURCES) if DATA_DIR / f.file == ZIP)
    assert config.operator_id == "fgc" and config.product == "Regional"
    return read_feed(
        path, stop_id_aliases=config.stop_id_aliases, train_number_field=config.train_number_field
    )


def test_lleida_compartida_y_limite_de_adif() -> None:
    network = build_network(load_network_spec(LINE), DATA_DIR)
    assert network.length_km == pytest.approx(89.053, abs=0.001)
    assert not network.line.joins_km
    assert not network.line.gaps_km
    assert len(network.nodes) == 19
    start, boundary = network.nodes[:2]
    assert start.spec.id == "lleida-pirineus" and start.spec.shared
    assert boundary.spec.kind == "referencia" and boundary.spec.reference_pk_km == 1.927
    assert network.segments[0].source_id == "adif-tramos-v68"
    assert all(s.source_id == "fgc-trazado-rl2" for s in network.segments[1:])
    assert all(s.tracks == 1 for s in network.segments)
    assert [s.max_speed_kmh for s in network.segments] == [
        60,
        60,
        100,
        70,
        85,
        110,
        110,
        70,
        100,
        60,
        60,
        *([None] * 7),
    ]
    assert [s.attributes["bloqueo"].value for s in network.segments] == (
        ["bt"] * 7 + ["blau"] * 4 + ["sin_dato_publicado"] * 7
    )
    assert sum("facultativa" in (n.spec.description or "") for n in network.nodes) == 12


def test_las_18_paradas_en_ambos_sentidos_los_387_dias() -> None:
    feed = _read()
    order = [
        "78400",
        *(
            "FGC-" + k
            for k in [
                "PG",
                "AT",
                "VB",
                "RM",
                "VF",
                "BG",
                "GB",
                "SM",
                "LS",
                "SN",
                "AR",
                "LL",
                "GT",
                "PT",
                "TP",
                "SD",
                "PS",
            ]
        ),
    ]
    spec = load_network_spec(LINE)
    assert set(order) == spec.stop_mappings.keys()
    trips = select_trips_for_spec(feed, spec)
    assert len(trips) == len(feed.trips) == 34
    assert {t.route_id for t in trips} == {"RL2"}
    assert len({t.train_number for t in trips}) == 19
    origins: Counter[str] = Counter()
    for trip in trips:
        calls = [s.stop_id for s in trip.stop_times]
        assert calls in (order, order[::-1])
        assert all(
            a.departure_s <= b.arrival_s
            for a, b in zip(trip.stop_times, trip.stop_times[1:], strict=False)
        )
        origins[calls[0]] += len(feed.service_dates[trip.service_id])
    assert origins == {"78400": 1640, "FGC-PS": 1640}
    days = feed.daily_numbers()
    assert (feed.feed_start, feed.feed_end) == (dt.date(2026, 12, 10), dt.date(2027, 12, 31))
    assert Counter(days.values()) == {10: 265, 6: 71, 4: 51}
    assert [days[dt.date(2026, 12, d)] for d in range(10, 15)] == [10, 10, 4, 6, 10]
    assert [days[dt.date(2026, 12, d)] for d in (18, 19, 20, 25, 26)] == [10, 4, 6, 6, 6]
    # El sábado de verano a las 17:14 no figura en los cuadros impresos de 2026.
    summer = {
        day
        for t in trips
        if t.train_number == "RL2 de las 17:14"
        for day in feed.service_dates[t.service_id]
    }
    assert summer == {dt.date(2027, 7, 3) + dt.timedelta(weeks=i) for i in range(7)}
    first = next(t for t in trips if t.train_number == "RL2 de las 04:59")
    assert first.stop_times[1].departure_s == 5 * 3600 + 2 * 60 + 35
    assert first.stop_times[-1].arrival_s == 6 * 3600 + 45 * 60


@pytest.mark.parametrize(
    ("file", "old", "new", "error"),
    [
        ("routes", "RL2", "RL1", "RL2"),
        ("routes", ",2,", ",3,", "ferroviaria"),
        ("stop_times", "04:59:00", "07:32:00", "hora de salida"),
    ],
)
def test_rechaza_cercanias_autobuses_y_salidas_ambiguas(
    tmp_path: Path, file: str, old: str, new: str, error: str
) -> None:
    path = tmp_path / "otro.zip"
    with zipfile.ZipFile(ZIP) as source, zipfile.ZipFile(path, "w") as target:
        for name in source.namelist():
            content = source.read(name)
            if name == file + ".txt":
                assert old.encode() in content
                content = content.replace(old.encode(), new.encode())
            target.writestr(name, content)
    with pytest.raises(ValueError, match=error):
        _read(path)
