"""La misma circulación al salir de una línea y entrar en la siguiente."""

from dataclasses import replace

import pytest
from conftest import DATA_DIR, SOURCES
from pydantic import ValidationError

from oniel.gtfs.reader import GtfsFeed, GtfsTrip, read_feed
from oniel.gtfs.trips import (
    LoadedLine,
    calls_for_trip,
    calls_on_line,
    route_for_trip,
    via_legs,
)
from oniel.network.build import build_network
from oniel.network.spec import ConnectionSpec, StopMapping, load_feeds, load_network_spec
from oniel.sim.passes import LineNode, LineSegment, SegmentPass, StopCall, resolve_passes
from oniel.validate import loaded_line

# Nodo, líneas a cada lado, trenes en esos dos sentidos.
ENLACES = [
    (
        "bif-plasencia-de-jalon",
        "lav-madrid-barcelona",
        "enlace-cambiador-plasencia-de-jalon",
        "00605",
        "00602",
    ),
    (
        "bif-plasencia-de-jalon",
        "lav-madrid-barcelona",
        "enlace-cambiador-plasencia-de-jalon",
        "00757",
        "00752",
    ),
    (
        "aguja-plasencia-de-jalon",
        "enlace-cambiador-plasencia-de-jalon",
        "guadalajara-casetas",
        "00605",
        "00602",
    ),
    ("grisen", "guadalajara-casetas", "enlace-grisen", "00605", "00602"),
    ("cabanas-de-ebro", "enlace-grisen", "zaragoza-castejon-logrono", "00605", "00602"),
    (
        "aguja-plasencia-de-jalon",
        "enlace-cambiador-plasencia-de-jalon",
        "guadalajara-casetas",
        "00757",
        "00752",
    ),
    ("grisen", "guadalajara-casetas", "enlace-grisen", "00757", "00752"),
    ("cabanas-de-ebro", "enlace-grisen", "zaragoza-castejon-logrono", "00757", "00752"),
    ("bif-coto-da-torre", "lav-ourense-santiago", "conv-ourense-santiago", "12960", "12967"),
    ("bif-a-grandeira", "conv-ourense-santiago", "lav-ourense-santiago", "12960", "12967"),
    ("bif-angueira", "eje-atlantico", "angueira-vilagarcia", "12461", "12488"),
    ("bif-faxil", "eje-atlantico", "faxil-san-amaro", "12441", "12488"),
    ("bif-san-amaro", "faxil-san-amaro", "eje-atlantico", "12441", "12488"),
    ("bif-granja-las-encinas", "lav-plasencia-badajoz", "ramal-merida", "00190", "00295"),
    ("bif-la-isla", "enlace-aljucen-la-garrovilla", "enlace-bif-la-isla", "00190", "00295"),
    ("bif-la-isla-026", "enlace-bif-la-isla", "lav-plasencia-badajoz", "00190", "00295"),
    ("bif-la-isla", "enlace-aljucen-la-garrovilla", "enlace-bif-la-isla", "00192", "00293"),
    ("bif-la-isla-026", "enlace-bif-la-isla", "lav-plasencia-badajoz", "00192", "00293"),
    ("bif-montijo-este-026", "lav-plasencia-badajoz", "enlace-montijo-este", "00190", "00295"),
    ("bif-montijo-este", "enlace-montijo-este", "la-isla-san-nicolas", "00190", "00295"),
    ("bif-montijo-oeste", "la-isla-san-nicolas", "enlace-montijo-oeste", "00190", "00295"),
    ("bif-montijo-oeste-026", "enlace-montijo-oeste", "lav-plasencia-badajoz", "00190", "00295"),
    ("bif-montijo-oeste", "la-isla-san-nicolas", "enlace-montijo-oeste", "18330", "18331"),
    ("bif-montijo-oeste-026", "enlace-montijo-oeste", "lav-plasencia-badajoz", "18330", "18331"),
    ("bif-la-isla", "enlace-aljucen-la-garrovilla", "la-isla-san-nicolas", "17806", "17803"),
    ("bif-san-nicolas", "la-isla-san-nicolas", "lav-plasencia-badajoz", "17806", "17803"),
    ("magaz", "valladolid-burgos", "ramal-magaz", "18012", "18061"),
    ("bif-km-231-5", "enlace-altsasu-vitoria", "pamplona-altsasu", "16011", "16017"),
    ("castejon-de-ebro", "castejon-pamplona", "zaragoza-castejon-logrono", "00602", None),
]


@pytest.fixture(scope="module")
def lineas() -> dict[str, LoadedLine]:
    ids = {k for _, a, b, _, _ in ENLACES for k in (a, b)}
    ids.update(
        ["venta-de-banos-palencia", "vitoria-irun", "lav-madrid-barcelona", "monforte-ourense"]
    )
    return {
        k: loaded_line(
            build_network(load_network_spec(DATA_DIR / "curated" / f"{k}.json"), DATA_DIR)
        )
        for k in sorted(ids)
    }


@pytest.fixture(scope="module")
def diciembre() -> GtfsFeed:
    cfg = next(
        f for f in load_feeds(SOURCES) if f.file.endswith("google_transit_av_ld_md_2026-12-18.zip")
    )
    return read_feed(
        DATA_DIR / cfg.file, trip_changes=cfg.trip_changes, active_from=cfg.active_from
    )


def paso_por(
    nodo: str,
    llega: bool,
    nombre: str,
    viaje: GtfsTrip,
    horario: GtfsFeed,
    lineas: dict[str, LoadedLine],
) -> SegmentPass:
    linea = lineas[nombre]
    regla = route_for_trip(linea.spec, viaje)
    paradas = calls_for_trip(
        viaje,
        horario,
        linea.spec,
        nodes=linea.nodes,
        others=[v for k, v in lineas.items() if k != nombre],
        route=regla,
    )
    pasos, _ = resolve_passes(calls_on_line(paradas, regla), linea.nodes, linea.segments)
    coinciden = []
    for tramo in pasos:
        for p in tramo.visits:
            _, desde, hasta = p.segment_id.split(":")
            if not p.km_increasing:
                desde, hasta = hasta, desde
            if (hasta if llega else desde) == nodo:
                coinciden.append(p)
    assert len(coinciden) == 1, viaje.trip_id
    return coinciden[0]


@pytest.mark.parametrize(("nodo", "origen", "destino", "ida", "vuelta"), ENLACES)
def test_un_solo_paso_por_la_aguja(
    nodo: str,
    origen: str,
    destino: str,
    ida: str,
    vuelta: str | None,
    diciembre: GtfsFeed,
    lineas: dict[str, LoadedLine],
) -> None:
    for numero, a, b in ((ida, origen, destino), (vuelta, destino, origen)):
        if numero is None:
            continue
        viajes = [t for t in diciembre.trips.values() if t.train_number == numero]
        assert viajes
        if numero in {"18330", "18331"}:
            # La víspera de Navidad y en los dos festivos hay variantes
            # limitadas a Mérida. No llegan a las agujas de Montijo.
            sin_badajoz = [v for v in viajes if "37606" not in {st.stop_id for st in v.stop_times}]
            assert {v.trip_id for v in sin_badajoz} == (
                {"1833022026-12-24"}
                if numero == "18330"
                else {"1833132026-12-25", "1833132027-01-01"}
            )
            for short in sin_badajoz:
                assert {short.stop_times[0].stop_id, short.stop_times[-1].stop_id} == {
                    "37500",
                    "60400",
                }
                assert route_for_trip(lineas["enlace-montijo-oeste"].spec, short) is None
            viajes = [v for v in viajes if v not in sin_badajoz]
            assert viajes
        for v in viajes:
            p = paso_por(nodo, True, a, v, diciembre, lineas)
            q = paso_por(nodo, False, b, v, diciembre, lineas)
            if nodo == "magaz" and any(st.stop_id == "11004" for st in v.stop_times):
                # El 18012 también tiene una variante con parada en Magaz.
                comercial = next(st for st in v.stop_times if st.stop_id == "11004")
                assert p.exit_s == comercial.arrival_s
                assert q.enter_s == comercial.departure_s
                continue
            assert p.kind == q.kind == "estimado"
            assert p.exit_s is not None and q.enter_s is not None
            assert p.exit_s == pytest.approx(q.enter_s, abs=1e-6)
            if numero == "00602":
                assert "en línea recta" not in p.basis and "sin trazar" not in p.basis
                assert "en línea recta" not in q.basis and "sin trazar" not in q.basis
            if nodo == "bif-km-231-5":
                tramo = q if numero == ida else p
                assert tramo.enter_s is not None and tramo.exit_s is not None
                assert tramo.enter_s < tramo.exit_s
                assert not tramo.later_passes


@pytest.mark.parametrize(
    ("nodo", "codigo", "a", "b", "numero"),
    [
        ("ourense", "22100", "monforte-ourense", "lav-ourense-santiago", "37722"),
        ("santiago", "31400", "eje-atlantico", "lav-ourense-santiago", "09201"),
        ("santiago", "31400", "lav-ourense-santiago", "eje-atlantico", "09400"),
    ],
)
def test_la_espera_es_la_publicada(
    nodo: str,
    codigo: str,
    a: str,
    b: str,
    numero: str,
    diciembre: GtfsFeed,
    lineas: dict[str, LoadedLine],
) -> None:
    viajes = [t for t in diciembre.trips.values() if t.train_number == numero]
    assert viajes
    for v in viajes:
        p = paso_por(nodo, True, a, v, diciembre, lineas)
        q = paso_por(nodo, False, b, v, diciembre, lineas)
        parada = next(st for st in v.stop_times if st.stop_id == codigo)
        assert p.exit_s == parada.arrival_s
        assert q.enter_s == parada.departure_s


def test_las_filas_sin_viajeros_no_acortan_la_parada(
    diciembre: GtfsFeed, lineas: dict[str, LoadedLine]
) -> None:
    eje = lineas["eje-atlantico"]
    repetidas = set()
    for viaje in diciembre.trips.values():
        if not any(st.stop_id in {"99117", "99143", "99159", "99161"} for st in viaje.stop_times):
            continue
        todas = calls_for_trip(viaje, diciembre, eje.spec)
        assert len(todas) == len(viaje.stop_times)
        pasos = calls_on_line(todas, None)
        for i, c in enumerate(todas):
            if c.stop_id not in {"99117", "99143", "99159", "99161"}:
                continue
            assert c.repeats_previous and c not in pasos and todas[i - 1] in pasos
            repetidas.add(c.stop_id)
    assert repetidas == {"99117", "99143", "99159", "99161"}
    viaje = next(t for t in diciembre.trips.values() if t.train_number == "12461")
    st = next(t for t in viaje.stop_times if t.stop_id == "99159")
    for nueva in (
        replace(st, pickup_type=0),
        replace(st, drop_off_type=0),
        replace(st, departure_s=st.departure_s + 60),
    ):
        otro = replace(viaje, stop_times=[nueva if v == st else v for v in viaje.stop_times])
        paradas = calls_for_trip(otro, diciembre, eje.spec)
        assert any(c.stop_id == "99159" for c in calls_on_line(paradas, None))


def test_una_parada_a_34_m_de_la_aguja_no_invade_el_tramo_anterior() -> None:
    nodos = {k: LineNode(k, km, 0, 0) for k, km in (("a", 0.0), ("b", 8.384), ("c", 8.418))}
    tramos = [LineSegment("a-b", 0, 8.384), LineSegment("b-c", 8.384, 8.418)]
    for secuencia in ("abc", "cba"):
        llamadas = [
            StopCall(i, k, k, 1000 * i, 1000 * i + 12, node_id=k) for i, k in enumerate(secuencia)
        ]
        pasos, _ = resolve_passes(llamadas, nodos, tramos)
        assert len(pasos) == 2
        for p in pasos:
            assert len(p.visits) == 1
            assert p.kind == "publicado"
            assert p.enter_s is not None and p.exit_s is not None
            assert p.exit_s - p.enter_s == 988
            assert p.km_increasing == (secuencia == "abc")


def test_las_dos_ramas_deben_estar_declaradas_y_partir_de_cada_salida() -> None:
    ruta = {"a": [{"line": "s", "node": "a"}], "b": [{"line": "s", "node": "b"}]}
    datos = {"exits": ["a", "b"], "via_by_exit": ruta}
    assert len(StopMapping.model_validate(datos).paths()) == 2
    for incorrecto in (
        {"via_by_exit": {"a": ruta["a"]}},
        {"via_by_exit": ruta | {"b": ruta["a"]}},
        {"via_by_exit": ruta | {"a": []}},
        {"via": ruta["a"]},
        {"track_km": 1},
        {"via_by_exit": ruta | {"b": ruta["b"] * 2}},
    ):
        with pytest.raises(ValidationError):
            StopMapping.model_validate(datos | incorrecto)


def test_la_referencia_exige_los_dos_extremos_de_una_conexion(
    lineas: dict[str, LoadedLine],
) -> None:
    """Una conexión a trazos de prueba sustituye al enlace de Grisén entre sus dos extremos."""
    stop = "70600"
    trazos = ConnectionSpec.model_validate(
        {
            "id": "trazos",
            "node_id": "aguja-plasencia-de-jalon",
            "name": "Vía de prueba",
            "towards": "Cabañas de Ebro",
            "to_node_id": "cabanas-de-ebro",
            "towards_back": "la aguja de Plasencia de Jalón",
            "status": "no_cargada",
            "sketch": [[-1.2208949, 41.7020179], [-1.1684037, 41.7883119]],
        }
    )
    ramal = lineas["enlace-cambiador-plasencia-de-jalon"]
    otras = [
        replace(x, spec=x.spec.model_copy(update={"connections": [trazos]})) if x is ramal else x
        for x in lineas.values()
    ]
    exits = ["castejon-de-ebro"]
    via: list[dict[str, str]] = [
        {
            "line": "zaragoza-castejon-logrono",
            "node": "castejon-de-ebro",
            "connection_after": "trazos",
        },
        {"line": "enlace-cambiador-plasencia-de-jalon", "node": "aguja-plasencia-de-jalon"},
        {"line": "lav-madrid-barcelona", "node": "bif-plasencia-de-jalon"},
    ]
    legs = via_legs(stop, StopMapping.model_validate({"exits": exits, "via": via}), otras)
    assert not isinstance(legs, str)
    assert legs[0].end.id == "cabanas-de-ebro"
    with pytest.raises(ValidationError):
        StopMapping.model_validate({"exits": exits, "via": via[:1]})
    for pasos in (
        [via[0] | {"connection_after": "otra"}, *via[1:]],
        [via[0], via[1] | {"node": "zaragoza-delicias"}, via[2]],
    ):
        fallo = StopMapping.model_validate({"exits": exits, "via": pasos})
        assert isinstance(via_legs(stop, fallo, otras), str)
