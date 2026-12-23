"""Red de ETS y servicios interurbanos de la E1 de Euskotren."""

import datetime as dt
import zipfile
from collections import Counter
from hashlib import sha256
from pathlib import Path

import pytest
from conftest import DATA_DIR, SOURCES

from oniel.domain.availability import availability, calendar_limits
from oniel.domain.schemas import DatasetOut
from oniel.gtfs.reader import GtfsFeed, read_feed
from oniel.gtfs.trips import select_trips_for_spec
from oniel.network.build import build_network
from oniel.network.spec import load_feeds, load_network_spec

LINE = DATA_DIR / "curated" / "bilbao-pasaia.json"
ZIP = DATA_DIR / "raw" / "euskotren" / "gtfs_euskotren_e1_2026-12-21.zip"


def _read(path: Path = ZIP) -> GtfsFeed:
    config = next(f for f in load_feeds(SOURCES) if DATA_DIR / f.file == ZIP)
    assert config.operator_id == "euskotren" and config.product == "Regional"
    return read_feed(
        path, stop_id_aliases=config.stop_id_aliases, train_number_field=config.train_number_field
    )


def test_una_linea_continua_con_los_dos_tuneles_urbanos_y_el_paso_por_elgoibar() -> None:
    net = build_network(load_network_spec(LINE), DATA_DIR)
    assert net.length_km == pytest.approx(117.799, abs=0.001)
    assert not net.line.joins_km and not net.line.gaps_km
    assert len(net.nodes) == 64
    assert len(net.segments) == 63
    assert Counter(s.attributes["tracks"].value for s in net.segments) == {1: 20, 2: 43}
    for s in net.segments:
        assert s.attributes["gauge"].value == "metrico"
        assert s.attributes["electrification"].value == "1,5 kV CC"
        assert s.from_node.spec.id != s.to_node.spec.id
    assert {s.id for s in net.segments if s.max_speed_kmh is None} == {
        "bilbao-pasaia:kontxa-zentroa-donostia:amara-donostia",
        "bilbao-pasaia:zarautz:cambio-zarautz-este",
        "bilbao-pasaia:cambio-zarautz-oeste:zarautz",
        "bilbao-pasaia:bentaberri-donostia:kontxa-zentroa-donostia",
    }


def test_dieciocho_patrones_con_paradas_diferentes_sin_completar_arroa_ni_altzola() -> None:
    f = _read()
    spec = load_network_spec(LINE)
    ts = select_trips_for_spec(f, spec)
    assert len(ts) == len(f.trips) == 506
    assert len({t.train_number for t in ts}) == 96
    codes = """2597 2641 2577 2617 2609 2663 2639 2591 2646 2598 2661 2620 2587 2637 2606 2618 2603
        2600 2655 2666 2602 2627 2594 2635 2656 2619 2640 2622 2658 2626 2650 2633 2613 2604 2664 2584
        2592 2653 2651 2647 2621 2803 2804 2802 2590 2608 2648 2624 2631 2667"""
    orden: list[str] = ["ETS-" + x for x in codes.split()]
    assert len(orden) == 50 and set(orden) == {
        s for s, m in spec.stop_mappings.items() if m.node is not None
    }
    fechas: set[tuple[str, dt.date]] = set()
    patrones: set[tuple[str, ...]] = set()
    sin_parada: Counter[str] = Counter()
    for t in ts:
        paradas = tuple(x.stop_id for x in t.stop_times)
        patrones.add(paradas)
        i, j = orden.index(paradas[0]), orden.index(paradas[-1])
        paso = orden[min(i, j) : max(i, j) + 1]
        if i > j:
            paso = paso[::-1]
        sin = set(paso) - set(paradas)
        assert tuple(s for s in paso if s not in sin) == paradas
        assert sin <= {"ETS-2613", "ETS-2626"}
        for d in f.service_dates[t.service_id]:
            assert (t.train_number, d) not in fechas
            fechas.add((t.train_number, d))
            sin_parada.update(sin)
    assert len(patrones) == 18
    assert len(fechas) == 987
    assert sin_parada == {"ETS-2613": 316, "ETS-2626": 482}


def test_quince_laborables_sin_calendario_y_22_dias_con_horario_parcial() -> None:
    f = _read()
    numeros = Counter(d for t in f.trips.values() for d in f.service_dates[t.service_id])
    assert len(numeros) == 22
    assert numeros[dt.date(2026, 12, 21)] == 66
    assert numeros[dt.date(2026, 12, 25)] == 14
    source = "euskotren-e1-gtfs"
    ini, fin = dt.date(2026, 12, 19), dt.date(2027, 1, 24)
    assert (f.feed_start, f.feed_end) == (ini, fin)
    limits = calendar_limits(source, ini, fin, numeros)
    assert [(x.start, x.end, x.kind) for x in limits] == [
        (dt.date(2027, 1, i), dt.date(2027, 1, i + 4), "unavailable") for i in [4, 11, 18]
    ]
    ds = DatasetOut(
        id="e1",
        operator_id="euskotren",
        source_id=source,
        sha256=sha256(ZIP.read_bytes()).hexdigest(),
        file=ZIP.name,
        retrieved_on=dt.date(2026, 12, 21),
        valid_from=ini,
        valid_to=fin,
        calendar_limits=list(limits),
    )
    for k in range(-1, 38):
        day = ini + dt.timedelta(days=k)
        estado = availability([ds], day)
        assert estado.missing == ([] if day in numeros else [ds])
        assert estado.partial == ([ds] if day in numeros else [])


@pytest.mark.parametrize(
    ("file", "old", "new", "error"),
    [
        ("stop_times", ",06:09:00,06:09:00,", ",06:08:00,06:08:00,", "Cabeceras"),
        ("routes", ",E1,", ",E3,", "ferroviaria"),
        ("routes", ",2,", ",3,", "ferroviaria"),
        ("stop_times", "2667_Plataforma_Q2:", "2631_Plataforma_Q2:", "Cabeceras"),
        ("stop_times", ",20:35:00,20:35:00,", ",20:35:01,20:35:01,", "hora de salida"),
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


def test_recorte_ampliado_conserva_todo_el_anterior_y_aisla_las_dos_noches() -> None:
    old = _read(ZIP.with_name("gtfs_euskotren_e1_2026-12-20.zip"))
    new = _read()
    assert len(old.trips) == 498
    assert old.trips.items() <= new.trips.items()
    for t in old.trips.values():
        assert old.service_dates[t.service_id] == new.service_dates[t.service_id]
    extra = [t for k, t in new.trips.items() if k not in old.trips]
    assert len(extra) == 8
    by_day = Counter(
        (t.train_number, t.stop_times[0].stop_id, t.stop_times[-1].stop_id, d)
        for t in extra
        for d in new.service_dates[t.service_id]
    )
    assert by_day == Counter(
        [
            ("E1 de las 06:09", "ETS-2618", "ETS-2622", dt.date(2026, 12, d))
            for d in (21, 22, 23, 24, 28, 29, 30, 31)
        ]
        + [
            ("E1 de las 07:19", "ETS-2622", "ETS-2618", d)
            for d in (
                dt.date(2026, 12, 20),
                dt.date(2026, 12, 27),
                *(dt.date(2027, 1, m) for m in (3, 10, 17, 24)),
            )
        ]
        + [("E1 de las 20:41", "ETS-2619", "ETS-2618", dt.date(2026, 12, d)) for d in (24, 31)]
    )
    noche = [t for t in new.trips.values() if t.train_number == "E1 de las 20:41"]
    assert {t.stop_times[-1].stop_id for t in noche} == {"ETS-2618", "ETS-2597"}
    assert len({tuple(t.stop_times[:11]) for t in noche}) == 1


def test_los_ocho_viajes_se_anaden_sin_sustituir_ninguna_fila_de_la_edicion() -> None:
    import csv
    import io
    import zipfile
    from collections import Counter

    from oniel.domain.availability import E1_498, E1_506
    from oniel.gtfs.importer import file_sha256

    previo = ZIP.with_name("gtfs_euskotren_e1_2026-12-20.zip")
    assert (file_sha256(previo), file_sha256(ZIP)) == (E1_498, E1_506)

    def filas(z: zipfile.ZipFile, nombre: str) -> Counter[tuple[str, ...]]:
        texto = io.StringIO(z.read(nombre).decode("utf-8-sig"))
        return Counter(tuple(r) for r in csv.reader(texto))

    with zipfile.ZipFile(previo) as a, zipfile.ZipFile(ZIP) as b:
        assert set(a.namelist()) == set(b.namelist())
        for tabla in a.namelist():
            antes, ahora = filas(a, tabla), filas(b, tabla)
            assert antes <= ahora, tabla
            assert (ahora - antes).total() == {"trips.txt": 8, "stop_times.txt": 102}.get(tabla, 0)
