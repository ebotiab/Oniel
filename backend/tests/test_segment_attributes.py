"""Atributos de tramo por secciones: declaración, reparto a los tramos, cobertura y validación."""

from __future__ import annotations

import datetime as dt
import json
from pathlib import Path
from typing import Any

import pytest
from conftest import CONV_SPEC, DATA_DIR, JAEN_SPEC, MZCR_SPEC, SOURCES, SPEC, SPECS
from pydantic import ValidationError

from oniel.domain.attributes import (
    ATTRIBUTE_RULES,
    BLOQUEO,
    MANDO,
    MAX_SPEED,
    PROTECCION_TREN,
    SIN_DATO_PUBLICADO,
    AttributeValue,
)
from oniel.network.build import BuiltNetwork, build_network, distribute_attributes
from oniel.network.spec import AttributeSection, NetworkSpec, load_network_spec
from oniel.validate import validate_attributes

SIGNALLING = (PROTECCION_TREN, BLOQUEO, MANDO)
DR = "adif-declaracion-red-2026-mapas"


def _with(spec: NetworkSpec, sections: list[AttributeSection], **line: Any) -> NetworkSpec:
    """La misma línea con otras secciones de atributo y, si se dan, otros campos de línea.

    La señalización de la línea se conserva: es obligatoria y estas pruebas no tratan de ella.
    """
    declared = {s.attribute for s in sections}
    kept = [
        s
        for s in spec.attribute_sections
        if s.attribute in SIGNALLING and s.attribute not in declared
    ]
    return spec.model_copy(
        update={"attribute_sections": [*sections, *kept], "line": spec.line.model_copy(update=line)}
    )


def _section(
    attribute: str, from_node: str, to_node: str, value: Any, **more: Any
) -> AttributeSection:
    return AttributeSection(
        attribute=attribute, from_node=from_node, to_node=to_node, value=value, **more
    )


def _ids(built: BuiltNetwork) -> list[str]:
    return [s.id.split(":", 1)[1] for s in built.segments]


def test_a_section_gives_its_value_to_the_segments_between_its_nodes(
    spec: NetworkSpec, built: BuiltNetwork
) -> None:
    section = _section(
        "senalizacion",
        "ciudad-real",
        "cordoba",
        "lzb",
        source_id="adif-declaracion-red",
        checked_on=dt.date(2026, 11, 12),
    )
    attributes = distribute_attributes(_with(spec, [section]), built.nodes)
    assert len(attributes) == len(built.segments)
    inside = [
        i
        for i, s in enumerate(built.segments)
        if built.node("ciudad-real").km <= s.km_from and s.km_to <= built.node("cordoba").km
    ]
    assert inside and len(inside) < len(built.segments)
    for i, values in enumerate(attributes):
        if i in inside:
            assert values["senalizacion"] == AttributeValue(
                "lzb", "adif-declaracion-red", dt.date(2026, 11, 12)
            )
        else:
            assert "senalizacion" not in values


def test_a_section_reads_the_same_in_either_direction(
    spec: NetworkSpec, built: BuiltNetwork
) -> None:
    forwards = distribute_attributes(
        _with(spec, [_section("catenaria", "ciudad-real", "cordoba", "bca")]), built.nodes
    )
    backwards = distribute_attributes(
        _with(spec, [_section("catenaria", "cordoba", "ciudad-real", "bca")]), built.nodes
    )
    assert forwards == backwards


def test_the_line_value_fills_what_no_section_declares(
    spec: NetworkSpec, built: BuiltNetwork
) -> None:
    section = _section("tracks", "ciudad-real", "puertollano", 1, source_id="una-fuente")
    attributes = distribute_attributes(_with(spec, [section], tracks=2), built.nodes)
    values = {
        segment_id: a["tracks"] for segment_id, a in zip(_ids(built), attributes, strict=True)
    }
    assert values["ciudad-real:puertollano"] == AttributeValue(1, "una-fuente")
    # el valor de la línea no tiene fuente propia
    assert values["madrid-puerta-de-atocha:bif-los-gavilanes"] == AttributeValue(2)
    assert sum(1 for v in values.values() if v.value == 1) == 1


def test_a_required_attribute_must_cover_every_segment(
    spec: NetworkSpec, built: BuiltNetwork
) -> None:
    partial = _with(spec, [_section("tracks", "ciudad-real", "cordoba", 2)], tracks=None)
    with pytest.raises(ValueError, match="«tracks» no cubre el tramo") as error:
        distribute_attributes(partial, built.nodes)
    assert "madrid-puerta-de-atocha" in str(error.value)
    assert "ciudad-real–" not in str(error.value)
    # con secciones que cubren la línea entera no hace falta el valor de la línea
    first, last = built.nodes[0].spec.id, built.nodes[-1].spec.id
    whole = _with(spec, [_section("tracks", first, last, 2)], tracks=None)
    assert all(a["tracks"].value == 2 for a in distribute_attributes(whole, built.nodes))


def test_an_optional_attribute_may_cover_only_part_of_the_line(
    spec: NetworkSpec, built: BuiltNetwork
) -> None:
    attributes = distribute_attributes(
        _with(spec, [_section("radio", "ciudad-real", "cordoba", "ctc")]), built.nodes
    )
    assert 0 < sum(1 for a in attributes if "radio" in a) < len(attributes)


def test_two_sections_of_the_same_attribute_cannot_overlap(
    spec: NetworkSpec, built: BuiltNetwork
) -> None:
    overlapping = _with(
        spec,
        [
            _section("radio", "ciudad-real", "cordoba", "ctc"),
            _section("radio", "puertollano", "sevilla-santa-justa", "local"),
        ],
    )
    with pytest.raises(ValueError, match="dos secciones de «radio» se pisan"):
        distribute_attributes(overlapping, built.nodes)
    # dos atributos distintos sí pueden cubrir los mismos tramos, y dos secciones, tocarse
    touching = _with(
        spec,
        [
            _section("radio", "ciudad-real", "cordoba", "ctc"),
            _section("radio", "cordoba", "sevilla-santa-justa", "local"),
            _section("catenaria", "puertollano", "sevilla-santa-justa", "bca"),
        ],
    )
    attributes = distribute_attributes(touching, built.nodes)
    assert {a["radio"].value for a in attributes if "radio" in a} == {"ctc", "local"}


def _raw(path: Path = CONV_SPEC) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))  # type: ignore[no-any-return]


def test_sections_are_checked_when_the_spec_is_read() -> None:
    raw = _raw()
    raw["attribute_sections"][0]["to_node"] = "no-existe"
    with pytest.raises(ValidationError, match="nodo desconocido no-existe"):
        NetworkSpec.model_validate(raw)
    raw = _raw()
    raw["attribute_sections"][0]["value"] = "una"
    with pytest.raises(ValidationError, match="el atributo es de tipo int"):
        NetworkSpec.model_validate(raw)
    raw = _raw()
    raw["attribute_sections"][0]["to_node"] = raw["attribute_sections"][0]["from_node"]
    with pytest.raises(ValidationError, match="empieza y termina en el mismo nodo"):
        NetworkSpec.model_validate(raw)
    raw = _raw()
    raw["attribute_sections"][0]["tracks"] = 1
    with pytest.raises(ValidationError):
        NetworkSpec.model_validate(raw)


def test_the_old_track_sections_are_rejected_instead_of_ignored() -> None:
    raw = _raw()
    raw["track_sections"] = [
        {"from_node": s["from_node"], "to_node": s["to_node"], "tracks": s["value"]}
        for s in raw.pop("attribute_sections")
    ]
    with pytest.raises(ValidationError, match="track_sections ya no existe"):
        NetworkSpec.model_validate(raw)


def test_every_loaded_line_declares_its_tracks_with_a_source_where_they_change() -> None:
    for path in SPECS:
        loaded = load_network_spec(path)
        net = build_network(loaded, DATA_DIR)
        assert all(isinstance(s.attributes["tracks"].value, int) for s in net.segments)
        for segment in net.segments:
            value = segment.attributes["tracks"]
            if value.value != loaded.line.tracks or path == MZCR_SPEC:
                assert value.source_id and value.checked_on
    # la alta velocidad es de vía doble entera, por el valor de la línea
    lav = build_network(load_network_spec(SPEC), DATA_DIR)
    assert {s.tracks for s in lav.segments} == {2}


def test_validate_reports_coverage_and_unregistered_sources(tmp_path: Path) -> None:
    report = validate_attributes(SPECS, SOURCES, DATA_DIR)
    assert report["problems"] == []
    by_line = {line["line"]: line for line in report["attributes"]}
    granada = by_line["lav-antequera-granada"]
    for line in by_line.values():
        covered = dict(line["covered_segments"])
        # el ancho solo se declara donde no es el de la línea: el mixto del paso por Loja, de la
        # entrada a Granada, de la entrada a Murcia desde El Reguerón, de la llegada a Ourense y de
        # la variante de Pajares hasta Campomanes y, en la línea de Valencia
        # a Camp de Tarragona, el mixto hasta Castelló (18 tramos) y el estándar del último, que
        # además va a otra tensión
        other = {
            "enlace-cambiador-plasencia-de-jalon": 3,
            "enlace-espeluy": 1,
            "bilbao-pasaia": 63,
            "pasaia-frontera-bidasoa": 15,
            "enlace-pasillo-verde": 3,
            "enlace-tunel-sol": 2,
            "villalba-segovia": 14,
            "torralba-soria": 6,
            "valladolid-burgos": 12,
            "venta-de-banos-palencia": 3,
            "ramal-magaz": 2,
            "palencia-leon": 19,
            "enlace-cambiador-villamuriel": 4,
            "enlace-cambiador-burgos": 4,
            "enlace-cambiador-vilecha": 2,
            "enlace-cambiador-clasificacion": 2,
            "enlace-quintana-raneros": 3,
            "villabona-aviles": 4,
            "astorga-ponferrada": 13,
            "ponferrada-monforte": 15,
            "monforte-ourense": 7,
            "monforte-lugo-coruna": 29,
            "betanzos-ferrol": 10,
            "ourense-vigo-guixar": 21,
            "angueira-vilagarcia": 5,
            "faxil-san-amaro": 2,
            "arcade-redondela": 6,
            "conv-ourense-santiago": 7,
            "medina-zamora-sanabria": 1,
            "caceres-valencia-de-alcantara": 4,
            "merida-zafra-los-rosales": 17,
            "zafra-huelva": 12,
            "cordoba-sevilla-convencional": 12,
            "ciudad-real-puertollano-merida": 22,
            "utrera-osuna-bobadilla": 15,
            "bobadilla-el-chorro-malaga": 6,
            "ferrol-ribadeo": 51,
            "ribadeo-pravia": 35,
            "pravia-trubia": 9,
            "oviedo-trubia": 9,
            "oviedo-llanes-santander": 53,
            "santander-bilbao-concordia": 38,
            "asuncion-aranguren": 50,
            "xativa-alcoi": 11,
            "bobadilla-ronda-algeciras": 15,
            "antequera-av-las-maravillas": 6,
            "enlace-cambiador-antequera": 2,
            "enlace-cambiador-majarabique": 3,
            "moreda-guadix-almeria": 9,
            "enlace-moreda": 1,
            "murcia-cartagena": 4,
            "alicante-elx-murcia": 13,
            "chinchilla-murcia": 8,
            "rampa-pajares": 9,
            "guillarei-tui": 3,
            "enlace-guillarei": 1,
            "guadalajara-casetas": 35,
            "madrid-guadalajara": 6,
            "enlace-cambiador-zaragoza": 2,
            "lav-antequera-granada": 3,
            "lav-monforte-murcia": 2,
            "lav-olmedo-ourense": 2,
            "leon-oviedo-gijon": 2,
            "valencia-castello-tarragona": 19,
            "lav-zaragoza-huesca": 2,
            "canfranc-huesca": 1,
            # el tercer carril de Girona a Vilamalla
            "barcelona-girona-portbou": 7,
            "enlace-principe-pio-pinar": 8,
            "avila-salamanca": 15,
            "medina-del-campo-salamanca": 11,
            "enlace-medina-av-salamanca": 2,
        }
        assert covered.pop("gauge", None) == other.get(line["line"])
        # la electrificación solo se declara donde no es la de la línea: ese último tramo de la
        # línea de Valencia a Camp de Tarragona y, en la convencional de Extremadura, de la
        # bifurcación Planetario a Humanes, tres tramos con catenaria en una línea sin electrificar,
        # y los tres de la variante de Pajares, a 25 kV en una línea a 3 kV
        wired = {
            "enlace-cambiador-plasencia-de-jalon": 3,
            "enlace-espeluy": 1,
            "bilbao-pasaia": 63,
            "pasaia-frontera-bidasoa": 15,
            "la-isla-san-nicolas": 7,
            "enlace-pasillo-verde": 3,
            "enlace-tunel-sol": 2,
            "villalba-segovia": 14,
            "torralba-soria": 6,
            "valladolid-burgos": 12,
            "venta-de-banos-palencia": 3,
            "ramal-magaz": 2,
            "palencia-leon": 19,
            "enlace-cambiador-villamuriel": 4,
            "enlace-cambiador-burgos": 4,
            "enlace-cambiador-vilecha": 2,
            "enlace-cambiador-clasificacion": 2,
            "enlace-quintana-raneros": 3,
            "villabona-aviles": 4,
            "astorga-ponferrada": 13,
            "ponferrada-monforte": 15,
            "monforte-ourense": 7,
            "monforte-lugo-coruna": 29,
            "betanzos-ferrol": 10,
            "ourense-vigo-guixar": 21,
            "angueira-vilagarcia": 5,
            "faxil-san-amaro": 2,
            "arcade-redondela": 6,
            "conv-ourense-santiago": 7,
            "medina-zamora-sanabria": 16,
            "caceres-valencia-de-alcantara": 4,
            "merida-zafra-los-rosales": 17,
            "zafra-huelva": 12,
            "cordoba-sevilla-convencional": 12,
            "ciudad-real-puertollano-merida": 22,
            "utrera-osuna-bobadilla": 15,
            "bobadilla-el-chorro-malaga": 6,
            "ferrol-ribadeo": 51,
            "ribadeo-pravia": 35,
            "pravia-trubia": 9,
            "oviedo-trubia": 9,
            "oviedo-llanes-santander": 53,
            "santander-bilbao-concordia": 38,
            "asuncion-aranguren": 50,
            "xativa-alcoi": 11,
            "bobadilla-ronda-algeciras": 15,
            "antequera-av-las-maravillas": 6,
            "enlace-cambiador-antequera": 2,
            "enlace-cambiador-majarabique": 3,
            "moreda-guadix-almeria": 9,
            "enlace-moreda": 1,
            "murcia-cartagena": 4,
            "alicante-elx-murcia": 12,
            "chinchilla-murcia": 8,
            "rampa-pajares": 9,
            "lav-olmedo-ourense": 1,
            "guillarei-tui": 3,
            "enlace-guillarei": 1,
            "guadalajara-casetas": 35,
            "madrid-guadalajara": 6,
            "zaragoza-teruel-sagunt": 40,
            "canfranc-huesca": 1,
            "enlace-cambiador-zaragoza": 2,
            "valencia-castello-tarragona": 1,
            "enlace-jesus-joaquin-sorolla": 1,
            "madrid-plasencia": 3,
            "avila-salamanca": 10,
            "medina-del-campo-salamanca": 11,
            "enlace-medina-av-salamanca": 2,
            "leon-oviedo-gijon": 3,
            # la salida de Ourense, a 3 kV
            "lav-ourense-santiago": 1,
            # Vitoria–Irún declara la procedencia de la tensión en todo su recorrido.
            "vitoria-irun": 20,
            "enlace-principe-pio-pinar": 8,
        }
        assert covered.pop("electrification", None) == wired.get(line["line"])
        # la velocidad declarada es opcional: tres tramos de la alta velocidad de Barcelona,
        # uno de la convencional de Extremadura, el de Oropesa de Toledo a Navalmoral de la Mata,
        # el de León a la bifurcación Pajares, los seis de Sevilla a Utrera, del mapa 3, y el de
        # Tardienta a Huesca
        declared_speed = {
            "lav-monforte-murcia": 1,
            "la-isla-san-nicolas": 7,
            "enlace-bif-la-isla": 1,
            "enlace-pasillo-verde": 3,
            "enlace-tunel-sol": 2,
            "villalba-segovia": 14,
            "torralba-soria": 6,
            "valladolid-burgos": 12,
            "venta-de-banos-palencia": 3,
            "ramal-magaz": 2,
            "palencia-leon": 18,
            "enlace-cambiador-villamuriel": 3,
            "enlace-cambiador-burgos": 2,
            "enlace-quintana-raneros": 3,
            "villabona-aviles": 4,
            "astorga-ponferrada": 13,
            "ponferrada-monforte": 15,
            "monforte-ourense": 7,
            "monforte-lugo-coruna": 29,
            "betanzos-ferrol": 10,
            "ourense-vigo-guixar": 21,
            "angueira-vilagarcia": 5,
            "faxil-san-amaro": 2,
            "arcade-redondela": 6,
            "conv-ourense-santiago": 7,
            "medina-zamora-sanabria": 1,
            "guillarei-tui": 3,
            "enlace-guillarei": 1,
            "guadalajara-casetas": 35,
            "madrid-guadalajara": 6,
            "lleida-valls-sant-vicenc": 18,
            "la-plana-reus": 3,
            "reus-bif-vila-seca": 1,
            "zaragoza-delicias-miraflores": 3,
            "miraflores-caspe-reus": 23,
            "miraflores-tardienta-lleida": 15,
            "sant-vicenc-vilafranca": 6,
            "tortosa-l-aldea": 2,
            "salou-tarragona": 1,
            "portbou-iberico": 1,
            "portbou-estandar": 1,
            "lleida-la-pobla": 11,
            "bilbao-pasaia": 59,
            "pasaia-frontera-bidasoa": 15,
            "badajoz-elvas": 1,
            "enlace-blancales-yeles": 1,
            "enlace-perales-del-rio": 1,
            "enlace-grisen": 1,
            "enlace-jesus-joaquin-sorolla": 2,
            "llers-frontera-pertus": 2,  # límite comercial de la declaración de red de LFP
            "lav-madrid-barcelona": 4,
            "burgos-miranda-vitoria": 2,
            "logrono-miranda": 2,
            "madrid-plasencia": 1,
            "leon-oviedo-gijon": 6,
            "variante-olloniego": 1,
            "villallana-ujo": 1,
            "sevilla-cadiz": 6,
            "lav-zaragoza-huesca": 3,
            "canfranc-huesca": 17,
            "zaragoza-teruel-sagunt": 40,
            # mapa 3, incluidas las dos entradas en Huelva-Mercancías
            "sevilla-huelva": 13,
            "zafra-huelva": 12,
            "cordoba-sevilla-convencional": 12,
            "ciudad-real-puertollano-merida": 22,
            "utrera-osuna-bobadilla": 11,
            # El límite de 155 km/h del tramo común se declara en la línea de Osuna.
            "antequera-av-las-maravillas": 3,
            "moreda-guadix-almeria": 8,
            "enlace-moreda": 1,
            "murcia-cartagena": 4,
            "alicante-elx-murcia": 11,
            "chinchilla-murcia": 8,
            "rampa-pajares": 9,
            "bobadilla-el-chorro-malaga": 5,
            "ferrol-ribadeo": 51,
            "ribadeo-pravia": 35,
            "pravia-trubia": 9,
            "oviedo-trubia": 8,
            "oviedo-llanes-santander": 53,
            "santander-bilbao-concordia": 38,
            "asuncion-aranguren": 34,
            # los dos enlaces que acaban con unos metros de vía de la línea vecina
            "enlace-soto-de-cerrato": 1,
            "enlace-aljucen-la-garrovilla": 1,
            "alcazar-albacete": 1,
            "enlace-la-encina-caudete": 1,
            "enlace-principe-pio-pinar": 8,
        }
        assert covered.pop("max_speed_kmh", None) == declared_speed.get(line["line"])
        assert covered == dict.fromkeys(
            ["bloqueo", "mando", "proteccion_tren", "tracks"], line["segments"]
        )
    assert granada["sections"] == 4 + 3 + 1
    # dos de vía única, seis de bloqueo, una de protección del tren y una de mando
    assert by_line["convencional-madrid-alcazar-cordoba"]["sections"] == 12

    # sin el valor de la línea, las dos secciones de vía única no cubren la convencional
    raw = _raw()
    del raw["line"]["tracks"]
    raw["attribute_sections"] = [
        s for s in raw["attribute_sections"] if not (s["attribute"] == "tracks" and s["value"] == 2)
    ]
    raw["attribute_sections"][0]["source_id"] = "fuente-que-no-existe"
    raw["nodes"][0]["source_id"] = "fuente-de-estacion-desconocida"
    broken = tmp_path / "convencional.json"
    broken.write_text(json.dumps(raw), encoding="utf-8")
    problems = validate_attributes([broken], SOURCES, DATA_DIR)["problems"]
    assert any("fuente no registrada (fuente-de-estacion-desconocida)" in p for p in problems)
    assert any("fuente no registrada (fuente-que-no-existe)" in p for p in problems)
    assert any("«tracks» no cubre el tramo" in p for p in problems)


def test_la_tramificacion_no_es_fuente_de_velocidad_ni_de_senalizacion() -> None:
    for path in SPECS:
        for section in load_network_spec(path).attribute_sections:
            if section.attribute in (*SIGNALLING, MAX_SPEED):
                assert section.source_id != "adif-tramos-v68", (path.name, section)


def test_every_segment_of_every_loaded_line_has_its_signalling_with_source_and_date() -> None:
    for path in SPECS:
        net = build_network(load_network_spec(path), DATA_DIR)
        for segment in net.segments:
            for attribute in SIGNALLING:
                value = segment.attributes[attribute]
                assert value.value in (ATTRIBUTE_RULES[attribute].values or ())
                # la prolongación a Málaga se leyó en el mapa un día después que el resto, y las
                # líneas de Valladolid a León y de Olmedo a Ourense, dos, y la de Venta de Baños a
                # Burgos, tres
                # líneas de Valladolid a León y de Olmedo a Ourense, dos, y la de León a Gijón, tres;
                # la de Burgos a Vitoria, cinco, y las dos de Galicia y la de Sevilla a Cádiz, seis;
                # la de Madrid a Valladolid por Ávila, siete
                source = (
                    "osm-relation-13489217"
                    if net.spec.line.id == "enlace-principe-pio-pinar"
                    and attribute == "proteccion_tren"
                    else DR
                )
                if (
                    net.spec.line.id == "medina-del-campo-salamanca"
                    and attribute != "proteccion_tren"
                ):
                    source = "adif-capacidad-medina-salamanca"
                if (
                    net.spec.line.id == "enlace-medina-av-salamanca"
                    and segment.from_node.spec.kind == "cambiador"
                ):
                    source = "fomento-puesta-servicio-188"
                if net.spec.line.id == "madrid-guadalajara":
                    assert value.checked_on == dt.date(2026, 12, 17)
                    assert value.source_id == DR
                    assert (
                        value.value
                        == {"proteccion_tren": "asfa", "bloqueo": "bab", "mando": "ctc"}[attribute]
                    )
                    continue
                if net.spec.line.id == "guadalajara-casetas":
                    assert value.checked_on == dt.date(2026, 12, 17)
                    assert value.source_id == DR
                    if attribute == "bloqueo":
                        assert value.value in {"blad", "bad", "bau", "bab"}
                    else:
                        assert value.value == {"proteccion_tren": "asfa", "mando": "ctc"}[attribute]
                    continue
                if net.spec.line.id in {
                    "valladolid-burgos",
                    "venta-de-banos-palencia",
                    "ramal-magaz",
                    "palencia-leon",
                }:
                    assert value.checked_on == dt.date(2026, 12, 17)
                    assert value.source_id == DR
                    assert (
                        value.value
                        == {
                            "proteccion_tren": "asfa",
                            "bloqueo": "bau" if segment.tracks == 1 else "bab",
                            "mando": "ctc",
                        }[attribute]
                    )
                    continue
                if net.spec.line.id == "villabona-aviles":
                    assert value.checked_on == dt.date(2026, 12, 17)
                    assert value.source_id == "transportes-villabona-2026"
                    assert (
                        value.value
                        == {
                            "proteccion_tren": "asfa",
                            "bloqueo": "bau" if segment.tracks == 1 else "bab",
                            "mando": "ctc",
                        }[attribute]
                    )
                    continue
                if net.spec.line.id in {
                    "angueira-vilagarcia",
                    "faxil-san-amaro",
                    "arcade-redondela",
                    "conv-ourense-santiago",
                }:
                    assert value.checked_on == dt.date(2026, 12, 18)
                    portela = net.spec.line.id == "faxil-san-amaro"
                    assert value.source_id == (
                        "adif-828-puesta-ertms"
                        if portela and attribute == "proteccion_tren"
                        else "adif-declaracion-red-2026-mapas"
                    )
                    assert (
                        value.value
                        == {
                            "proteccion_tren": "ertms_n1" if portela else "asfa",
                            "mando": "sin_dato_publicado" if portela else "ctc",
                            "bloqueo": "sin_dato_publicado" if portela else "bau",
                        }[attribute]
                    )
                    continue
                if net.spec.line.id == "bobadilla-ronda-algeciras":
                    assert value.checked_on == dt.date(2026, 12, 18)
                    norte = segment.from_node.spec.id in {
                        "bobadilla",
                        "campillos",
                        "almargen-canete-la-real",
                        "setenil",
                    }
                    ministerio = "transportes-equipamiento-420"
                    control = "adif-bloqueo-bobadilla-ronda" if norte else ministerio
                    assert (value.value, value.source_id) == {
                        PROTECCION_TREN: ("asfa", ministerio),
                        BLOQUEO: ("bt" if norte else "bau", control),
                        MANDO: ("sin_ctc" if norte else "ctc", control),
                    }[attribute]
                    continue
                if net.spec.line.id == "xativa-alcoi":
                    assert value.checked_on == dt.date(2026, 12, 18)
                    assert (value.value, value.source_id) == {
                        PROTECCION_TREN: ("asfa", "adif-asfa-xativa-alcoi"),
                        BLOQUEO: ("blau", "gobierno-bloqueo-xativa-alcoi"),
                        MANDO: ("sin_ctc", "gobierno-bloqueo-xativa-alcoi"),
                    }[attribute]
                    continue
                if net.spec.line.id == "asuncion-aranguren":
                    assert value.checked_on == dt.date(2026, 12, 18)
                    if attribute == PROTECCION_TREN:
                        assert (value.value, value.source_id) == (
                            "asfa",
                            "adif-asfa-santander-bilbao",
                        )
                    else:
                        assert attribute in {BLOQUEO, MANDO}
                        assert value.source_id in {
                            "adif-bloqueo-leon-guardo",
                            "adif-790-actuaciones-2027",
                            "adif-mapa-7-ancho-metrico",
                        }
                    continue
                if net.spec.line.id == "santander-bilbao-concordia":
                    assert value.checked_on == dt.date(2026, 12, 18)
                    if attribute == PROTECCION_TREN:
                        assert (value.value, value.source_id) == (
                            "asfa",
                            "adif-asfa-santander-bilbao",
                        )
                    else:
                        assert attribute in {BLOQUEO, MANDO}
                        assert (value.value, value.source_id) == (
                            "sin_dato_publicado",
                            "adif-mapa-7-ancho-metrico",
                        )
                    continue
                if net.spec.line.id == "oviedo-llanes-santander":
                    assert value.checked_on == dt.date(2026, 12, 18)
                    if attribute == PROTECCION_TREN:
                        assert (value.value, value.source_id) == (
                            "asfa",
                            "adif-asfa-oviedo-santander",
                        )
                    elif (
                        net.node("infiesto-apeadero").km
                        <= segment.km_from
                        < net.node("cabezon-de-la-sal").km
                    ):
                        assert value.source_id == "adif-bloqueo-infiesto-cabezon"
                        assert value.value == {BLOQUEO: "bt", MANDO: "sin_ctc"}[attribute]
                    elif segment.km_from == net.node("puente-san-miguel").km:
                        assert value.source_id == "transportes-telemandos-torrelavega"
                        assert value.value == {BLOQUEO: "bau", MANDO: "ctc"}[attribute]
                    else:
                        assert value.value == "sin_dato_publicado"
                        assert value.source_id == (
                            "adif-seguridad-cabezon-torrelavega"
                            if segment.km_from == net.node("cabezon-de-la-sal").km
                            else "adif-mapa-7-ancho-metrico"
                        )
                    continue
                if net.spec.line.id in {"ribadeo-pravia", "pravia-trubia", "oviedo-trubia"}:
                    assert value.checked_on == dt.date(2026, 12, 18)
                    if attribute == PROTECCION_TREN:
                        assert value.value == "asfa"
                        assert value.source_id == "osm-relation-2063423"
                    elif (
                        net.spec.line.id == "ribadeo-pravia"
                        and segment.km_from < net.node("cudillero").km
                    ):
                        assert value.source_id == "adif-seguridad-ribadeo-cudillero"
                        assert value.value == {BLOQUEO: "bt", MANDO: "sin_ctc"}[attribute]
                    else:
                        assert value.value == "sin_dato_publicado"
                        assert value.source_id == "adif-mapa-7-ancho-metrico"
                    continue
                if net.spec.line.id == "ferrol-ribadeo":
                    assert value.checked_on == dt.date(2026, 12, 18)
                    oeste = segment.km_from < net.node("ortigueira").km
                    if oeste:
                        assert value.source_id == (
                            "adif-primera-fase-ferrol"
                            if attribute == PROTECCION_TREN
                            else "adif-automatizacion-ferrol-ortigueira"
                        )
                    else:
                        assert value.source_id == "adif-seguridad-ortigueira-ribadeo"
                    assert (
                        value.value
                        == {
                            PROTECCION_TREN: "asfa",
                            BLOQUEO: "bau" if oeste else "bt",
                            MANDO: "ctc" if oeste else "sin_ctc",
                        }[attribute]
                    )
                    continue
                if net.spec.line.id == "bobadilla-el-chorro-malaga":
                    assert value.checked_on == dt.date(2026, 12, 18)
                    assert value.source_id == DR
                    via_unica = segment.km_from < net.node("enlace-los-prados").km
                    assert (
                        value.value
                        == {
                            PROTECCION_TREN: "asfa",
                            BLOQUEO: "bau" if via_unica else "bab",
                            MANDO: "ctc",
                        }[attribute]
                    )
                    continue
                if net.spec.line.id in {"variante-olloniego", "villallana-ujo"}:
                    assert value.checked_on == dt.date(2026, 12, 19)
                    assert value.source_id == DR
                    assert (
                        value.value
                        == {PROTECCION_TREN: "asfa", BLOQUEO: "bab", MANDO: "ctc"}[attribute]
                    )
                    continue
                if net.spec.line.id == "rampa-pajares":
                    assert value.checked_on == dt.date(2026, 12, 19)
                    assert value.source_id == DR
                    bloqueo = "bab" if segment.from_node.spec.id == "bif-pajares" else "bau"
                    assert (
                        value.value
                        == {PROTECCION_TREN: "asfa", BLOQUEO: bloqueo, MANDO: "ctc"}[attribute]
                    )
                    continue
                if net.spec.line.id == "chinchilla-murcia":
                    assert value.checked_on == dt.date(2026, 12, 19)
                    assert value.source_id == DR
                    origen = segment.from_node.spec.id
                    bloqueo = {
                        "bif-chinchilla": "bau",
                        "fin-catenaria-chinchilla": "bau",
                        "agramon": "bau",
                        "murcia-mercancias": "bab",
                    }.get(origen, "blau")
                    assert (
                        value.value
                        == {PROTECCION_TREN: "asfa", BLOQUEO: bloqueo, MANDO: "ctc"}[attribute]
                    )
                    continue
                if net.spec.line.id == "alicante-elx-murcia":
                    assert value.checked_on == dt.date(2026, 12, 19)
                    assert value.source_id == DR
                    assert (
                        value.value
                        == {PROTECCION_TREN: "asfa", BLOQUEO: "bau", MANDO: "ctc"}[attribute]
                    )
                    continue
                if net.spec.line.id == "murcia-cartagena":
                    assert value.checked_on == dt.date(2026, 12, 19)
                    assert value.source_id == DR
                    assert (
                        value.value
                        == {PROTECCION_TREN: "asfa", BLOQUEO: "blau", MANDO: "ctc"}[attribute]
                    )
                    continue
                if net.spec.line.id in {"moreda-guadix-almeria", "enlace-moreda"}:
                    assert value.checked_on == dt.date(2026, 12, 18)
                    assert value.source_id == (
                        DR
                        if net.spec.line.id == "enlace-moreda"
                        else "transportes-equipamiento-410"
                    )
                    assert (
                        value.value
                        == {PROTECCION_TREN: "asfa", BLOQUEO: "bau", MANDO: "ctc"}[attribute]
                    )
                    continue
                if net.spec.line.id == "enlace-cambiador-majarabique":
                    assert value.checked_on == dt.date(2026, 12, 19)
                    assert (value.value, value.source_id) == ("sin_dato_publicado", DR)
                    continue
                if net.spec.line.id == "enlace-cambiador-antequera":
                    assert value.checked_on == dt.date(2026, 12, 18)
                    assert (value.value, value.source_id) == ("sin_dato_publicado", DR)
                    continue
                if net.spec.line.id == "antequera-av-las-maravillas":
                    assert value.checked_on == dt.date(2026, 12, 18)
                    nuevo = segment.km_from >= net.node("bif-las-maravillas").km
                    assert value.source_id == ("adif-puesta-servicio-468" if nuevo else DR)
                    assert (
                        value.value
                        == {PROTECCION_TREN: "asfa", BLOQUEO: "bau", MANDO: "ctc"}[attribute]
                    )
                    continue
                if net.spec.line.id == "utrera-osuna-bobadilla":
                    assert value.checked_on == dt.date(2026, 12, 18)
                    assert value.source_id == DR
                    interior = (
                        net.node("arahal").km <= segment.km_from < net.node("fuente-de-piedra").km
                    )
                    assert (
                        value.value
                        == {
                            PROTECCION_TREN: "asfa",
                            BLOQUEO: "blau" if interior else "bau",
                            MANDO: "sin_ctc" if interior else "ctc",
                        }[attribute]
                    )
                    continue
                if net.spec.line.id == "ciudad-real-puertollano-merida":
                    assert value.checked_on == dt.date(2026, 12, 18)
                    assert value.source_id == DR
                    hasta_poblete = segment.km_to <= net.node("bif-poblete").km
                    telefonico = (
                        net.node("brazatortas-veredas").km
                        <= segment.km_from
                        < net.node("villanueva-de-la-serena").km
                    )
                    assert (
                        value.value
                        == {
                            PROTECCION_TREN: "asfa",
                            BLOQUEO: "bau" if hasta_poblete else "bt" if telefonico else "blau",
                            MANDO: "sin_ctc" if telefonico else "ctc",
                        }[attribute]
                    )
                    continue
                if net.spec.line.id == "cordoba-sevilla-convencional":
                    assert value.checked_on == dt.date(2026, 12, 18)
                    assert value.source_id == DR
                    por_lora = segment.km_to <= net.node("lora-del-rio").km
                    assert (
                        value.value
                        == {
                            PROTECCION_TREN: "asfa",
                            BLOQUEO: "bau" if por_lora else "bab",
                            MANDO: "ctc",
                        }[attribute]
                    )
                    continue
                if net.spec.line.id == "zafra-huelva":
                    assert value.checked_on == dt.date(2026, 12, 18)
                    assert value.source_id == DR
                    assert (
                        value.value
                        == {PROTECCION_TREN: "sin_dato_publicado", BLOQUEO: "bt", MANDO: "sin_ctc"}[
                            attribute
                        ]
                    )
                    continue
                if net.spec.line.id == "merida-zafra-los-rosales":
                    hasta_zafra = segment.km_to <= net.node("zafra").km
                    assert value.checked_on == dt.date(2026, 12, 18)
                    assert value.source_id == DR
                    assert (
                        value.value
                        == {
                            PROTECCION_TREN: "asfa" if hasta_zafra else "sin_dato_publicado",
                            BLOQUEO: "blau" if hasta_zafra else "bt",
                            MANDO: "ctc" if hasta_zafra else "sin_ctc",
                        }[attribute]
                    )
                    continue
                if net.spec.line.id == "caceres-valencia-de-alcantara":
                    assert value.checked_on == dt.date(2026, 12, 18)
                    assert value.source_id == DR
                    assert (
                        value.value
                        == {
                            PROTECCION_TREN: "asfa",
                            BLOQUEO: "bt",
                            MANDO: "sin_ctc",
                        }[attribute]
                    )
                    continue
                if net.spec.line.id == "medina-zamora-sanabria":
                    mixto = segment.id == "lav-olmedo-ourense:aguja-zamora:bif-valorio"
                    # La sección común conserva la señalización de la 982.
                    fecha = dt.date(2026, 11, 14) if mixto else dt.date(2026, 12, 18)
                    assert value.checked_on == fecha
                    assert value.source_id == (
                        "osm-relation-6016396" if not mixto and attribute == PROTECCION_TREN else DR
                    )
                    assert (
                        value.value
                        == {
                            PROTECCION_TREN: "ertms_n2_asfa" if mixto else "asfa",
                            BLOQUEO: "bca" if mixto else "blau",
                            MANDO: "sin_dato_publicado" if mixto else "ctc",
                        }[attribute]
                    )
                    continue
                if net.spec.line.id in {"ourense-vigo-guixar", "guillarei-tui", "enlace-guillarei"}:
                    assert value.checked_on == dt.date(2026, 12, 18)
                    source_id = DR
                    protection = "asfa"
                    block = "bau" if segment.tracks == 1 else "bab"
                    control = "ctc"
                    if net.spec.line.id == "guillarei-tui":
                        if segment.from_node.spec.id == "tui":
                            protection = "sin_dato_publicado"
                            block = "blau"
                        elif attribute == "proteccion_tren":
                            source_id = "telice-guillarei-2024"
                    elif net.spec.line.id == "enlace-guillarei":
                        if attribute == "proteccion_tren":
                            source_id = "eixo-vigo-tui"
                        block = control = "sin_dato_publicado"
                    assert value.source_id == source_id
                    assert (
                        value.value
                        == {"proteccion_tren": protection, "bloqueo": block, "mando": control}[
                            attribute
                        ]
                    )
                    continue
                if net.spec.line.id in {"monforte-lugo-coruna", "betanzos-ferrol"}:
                    assert value.checked_on == dt.date(2026, 12, 18)
                    assert value.source_id == "adif-declaracion-red-2026-mapas"
                    assert (
                        value.value
                        == {"proteccion_tren": "asfa", "bloqueo": "blau", "mando": "ctc"}[attribute]
                    )
                    continue
                if net.spec.line.id in {"ponferrada-monforte", "monforte-ourense"}:
                    osm = (
                        "osm-800-sil"
                        if net.spec.line.id == "ponferrada-monforte"
                        else "osm-810-sil"
                    )
                    assert value.checked_on == dt.date(2026, 12, 17)
                    assert value.source_id == (
                        osm if attribute == "proteccion_tren" else "adif-declaracion-red-2026-mapas"
                    )
                    assert (
                        value.value
                        == {"proteccion_tren": "asfa", "bloqueo": "bau", "mando": "ctc"}[attribute]
                    )
                    continue
                if net.spec.line.id == "astorga-ponferrada":
                    assert value.checked_on == dt.date(2026, 12, 17)
                    assert value.source_id == (
                        "osm-800-astorga"
                        if attribute == "proteccion_tren"
                        else "adif-declaracion-red-2026-mapas"
                    )
                    assert (
                        value.value
                        == {
                            "proteccion_tren": "asfa",
                            "bloqueo": "bau",
                            "mando": "ctc",
                        }[attribute]
                    )
                    continue
                leon = {
                    "enlace-cambiador-vilecha": ("ertms_n2_asfa", {"504299528", "504299529"}),
                    "enlace-cambiador-clasificacion": ("asfa", {"610526639", "610526640"}),
                    "enlace-quintana-raneros": ("asfa", {"61887364"}),
                }
                if net.spec.line.id in leon:
                    assert value.checked_on == dt.date(2026, 12, 17)
                    if attribute == "proteccion_tren":
                        proteccion, vias = leon[net.spec.line.id]
                        assert value.value == proteccion
                        assert value.source_id in {"osm-nudo-leon-" + v for v in vias}
                    else:
                        assert value.value == "sin_dato_publicado" and value.source_id == DR
                    continue
                if net.spec.line.id == "enlace-cambiador-burgos":
                    assert value.checked_on == dt.date(2026, 12, 17)
                    lado_estandar = segment.from_node.spec.id in {
                        "burgos-rosa-manzano",
                        "salida-estandar-burgos",
                    }
                    if attribute == "proteccion_tren" and lado_estandar:
                        assert value.value == "ertms_n2"
                        assert value.source_id == "osm-cambiador-burgos-517026568"
                    else:
                        assert value.value == "sin_dato_publicado" and value.source_id == DR
                    continue
                if net.spec.line.id == "enlace-cambiador-villamuriel":
                    assert value.checked_on == dt.date(2026, 12, 17)
                    iberico = segment.id.endswith(":bif-villamuriel-de-cerrato")
                    if attribute == "proteccion_tren":
                        assert value.value == ("asfa" if iberico else "ertms_n2_asfa")
                        assert value.source_id == "osm-cambiador-villamuriel-" + (
                            "330561314" if iberico else "687462794"
                        )
                    else:
                        assert attribute in {"bloqueo", "mando"}
                        assert value.value == "sin_dato_publicado" and value.source_id == DR
                    continue
                if net.spec.line.id == "torralba-soria":
                    assert value.checked_on == dt.date(2026, 12, 17)
                    assert value.source_id == DR
                    assert (
                        value.value
                        == {"proteccion_tren": "asfa", "bloqueo": "blau", "mando": "sin_ctc"}[
                            attribute
                        ]
                    )
                    continue
                if net.spec.line.id == "villalba-segovia":
                    assert value.checked_on == dt.date(2026, 12, 17)
                    assert value.source_id == DR
                    assert (
                        value.value
                        == {"proteccion_tren": "asfa", "bloqueo": "bau", "mando": "ctc"}[attribute]
                    )
                    continue
                if net.spec.line.id == "enlace-cambiador-plasencia-de-jalon":
                    assert value.checked_on == dt.date(2026, 12, 20)
                    assert value.source_id == DR
                    assert value.value == "sin_dato_publicado"
                    continue
                if net.spec.line.id == "enlace-espeluy":
                    assert value.checked_on == dt.date(2026, 12, 20)
                    assert value.source_id == DR
                    assert (
                        value.value
                        == {"proteccion_tren": "asfa", "bloqueo": "bau", "mando": "ctc"}[attribute]
                    )
                    continue
                if net.spec.line.id == "enlace-tunel-sol":
                    assert value.checked_on == dt.date(2026, 12, 20)
                    assert value.source_id == DR
                    assert (
                        value.value
                        == {"proteccion_tren": "asfa", "bloqueo": "bab", "mando": "ctc"}[attribute]
                    )
                    continue
                if net.spec.line.id == "enlace-pasillo-verde":
                    assert value.checked_on == dt.date(2026, 12, 17)
                    if attribute == "proteccion_tren":
                        assert value.source_id == "osm-relation-13489217"
                        assert value.value == "asfa"
                    else:
                        assert value.source_id == DR
                        assert value.value == "sin_dato_publicado"
                    continue
                if net.spec.line.id == "zaragoza-teruel-sagunt":
                    assert value.checked_on == dt.date(2026, 12, 17)
                    enlace = segment.from_node.spec.id == "aguja-cim-zaragoza"
                    if enlace and attribute == "proteccion_tren":
                        assert value.source_id == "osm-way-96560258"
                        assert value.value == "asfa"
                    else:
                        assert value.source_id == DR
                        if enlace:
                            assert value.value == "sin_dato_publicado"
                    continue
                if net.spec.line.id == "canfranc-huesca":
                    section = segment.from_node.spec.id
                    assert value.checked_on == dt.date(2026, 12, 17)
                    if attribute == "proteccion_tren" and section in {
                        "ayerbe",
                        "plasencia-del-monte",
                        "hoya-de-huesca",
                        "aguja-hoya-de-huesca",
                    }:
                        assert value.value == "asfa"
                        assert value.source_id == (
                            "osm-relation-11170077"
                            if section == "aguja-hoya-de-huesca"
                            else "osm-relation-11800914"
                        )
                    else:
                        assert value.source_id == DR
                        if section == "aguja-hoya-de-huesca" or (
                            attribute == "proteccion_tren" and section != "bif-hoya-de-huesca"
                        ):
                            assert value.value == "sin_dato_publicado"
                    continue
                if net.spec.line.id == "enlace-cambiador-zaragoza":
                    if attribute == "proteccion_tren":
                        way = (
                            "144175853"
                            if segment.from_node.spec.kind != "cambiador"
                            else "144175858"
                        )
                        assert value.source_id == f"osm-acceso-cambiador-zaragoza-{way}"
                        assert value.value == "asfa"
                    else:
                        assert value.source_id == DR
                        assert value.value == "sin_dato_publicado"
                    assert value.checked_on == dt.date(2026, 12, 17)
                    continue
                if net.spec.line.id == "enlace-el-chaparral-arroyo-de-la-herrera":
                    source = "adif-av-puesta-servicio-534"
                if net.spec.line.id == "enlace-gobantes-bobadilla":
                    source = "adif-av-caracteristicas-014"
                if net.spec.line.id == "enlace-conxo":
                    source = "adif-dr-842"
                if net.spec.line.id in {"bilbao-pasaia", "pasaia-frontera-bidasoa"}:
                    assert value.source_id == "ets-red"
                    assert value.value == "sin_dato_publicado"
                    assert value.checked_on == dt.date(
                        2026, 12, 20 if net.spec.line.id == "bilbao-pasaia" else 22
                    )
                    continue
                if net.spec.line.id == "lleida-la-pobla":
                    assert value.source_id == (
                        "fgc-consigna-lleida"
                        if attribute == "bloqueo" and value.value == "bt"
                        else "fgc-velocidades"
                    )
                    assert value.checked_on == dt.date(2026, 12, 16)
                    continue
                if net.spec.line.id in (
                    "sant-vicenc-vilafranca",
                    "hospitalet-sants",
                    "lleida-valls-sant-vicenc",
                    "la-plana-reus",
                    "reus-bif-vila-seca",
                    "zaragoza-delicias-miraflores",
                    "miraflores-caspe-reus",
                    "miraflores-tardienta-lleida",
                ):
                    assert value.source_id == DR
                    assert value.checked_on == dt.date(2026, 12, 17)
                    continue
                if net.spec.line.id == "barcelona-sants-franca":
                    shared = segment.to_node.spec.segment_owner is not None
                    assert value.source_id == (
                        "osm-relation-5913127"
                        if attribute == "proteccion_tren" and not shared
                        else DR
                    )
                    assert value.checked_on == (
                        dt.date(2026, 11, 18) if shared else dt.date(2026, 12, 16)
                    )
                    continue
                if net.spec.line.id == "enlace-jesus-joaquin-sorolla":
                    assert value.source_id == (
                        "osm-044-jesus" if attribute == "proteccion_tren" else DR
                    )
                    assert value.checked_on == dt.date(2026, 12, 17)
                    continue
                if net.spec.line.id in {"enlace-grisen", "enlace-san-jeronimo"}:
                    assert value.source_id == DR
                    assert value.checked_on == dt.date(2026, 12, 23)
                    continue
                if net.spec.line.id == "enlace-perales-del-rio":
                    assert value.source_id == DR
                    assert value.checked_on == dt.date(2026, 12, 17)
                    continue
                if net.spec.line.id == "enlace-blancales-yeles":
                    assert value.source_id == (
                        "osm-024-blancales-yeles" if attribute == "proteccion_tren" else DR
                    )
                    assert value.checked_on == dt.date(2026, 12, 16)
                    continue
                if net.spec.line.id == "portbou-estandar":
                    assert value.source_id == (
                        "sncf-portbou-kvb"
                        if attribute == "proteccion_tren"
                        else "sncf-drr-2027-frontera"
                    )
                    assert value.checked_on == dt.date(2026, 12, 16)
                    continue
                if net.spec.line.id in {
                    "tortosa-l-aldea",
                    "salou-tarragona",
                    "portbou-iberico",
                    "badajoz-elvas",
                }:
                    assert value.source_id == "adif-declaracion-red-2026-mapas"
                    assert value.checked_on == dt.date(2026, 12, 16)
                    continue
                if net.spec.line.id == "llers-frontera-pertus":
                    assert value.source_id == "lfp-red-2027"
                    assert value.checked_on == dt.date(2026, 12, 16)
                    continue
                if net.spec.line.id in {
                    "la-isla-san-nicolas",
                    "enlace-aljucen-la-garrovilla",
                    "enlace-montijo-este",
                    "enlace-montijo-oeste",
                    "enlace-bif-la-isla",
                }:
                    crossover = net.spec.line.id.startswith("enlace-montijo-")
                    assert value.source_id == (
                        "osm-enlaces-montijo" if crossover and attribute == PROTECCION_TREN else DR
                    )
                    assert value.checked_on == dt.date(2026, 12, 19)
                    expected = {BLOQUEO: "bau", MANDO: "ctc", PROTECCION_TREN: "asfa"}
                    if crossover or net.spec.line.id == "enlace-bif-la-isla":
                        expected = {
                            BLOQUEO: SIN_DATO_PUBLICADO,
                            MANDO: SIN_DATO_PUBLICADO,
                            PROTECCION_TREN: "asfa" if crossover else SIN_DATO_PUBLICADO,
                        }
                    assert value.value == expected[attribute]
                    continue
                if (
                    net.spec.line.id == "lav-plasencia-badajoz"
                    and attribute == BLOQUEO
                    and segment.id.split(":")[1]
                    in {
                        "bif-granja-las-encinas",
                        "bif-la-isla-026",
                        "bif-montijo-este-026",
                        "bif-montijo-oeste-026",
                        "bif-san-nicolas",
                    }
                ):
                    assert value.source_id == DR and value.checked_on == dt.date(2026, 12, 19)
                    assert value.value == ("bab" if segment.tracks == 2 else "bau")
                    continue
                if net.spec.line.id == "lav-monforte-murcia" and attribute == BLOQUEO:
                    assert value.source_id == DR
                    assert value.checked_on == dt.date(2026, 12, 19)
                    assert value.value == "bca"
                    continue
                assert value.source_id == source
                assert value.checked_on in (
                    dt.date(2026, 11, 12),
                    dt.date(2026, 11, 13),
                    dt.date(2026, 11, 14),
                    dt.date(2026, 11, 15),
                    dt.date(2026, 11, 17),
                    dt.date(2026, 11, 18),
                    dt.date(2026, 11, 19),
                    dt.date(2026, 11, 20),
                    # los tres enlaces de #260
                    dt.date(2026, 11, 23),
                    dt.date(2026, 11, 26),
                    dt.date(2026, 11, 27),
                    dt.date(2026, 11, 28),
                    dt.date(2026, 12, 1),
                )


def test_the_signalling_is_what_the_network_statement_map_says() -> None:
    def values(path: Path, attribute: str) -> dict[str, Any]:
        net = build_network(load_network_spec(path), DATA_DIR)
        return {s.id.split(":", 1)[1]: s.attributes[attribute].value for s in net.segments}

    # la alta velocidad: LZB y ASFA con bloqueo de control automático; el mapa no dice su mando
    assert set(values(SPEC, PROTECCION_TREN).values()) == {"lzb_asfa"}
    assert set(values(SPEC, BLOQUEO).values()) == {"bca"}
    assert set(values(SPEC, MANDO).values()) == {SIN_DATO_PUBLICADO}
    # la convencional: ASFA y CTC enteras; el bloqueo cambia con la vía
    assert set(values(CONV_SPEC, PROTECCION_TREN).values()) == {"asfa"}
    assert set(values(CONV_SPEC, MANDO).values()) == {"ctc"}
    bloqueo = values(CONV_SPEC, BLOQUEO)
    assert bloqueo["alcazar-de-san-juan:cinco-casas"] == "bab"
    # entre Cinco Casas y Manzanares cambia en Herrera de la Mancha, que no es un nodo
    assert bloqueo["cinco-casas:manzanares"] == "bab_bad"
    assert bloqueo["manzanares:valdepenas"] == "bab"
    assert bloqueo["santa-cruz-de-mudela:almuradiel-viso-del-marques"] == "bau"
    assert bloqueo["vadollano:linares-baeza"] == "bab"
    assert bloqueo["linares-baeza:bif-espeluy-linares"] == "bau"
    assert bloqueo["bif-espeluy-linares:bif-espeluy-estacion"] == "bau"
    assert bloqueo["bif-espeluy-estacion:espeluy"] == "bau"
    # el bloqueo de vía única solo está donde la vía es única
    tracks = values(CONV_SPEC, "tracks")
    assert {k for k, v in bloqueo.items() if v == "bau"} == {k for k, v in tracks.items() if v == 1}
    assert set(values(MZCR_SPEC, BLOQUEO).values()) == {"bau"}
    assert set(values(MZCR_SPEC, MANDO).values()) == {"ctc"}
    # el ramal de Jaén: ASFA y CTC, con bloqueo de liberación automática en vía única
    assert set(values(JAEN_SPEC, PROTECCION_TREN).values()) == {"asfa"}
    assert set(values(JAEN_SPEC, BLOQUEO).values()) == {"blau"}
    assert set(values(JAEN_SPEC, MANDO).values()) == {"ctc"}


def test_a_signalling_section_needs_a_known_value_a_source_and_a_date() -> None:
    ok = {"source_id": DR, "checked_on": dt.date(2026, 11, 12)}
    _section(BLOQUEO, "a", "b", "bau", **ok)
    # el hueco se declara: es un valor más, con la fuente en la que se buscó
    _section(MANDO, "a", "b", SIN_DATO_PUBLICADO, **ok)
    with pytest.raises(ValidationError, match="solo admite"):
        _section(BLOQUEO, "a", "b", "automatico", **ok)
    with pytest.raises(ValidationError, match="no dice su fuente"):
        _section(PROTECCION_TREN, "a", "b", "asfa", source_id=DR)
    with pytest.raises(ValidationError, match="no dice su fuente"):
        _section(MANDO, "a", "b", "ctc", checked_on=dt.date(2026, 11, 12))


def test_validate_fails_when_a_segment_lacks_its_signalling(tmp_path: Path) -> None:
    for attribute in SIGNALLING:
        raw = _raw()
        sections = raw["attribute_sections"]
        # sin la sección de Linares-Baeza a Córdoba (o sin la única que tiene) el atributo no llega
        last = [s for s in sections if s["attribute"] == attribute][-1]
        if last["from_node"] == "madrid-puerta-de-atocha":
            last["to_node"] = "linares-baeza"
        else:
            sections.remove(last)
        broken = tmp_path / f"sin-{attribute}.json"
        broken.write_text(json.dumps(raw), encoding="utf-8")
        problems = validate_attributes([broken], SOURCES, DATA_DIR)["problems"]
        assert any(
            f"«{attribute}» no cubre el tramo linares-baeza–bif-espeluy-linares" in p
            for p in problems
        )
