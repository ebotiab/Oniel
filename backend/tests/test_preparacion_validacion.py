"""El validador comparte la red y los horarios entre informes de una misma ejecución."""

from __future__ import annotations

import json
import zipfile
from collections import Counter
from pathlib import Path
from unittest.mock import patch

import pytest
from conftest import (
    BCN_SPEC,
    BYPASS_LLEIDA_SPEC,
    BYPASS_ZARAGOZA_SPEC,
    CONV_SPEC,
    DATA_DIR,
    FEED,
    OUIGO_FEED,
    OUIGO_STOP_ID_PREFIX,
    SOURCES,
    SPEC,
    SPECS,
)
from typer.testing import CliRunner

from oniel import validate
from oniel.cli.main import app
from oniel.gtfs.trips import TripsByStop
from oniel.network.build import build_network
from oniel.network.spec import load_feeds


def test_cada_linea_se_construye_una_vez_y_cada_horario_se_abre_una_vez(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    feeds = load_feeds(SOURCES)
    monkeypatch.chdir(SPEC.parent)
    with (
        patch.object(validate, "build_network", wraps=build_network) as build,
        patch.object(validate, "TripsByStop", wraps=TripsByStop) as index,
        patch.object(zipfile, "ZipFile", wraps=zipfile.ZipFile) as open_zip,
    ):
        result = CliRunner().invoke(
            app, ["validate", "--spec", SPEC.name, "--spec", CONV_SPEC.name]
        )

    assert result.exit_code == 0, result.output
    assert Counter(call.args[0].line.id for call in build.call_args_list) == Counter(
        path.stem for path in SPECS
    )
    expected = []
    for feed in feeds:
        path = DATA_DIR / feed.file
        expected.append(path)
        for change in feed.trip_changes:
            if change.regional_offer:
                companion = path.with_name(change.regional_offer.file)
                if companion not in expected:
                    expected.append(companion)
    assert [Path(call.args[0]) for call in open_zip.call_args_list] == expected
    assert len(set(expected)) == len(expected)
    assert index.call_count == len(feeds)
    reports = json.loads(result.output)
    assert [(r["line"], r["gtfs"]["file"]) for r in reports if "gtfs" in r] == [
        (path.stem, Path(feed.file).name) for feed in feeds for path in (SPEC, CONV_SPEC)
    ]


@pytest.mark.parametrize(("file", "prefix"), [(FEED, None), (OUIGO_FEED, OUIGO_STOP_ID_PREFIX)])
def test_los_baipases_se_validan_igual_por_separado_y_con_el_indice_de_cada_horario(
    file: Path, prefix: str | None
) -> None:
    lines = [
        validate.ValidationLine(p, DATA_DIR)
        for p in (BCN_SPEC, BYPASS_ZARAGOZA_SPEC, BYPASS_LLEIDA_SPEC)
    ]
    together, summary = validate.validate_feed(lines, lines, file, stop_id_prefix=prefix)
    for line, report in zip(lines, together, strict=True):
        with patch.object(
            validate,
            "TripsByStop",
            side_effect=AssertionError("Una línea solo necesita un barrido"),
        ):
            [single], complete = validate.validate_feed([line], lines, file, stop_id_prefix=prefix)
        assert summary == complete
        assert report == single
        assert report["gtfs"]["trips"] > 0
