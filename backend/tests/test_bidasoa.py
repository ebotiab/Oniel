"""Una única prolongación interurbana de Matiko hasta la frontera del Bidasoa."""

import datetime as dt
import zipfile
from collections import Counter
from hashlib import sha256
from pathlib import Path

import pytest
from conftest import DATA_DIR, SOURCES

from oniel.domain.availability import EUSKOTREN_440, EUSKOTREN_473, calendar_limits
from oniel.gtfs.reader import GtfsFeed, read_feed
from oniel.gtfs.trips import select_trips_for_spec
from oniel.network.build import build_network
from oniel.network.spec import load_feeds, load_network_spec

LINE = DATA_DIR / "curated" / "pasaia-frontera-bidasoa.json"
ORIGEN = LINE.with_name("bilbao-pasaia.json")
ZIP = DATA_DIR / "raw" / "euskotren" / "gtfs_euskotren_regionales_2026-12-22.zip"
ENERO = ZIP.with_name("gtfs_euskotren_regionales_2026-12-23.zip")
COMPLETO = ZIP.with_name("gtfs_euskotren_regionales_2026-12-24.zip")
DIA = dt.date(2027, 1, 2)


def _leer(path: Path = ZIP, corregido: bool = True) -> GtfsFeed:
    edicion = path if path in (ENERO, COMPLETO) else ZIP
    f = next(x for x in load_feeds(SOURCES) if DATA_DIR / x.file == edicion)
    assert f.operator_id == "euskotren" and f.product == "Regional"
    return read_feed(
        path,
        trip_changes=f.trip_changes if corregido else (),
        stop_id_aliases=f.stop_id_aliases,
        train_number_field=f.train_number_field,
    )


def test_seis_secciones_y_nueve_estaciones_nuevas_sin_extender_la_via_a_francia() -> None:
    linea = load_network_spec(LINE)
    red = build_network(linea, DATA_DIR)
    assert not red.line.gaps_km and not red.line.joins_km
    assert red.length_km == pytest.approx(13.484334, abs=0.001)
    assert len(red.nodes) == 16 and len(red.segments) == 15
    assert [s.attributes["tracks"].value for s in red.segments] == [
        2,
        2,
        1,
        1,
        2,
        2,
        2,
        1,
        1,
        2,
        2,
        1,
        1,
        1,
        1,
    ]
    assert {s.attributes["gauge"].value for s in red.segments} == {"metrico"}
    assert {s.attributes["electrification"].value for s in red.segments} == {"1,5 kV CC"}
    assert red.segments[0].from_node.spec.id == "pasaia-euskotren"
    assert red.segments[-1].to_node.spec.id == "frontera-bidasoa-ets"
    anterior = load_network_spec(ORIGEN)
    assert set(anterior.stop_mappings) == set(linea.stop_mappings)
    assert len(linea.stop_mappings) == 60
    assert {c for c, m in linea.stop_mappings.items() if m.node} == {
        "ETS-2667",
        "ETS-2610",
        "ETS-2665",
        "ETS-2625",
        "ETS-2612",
        "ETS-2654",
        "ETS-2632",
        "ETS-2636",
        "ETS-2589",
        "ETS-2649",
    }
    assert {
        c for c, m in linea.stop_mappings.items() if m.node and anterior.stop_mappings[c].node
    } == {"ETS-2667"}
    assert linea.stop_mappings["ETS-2582"].exits == ["frontera-bidasoa-ets"]


@pytest.mark.parametrize(
    ("archivo", "huella", "viajes", "horas"),
    [(ZIP, EUSKOTREN_440, 440, 17848), (ENERO, EUSKOTREN_473, 473, 19330)],
)
def test_el_dos_de_enero_se_prolonga_la_salida_de_las_1752_sin_duplicarla(
    archivo: Path, huella: str, viajes: int, horas: int
) -> None:
    assert sha256(archivo.read_bytes()).hexdigest() == huella
    feed = _leer(archivo)
    assert len(select_trips_for_spec(feed, load_network_spec(ORIGEN))) == len(feed.trips) == viajes
    (t,) = select_trips_for_spec(feed, load_network_spec(LINE))
    assert t.train_number == "FCC de las 17:52"
    assert t.trip_id == "ES:Euskotren:Journey:15791310:"
    assert feed.service_dates[t.service_id] == {DIA}
    assert [
        u.train_number
        for u in feed.trips.values()
        if DIA in feed.service_dates[u.service_id] and u.stop_times[0].departure_s == 64320
    ] == [t.train_number]
    assert len(t.stop_times) == 60
    assert t.stop_times[-3].departure_s == 76800
    assert (t.stop_times[29].stop_id, t.stop_times[29].departure_s) == (
        "ETS-2626",
        19 * 3600 + 26 * 60,
    )
    p = t.stop_times[49]
    assert (p.stop_id, p.arrival_s, p.departure_s) == ("ETS-2667", 75300, 75480)
    assert [(s.stop_id, s.arrival_s) for s in t.stop_times[-3:]] == [
        ("ETS-2589", 76740),
        ("ETS-2649", 76920),
        ("ETS-2582", 77040),
    ]
    assert sum(len(u.stop_times) for u in feed.trips.values()) == horas


def test_el_horario_oficial_llega_hasta_el_31_pero_tiene_veinte_dias_sin_datos() -> None:
    feed = _leer()
    ini, fin = dt.date(2026, 12, 22), dt.date(2027, 1, 31)
    assert (feed.feed_start, feed.feed_end) == (ini, fin)
    diario = Counter(d for t in feed.trips.values() for d in feed.service_dates[t.service_id])
    assert len(diario) == 21 and diario.total() == 918
    assert [
        (x.start, x.end, x.kind) for x in calendar_limits("euskotren-e1-gtfs", ini, fin, diario)
    ] == [(dt.date(2027, 1, d), dt.date(2027, 1, d + 4), "unavailable") for d in (4, 11, 18, 25)]


@pytest.mark.parametrize(
    ("tabla", "actual", "cambio"),
    [
        ("trips", "3160:,ES:Euskotren:Journey:15791310:", "3139:,ES:Euskotren:Journey:15791310:"),
        ("stop_times", "15791310:,20:55:00,20:58:00,", "15791310:,20:55:00,20:57:00,"),
        ("stop_times", "15791310:,19:26:00,19:26:00,", "15791310:,19:26:00,19:27:00,"),
        ("stop_times", "2582_Plataforma_Q1:,60,,0,0,", "2582_Plataforma_Q1:,60,,1,0,"),
        (
            "stop_times",
            "15791310:,21:24:00,21:24:00,ES:Euskotren:Quay:2582_",
            "15791310:,21:24:00,21:24:00,ES:Euskotren:Quay:2649_",
        ),
    ],
)
def test_la_linea_fcc_no_admite_otro_dia_destino_hora_o_permiso(
    tmp_path: Path, tabla: str, actual: str, cambio: str
) -> None:
    fichero = tmp_path / "modificado.zip"
    with zipfile.ZipFile(ZIP) as z, zipfile.ZipFile(fichero, "w") as w:
        for nombre in z.namelist():
            contenido = z.read(nombre)
            if nombre == tabla + ".txt":
                assert actual.encode() in contenido
                contenido = contenido.replace(actual.encode(), cambio.encode())
            w.writestr(nombre, contenido)
    with pytest.raises(ValueError, match="FCC sin validar"):
        _leer(fichero)


def test_el_23_se_anuncian_cuatro_fechas_nuevas_y_sigue_faltando_el_8_de_enero() -> None:
    anterior = _leer()
    feed = _leer(ENERO)
    ini, fin = dt.date(2026, 12, 23), dt.date(2027, 1, 31)
    assert (feed.feed_start, feed.feed_end) == (ini, fin)

    def detalle(datos: GtfsFeed) -> dict[dt.date, Counter[tuple[tuple[str, int, int], ...]]]:
        horarios: dict[dt.date, Counter[tuple[tuple[str, int, int], ...]]] = {}
        for tren in datos.trips.values():
            paradas = tuple((s.stop_id, s.arrival_s, s.departure_s) for s in tren.stop_times)
            for dia in datos.service_dates[tren.service_id]:
                if ini <= dia <= fin:
                    horarios.setdefault(dia, Counter())[paradas] += 1
        return horarios

    antes, ahora = detalle(anterior), detalle(feed)
    assert antes == {d: ahora[d] for d in antes}
    nuevas = {dt.date(2027, 1, i) for i in range(4, 8)}
    assert ahora.keys() - antes.keys() == nuevas
    for dia in nuevas:
        assert ahora[dia] == antes[dt.date(2026, 12, 28)]
        assert len(ahora[dia]) == ahora[dia].total() == 66
    diario = Counter({d: salidas.total() for d, salidas in ahora.items()})
    assert len(diario) == 24 and diario.total() == 1116
    assert [
        (x.start, x.end, x.kind) for x in calendar_limits("euskotren-e1-gtfs", ini, fin, diario)
    ] == [
        (dt.date(2027, 1, a), dt.date(2027, 1, b), "unavailable")
        for a, b in [(8, 8), (11, 15), (18, 22), (25, 29)]
    ]


def test_la_edicion_del_24_completa_enero_y_pasa_el_dia_6_a_festivo() -> None:
    anterior, feed = _leer(ENERO), _leer(COMPLETO, corregido=False)
    ini, fin = dt.date(2026, 12, 24), dt.date(2027, 1, 31)
    assert (feed.feed_start, feed.feed_end) == (ini, fin)

    def detalle(datos: GtfsFeed) -> dict[dt.date, set[tuple[tuple[str, int, int], ...]]]:
        horarios: dict[dt.date, set[tuple[tuple[str, int, int], ...]]] = {}
        for tren in datos.trips.values():
            paradas = tuple((s.stop_id, s.arrival_s, s.departure_s) for s in tren.stop_times)
            for dia in datos.service_dates[tren.service_id]:
                if ini <= dia <= fin:
                    assert paradas not in horarios.setdefault(dia, set())
                    horarios[dia].add(paradas)
        return horarios

    antes, ahora = detalle(anterior), detalle(feed)
    festivo = dt.date(2027, 1, 6)
    assert {d for d in antes if antes[d] != ahora[d]} == {festivo}
    assert (len(antes[festivo]), len(ahora[festivo])) == (66, 32)
    nuevas = ahora.keys() - antes.keys()
    assert nuevas == {
        dt.date(2027, 1, d) for d in (8, *range(11, 16), *range(18, 23), *range(25, 30))
    }
    assert all(ahora[d] == ahora[dt.date(2026, 12, 28)] for d in nuevas)
    assert (len(ahora), sum(map(len, ahora.values()))) == (39, 2072)
    diario = {d: len(x) for d, x in ahora.items()}
    assert calendar_limits("euskotren-e1-gtfs", ini, fin, diario) == ()


def test_todos_los_trenes_hacia_bilbao_paran_en_arroa_a_y_33_como_en_el_cuadro() -> None:
    original, feed = _leer(COMPLETO, corregido=False), _leer(COMPLETO)
    zumaia, arroa, deba = "ETS-2604", "ETS-2613", "ETS-2633"

    def pasos(datos: GtfsFeed) -> Counter[tuple[bool, int]]:
        cuenta: Counter[tuple[bool, int]] = Counter()
        for tren in datos.trips.values():
            codigos = [s.stop_id for s in tren.stop_times]
            if zumaia not in codigos or deba not in codigos:
                continue
            i, j = codigos.index(zumaia), codigos.index(deba)
            if i > j:
                assert codigos[j + 1 : i] == [arroa]
                continue
            assert tren.stop_times[i].departure_s % 3600 == 29 * 60
            medio = tren.stop_times[i + 1 : j]
            assert [(s.stop_id, s.arrival_s % 3600, s.departure_s % 3600) for s in medio] in (
                [],
                [(arroa, 33 * 60, 33 * 60)],
            )
            assert not medio or medio[0].arrival_s // 3600 == tren.stop_times[i].departure_s // 3600
            for _dia in datos.service_dates[tren.service_id]:
                cuenta[bool(medio), tren.stop_times[i].departure_s // 3600] += 1
        return cuenta

    antes, ahora = pasos(original), pasos(feed)
    # Euskotren solo publica la parada en el tren de Pasaia a Durango del 24 y el 31.
    assert {k: n for k, n in antes.items() if k[0]} == {(True, 20): 2}
    assert not [k for k in ahora if not k[0]]
    assert ahora.total() == antes.total() == 589
    assert {h for _, h in ahora} == set(range(6, 22))
    assert {t: feed.service_dates[v.service_id] for t, v in feed.trips.items()} == {
        t: original.service_dates[v.service_id] for t, v in original.trips.items()
    }
