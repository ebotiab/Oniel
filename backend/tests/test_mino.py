"""La línea del Miño, la vía de Tui y el enlace desde Vigo hacia el puente internacional."""

import csv
from io import TextIOWrapper
from zipfile import ZipFile

import pytest
from conftest import DATA_DIR

from oniel.geo import haversine_km
from oniel.gtfs.reader import GtfsFeed
from oniel.gtfs.trips import select_trips_for_spec
from oniel.network.build import BuiltNetwork, build_network
from oniel.network.spec import load_network_spec

MINO = "ourense-vigo-guixar"
TUI = "guillarei-tui"
ENLACE = "enlace-guillarei"


def network(name: str) -> BuiltNetwork:
    return build_network(load_network_spec(DATA_DIR / "curated" / f"{name}.json"), DATA_DIR)


def test_810_812_814_y_816_comparten_las_dos_agujas_sin_mezclar_los_accesos_a_vigo() -> None:
    mino, tui, curva = (network(n) for n in (MINO, TUI, ENLACE))
    assert not any(n.line.gaps_km for n in (mino, tui, curva))
    assert [len(line.segments) for line in (mino, tui, curva)] == [21, 3, 1]
    assert [s.tracks for s in mino.segments] == [1] * 19 + [2, 1]
    assert [s.max_speed_kmh for s in mino.segments] == [155] * 13 + [160] * 6 + [105] * 2
    assert [s.max_speed_kmh for s in tui.segments] == [90] * 3
    assert curva.segments[0].max_speed_kmh == 85
    assert curva.spec.line.link_of == MINO
    assert curva.spec.line.link_reversal_at == "guillarei"
    assert mino.nodes[-1].spec.id == "vigo-guixar"
    assert tui.nodes[-1].spec.id == "frontera-tui"
    assert not {"redondela-av", "vigo-urzaiz"}.intersection(n.spec.id for n in mino.nodes)

    def close(a: tuple[float, float], b: tuple[float, float]) -> None:
        assert haversine_km(a, b) < 0.00001

    close(network("monforte-ourense").segments[-1].coords[-1], mino.segments[0].coords[0])
    # Los ejes de las vías de estación de Adif llegan a Guillarei separados
    # 15,166 m. Comparten el código 22200, no dos puntos de transbordo.
    assert mino.node("guillarei").spec.adif_code == "22200"
    assert tui.node("guillarei").spec.shared
    assert (
        mino.spec.stop_mappings["22200"].node == tui.spec.stop_mappings["22200"].node == "guillarei"
    )
    assert haversine_km(
        mino.segments[13].coords[0], tui.segments[0].coords[0]
    ) * 1000 == pytest.approx(15.166, abs=0.001)
    close(mino.segments[13].coords[-1], curva.segments[0].coords[0])
    close(tui.segments[0].coords[-1], curva.segments[0].coords[-1])
    assert sum(s.length_km for s in mino.segments) == pytest.approx(130.677, abs=0.001)


def test_el_autobus_no_figura_como_tren_ni_entra_en_el_recuento_de_los_tramos(
    trenes_noviembre: GtfsFeed,
) -> None:
    mino, tui, curva = (network(n) for n in (MINO, TUI, ENLACE))
    assert not select_trips_for_spec(trenes_noviembre, tui.spec)
    assert not select_trips_for_spec(trenes_noviembre, curva.spec)
    mino_trips = select_trips_for_spec(trenes_noviembre, mino.spec)
    assert len(mino_trips) == 53
    assert len({t.train_number for t in mino_trips}) == 19
    regionales = {"12607", "12608", "12614", "12623"}
    sentidos = set()
    for trip in mino_trips:
        stops = [s.stop_id for s in trip.stop_times]
        assert trip.train_number not in {"00420", "00421", "00422", "00423"}
        if trip.train_number in regionales:
            assert {"22100", "22200"} <= set(stops)
            assert not set(stops).intersection({"22201", "22300", "22308"})
            sentidos.add(stops.index("22100") < stops.index("22200"))
        else:
            assert {"22308", "22300", "23004"} <= set(stops)
    assert sentidos == {True, False}


def test_las_dependencias_intermedias_no_se_convierten_en_paradas_del_regional() -> None:
    mino = network(MINO)
    nodos = [n.spec for n in mino.nodes]
    ids = [n.id for n in nodos]
    pos = ids.index("as-gandaras")
    assert ids[pos - 1 : pos + 4] == [
        "aguja-guillarei-norte",
        "as-gandaras",
        "o-porrino",
        "louredo-valos",
        "aguja-redondela",
    ]
    assert [nodos[pos].adif_code, nodos[pos + 2].adif_code] == ["22203", "22202"]
    for nodo in (nodos[pos], nodos[pos + 2]):
        assert nodo.source_id == "adif-dependencias-mino"
        assert nodo.description and "No figura como parada" in nodo.description

    for dia in ("11-08", "11-12", "11-17", "12-16", "12-17", "12-18", "12-19"):
        fichero = DATA_DIR / "raw/renfe" / f"google_transit_av_ld_md_2026-{dia}.zip"
        with ZipFile(fichero) as oferta, oferta.open("stop_times.txt") as datos:
            paradas = csv.DictReader(TextIOWrapper(datos, encoding="utf-8-sig"))
            codigos = {fila["stop_id"] for fila in paradas}
        assert "22200" in codigos, fichero.name
        assert not codigos.intersection({"22202", "22203", "22401"}), fichero.name
