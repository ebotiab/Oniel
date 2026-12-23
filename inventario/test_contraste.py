"""Pruebas de los contrastes que requieren una importación o un despliegue."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from contraste_horario import (
    canonical_path,
    declared,
    expand,
    expected_reversal,
    load_services,
    public_calls,
    reconcile,
    station_path,
    with_reversal,
)
from programa import time_fingerprint
from verificar_servicio import (
    minute,
    plazas_por_dia,
    query,
    segment_counts,
    validate_coverage,
    verify_trip,
)


def source():
    return {
        "edición": "fecha",
        "sha256": "hash",
        "operador": "renfe",
        "número": "12345",
        "viaje": "ejemplo",
        "producto": "Regional",
        "resolución": "completa",
        "días": ["2026-12-18", "2026-12-20"],
        "sin_paso": None,
        "paradas": [["001", 0, 0, True, False], ["003", 60, 60, False, True]],
        "pasos": [["L:B:C", True, "estimado"], ["L:A:B", True, "publicado"]],
    }


def read(rows, editions=None):
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "muestra.jsonl"
        path.write_text("".join(json.dumps(x) + "\n" for x in rows))
        return load_services(path, editions or {"fecha": "hash"})


def contrast(rows, parciales=None):
    actual, _ = read(rows)
    signature = time_fingerprint(public_calls(source()["paradas"]))
    p = {
        "operador": "renfe",
        "ámbito": "MD",
        "paradas": ["001", "003"],
        "calendario": {"12345": "2026-12-18 2026-12-20"},
        "huellas": [["renfe", "12345", signature, "2026-12-18 2026-12-20"]],
        "observaciones": [],
    }
    network = {"P": {"tramos_oniel": "L:A:B L:B:C", "estado": "pendiente de revisión"}}
    return reconcile({"P": p}, actual, network, {"001": "A", "003": "C"}, "2026-12-16", parciales)


class Contraste(unittest.TestCase):
    def test_un_horario_parcial_no_cuenta_como_verificado(self):
        todas, _, pruebas = contrast([source()], {"renfe": "Faltan días"})
        self.assertEqual(todas[0][2:5], (2, 2, "horario parcial"))
        self.assertIn("Faltan días", todas[0][-1])
        self.assertEqual(pruebas, [])
        otras, _, pruebas = contrast([source()], {"euskotren": "Faltan días"})
        self.assertEqual(otras[0][4], "pendiente de comprobar en producción")
        self.assertTrue(pruebas)

    def test_avisos_e1_exigen_el_calendario_y_la_huella(self):
        from contraste_horario import ROOT, avisos_e1

        hash_ets = json.loads((ROOT / "recorte-ets.json").read_text())["extracto"]
        ficha = {
            "source_id": "euskotren-e1-gtfs",
            "sha256": hash_ets,
            "calendar_limits": [
                {"kind": "unavailable", "start": f"2027-01-{d:02}", "end": f"2027-01-{d + 4:02}"}
                for d in (4, 11, 18)
            ],
        }
        self.assertEqual(avisos_e1({"datasets": []}), {})
        self.assertEqual(set(avisos_e1({"datasets": [ficha]})), {"euskotren"})
        for cambio in ({"sha256": "otra"}, {"calendar_limits": []}):
            with self.assertRaisesRegex(ValueError, "Euskotren"):
                avisos_e1({"datasets": [ficha | cambio]})

    def test_rl2_se_coteja_por_identificador_y_conserva_la_salida(self):
        item = source() | {
            "operador": "fgc",
            "número": "RL2 de las 04:59",
            "viaje": "a|b",
            "paradas": [
                ["78400", 17940, 17940, True, False],
                ["FGC-PS", 24300, 24300, False, True],
            ],
        }
        actual, problems = read([item])
        self.assertFalse(problems)
        self.assertEqual(actual["fgc", "a|b", "2026-12-18"][0]["número"], "RL2 de las 04:59")
        for other in ["RL1 de las 04:59", "RL2 de las 04:58", "a|b"]:
            with self.assertRaisesRegex(ValueError, "RL2"):
                read([item | {"número": other}])

    def test_perpinan_acota_el_horario_y_no_se_confunde_con_una_estacion(self):
        calls = [
            ["04307", 60, 80, True, True],
            ["87374", 100, 120, True, False],
            ["87761007", 300, 300, False, True],
        ]
        self.assertEqual(
            public_calls(calls),
            [("04307", 60, 80, True, True), ("LFP-frontera", 100, 120, True, False)],
        )
        self.assertEqual(public_calls(calls[::-1]), public_calls(calls)[::-1])
        self.assertEqual(public_calls(calls[:1] + calls[2:])[-1][0], "87761007")
        # No se debe aceptar una supresión, un cambio de hora o una parada sin revisar.
        self.assertNotEqual(
            public_calls(calls),
            public_calls([calls[0], ["87374", 101, 120, True, False], calls[2]]),
        )
        self.assertEqual(public_calls(calls + [["87999", 400, 400, False, True]])[-1][0], "87999")
        self.assertEqual(public_calls(calls[:1] + [calls[-1]] + calls[1:])[2][0], "87374")

    def test_enlace_solo_el_dia_con_fuente_de_itinerario(self):
        item = source() | {"sin_paso": {"2026-12-20": "L"}}
        days, _ = read([item])
        self.assertEqual(len(days["renfe", "12345", "2026-12-18"][0]["pasos"]), 2)
        self.assertEqual(days["renfe", "12345", "2026-12-20"][0]["pasos"], [])
        self.assertFalse(contrast([item])[2])

    def test_sabado_ausente_y_solapes(self):
        dates = expand("2026-12-17/2026-12-18 2026-12-20")
        self.assertEqual(len(dates), 3)
        self.assertNotIn("2026-12-19", dates)
        for period in ("2026-12-17/2026-12-18 2026-12-18", "2026-12-17/2026-12-15"):
            with self.assertRaises(ValueError):
                expand(period)

    def test_los_pasos_no_se_ordenan_por_la_hora_estimada(self):
        passes = source()["pasos"]
        self.assertEqual(canonical_path(passes), ("A", "B", "C"))
        self.assertEqual(canonical_path([(k, False, m) for k, _, m in passes]), ("C", "B", "A"))
        for bad in (
            ["L:B:C", True, "estimado"],
            ["L:X:Y", True, "publicado"],
            ["L:C:A", True, "estimado"],
            ["L:C:D", None, "estimado"],
            ["L:C:D", True, "indeterminado"],
            ["L:C:B", True, "estimado"],
        ):
            self.assertEqual(canonical_path([*passes, bad]), ())

    def test_cola_mas_alla_de_la_estacion_y_caminos_ambiguos(self):
        edges = {"L:A:B", "L:B:C"}
        self.assertEqual(station_path(edges | {"L:C:D"}, ["A", "C"]), edges)
        for other in ("V:A:B", "V:A:C", "V:D:E"):
            self.assertIsNone(station_path(edges | {other}, ["A", "C"]))
        self.assertIsNone(station_path(edges, ["A", "C", "B"]))

    def test_vuelta_por_un_ramal_con_parada_y_dos_sentidos(self):
        edges = {"L:A:B", "L:B:C", "L:B:D"}
        stops = ["A", "C", "D"]
        parts = [("1", 1), ("2", 1), ("2", -1), ("3", 1)]
        proof = expected_reversal(edges, stops, parts)
        self.assertIsNotNone(proof)
        nodes, passes = proof
        self.assertEqual(nodes, ("A", "B", "C", "B", "D"))
        self.assertIsNone(expected_reversal(edges, stops, []))
        self.assertIsNone(expected_reversal(edges, ["A", "D"], parts))
        self.assertIsNone(expected_reversal(edges | {"V:B:C"}, stops, parts))
        actual = [[key, direction, "estimado"] for key, direction in passes]
        self.assertEqual(with_reversal({"pasos": actual}, proof)["nodos"], nodes)
        for bad in (
            actual[:2] + actual[3:],
            [*actual, actual[1]],
            actual[::-1],
            [actual[0], actual[1], actual[1], actual[3]],
            [*actual[:2], ["L:B:C", False, "indeterminado"], actual[3]],
        ):
            self.assertFalse(with_reversal({"pasos": bad}, proof)["nodos"])

    def test_cada_dia_exige_paradas_permisos_horas_y_sentido(self):
        item = source()
        result, conflicts, checks = contrast([item])
        self.assertEqual(len(checks), 1)
        self.assertFalse(conflicts)
        self.assertEqual(result[0][2:4], (2, 2))
        for change in (
            {"días": ["2026-12-18"]},
            {"resolución": "parcial"},
            {"pasos": []},
            {"paradas": [["001", 0, 1, True, False], item["paradas"][-1]]},
            {"paradas": [["001", 0, 0, True, True], item["paradas"][-1]]},
        ):
            self.assertFalse(contrast([item | change])[2])
        result, issues, checks = contrast([item, item | {"viaje": "otro"}])
        self.assertFalse(checks)
        self.assertTrue(issues)
        self.assertIn("varias ofertas", result[0][-1])

    def test_cercanias_con_nombre_regional_y_extremos_contrastados(self):
        row = source()
        row["número"] = "15210"
        row["paradas"][0][0] = "65411"
        row["paradas"][1][0] = "71500"
        self.assertTrue(read([row])[1])
        self.assertFalse(read([row | {"número": "12345"}])[1])
        self.assertTrue(read([source() | {"producto": "RG1"}])[1])

    def test_version_y_repeticiones(self):
        row = source()
        for fields in (
            {"sha256": "otro"},
            {"días": ["2026-12-20"] * 2},
            {"días": []},
            {"paradas": []},
        ):
            with self.assertRaises(ValueError):
                read([row | fields])
        with self.assertRaises(ValueError):
            read([row, row])

    def test_la_edicion_de_sncf_nocturna_del_22_conserva_el_dia_21_anterior(self):
        family = "sncf-horarios-abiertos"
        latest = {
            "id": family + "-2026-12-22",
            "source_id": family,
            "retrieved_on": "2026-12-22",
            "valid_from": "2026-12-22",
            "sha256": "6cd7e8048dc242151ce1023f9454aba8cd189edb7a9bbcbf7972d2bc9b91a636",
        }
        checked = declared({"datasets": [latest]})
        self.assertEqual(len(checked), 4)
        self.assertEqual(checked[latest["id"]], latest["sha256"])
        for bad in [
            {"valid_from": "2026-12-21"},
            {"retrieved_on": "2026-12-21"},
            {"id": family + "-2026-12-21"},
            {"sha256": checked[family + "-2026-12-18"]},
        ]:
            with self.assertRaisesRegex(ValueError, "vigencia de la edición de SNCF"):
                declared({"datasets": [latest | bad]})

        days = ["2026-12-20", "2026-12-21", "2026-12-22"]
        old = family + "-2026-12-18"
        common = source() | {"operador": "sncf", "fuente": family, "días_originales": days}
        before = common | {"edición": old, "sha256": checked[old], "días": days[:2]}
        after = common | {
            "edición": latest["id"],
            "sha256": latest["sha256"],
            "días": days[2:],
        }
        known = {old: checked[old], latest["id"]: latest["sha256"]}
        _, errors = read([before, after], known)
        self.assertFalse(errors)
        with self.assertRaisesRegex(ValueError, "Fechas mal asignadas"):
            read([before | {"días": days[:1]}, after], known)
        with self.assertRaisesRegex(ValueError, "Edición anticipada"):
            read([before, after | {"días": days[1:]}], known)
        with self.assertRaisesRegex(ValueError, "Fechas mal asignadas"):
            read([before, after | {"días_originales": [*days, "2026-12-23"]}], known)

    def test_ouigo_conserva_el_historico_y_deja_sin_cubrir_el_13_y_el_14(self):
        old = "ouigo-gtfs-nap-2026-11-12"
        current = {
            "id": "ouigo-gtfs-nap-2026-12-22",
            "source_id": "ouigo-gtfs-nap",
            "retrieved_on": "2026-12-22",
            "valid_from": "2026-12-15",
            "sha256": "5e24e4bfbc1c4b40c8ef7e6f7e71b772481e7966bb526a7ca4e8b124e443de4a",
        }
        editions = declared({"datasets": [current]})
        self.assertEqual(len(editions), 2)
        self.assertEqual(
            editions[old], "27d4b22dea390d1db98d5460bb4a51f17d528828d815862e73bd6a7268b89638"
        )
        for diff in [
            {"valid_from": "2026-12-13"},
            {"retrieved_on": "2026-12-21"},
            {"id": old},
            {"sha256": editions[old]},
        ]:
            with self.assertRaisesRegex(ValueError, "Revisar el relevo de Ouigo"):
                declared({"datasets": [current | diff]})
        common = source() | {"operador": "ouigo", "fuente": current["source_id"]}
        before = common | {
            "edición": old,
            "sha256": editions[old],
            "días": ["2026-12-12"],
            "días_originales": ["2026-12-12"],
        }
        after = common | {
            "edición": current["id"],
            "sha256": current["sha256"],
            "días": ["2026-12-15"],
        }
        offers, errors = read([before, after], editions)
        self.assertFalse(errors)
        self.assertEqual({day for _, _, day in offers}, {"2026-12-12", "2026-12-15"})
        for day in ("2026-12-13", "2026-12-14"):
            with self.assertRaisesRegex(ValueError, "mal asignadas"):
                read([before | {"días": [day], "días_originales": [day]}, after], editions)
            with self.assertRaisesRegex(ValueError, "anticipada"):
                read([before, after | {"días": [day]}], editions)

    def test_un_viaje_puede_repetirse_si_las_ediciones_se_relevan(self):
        for key, operator in [
            ("renfe-gtfs-av-ld-md", "renfe"),
            ("sncf-horarios-abiertos", "sncf"),
            ("cp-raiano", "cp"),
        ]:
            with self.subTest(key=key):
                self.check_daily(key, operator)

    def check_daily(self, key, operator):
        a, b = key + "-2026-12-16", key + "-2026-12-17"
        dates = ["2026-12-16", "2026-12-17"]
        latest = {a: "hash", b: "nueva"}
        before = source() | {
            "edición": a,
            "fuente": key,
            "días": dates[:1],
            "días_originales": dates,
        }
        after = source() | {"edición": b, "fuente": key, "sha256": "nueva", "días": dates[1:]}
        before["operador"] = after["operador"] = operator
        offers, errors = read([before, after], latest)
        self.assertFalse(errors)
        self.assertEqual(
            [r["edición"] for d in dates for r in offers[operator, "12345", d]], [a, b]
        )
        for invalid in (
            [before],
            [before | {"días": dates}, after],
            [before | {"días_originales": None}, after],
            [before | {"días_originales": dates[1:]}, after],
            [before | {"días_originales": dates * 2}, after],
            [before | {"días_originales": ["2026-12-15", *dates]}, after],
            [before, after | {"días": dates}],
            [before, after | {"días": ["2026-12-15"]}],
            [before, after | {"fuente": "otra"}],
        ):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                read(invalid, latest)

    def test_el_relevo_intermedio_no_invade_el_dia_anterior_ni_el_siguiente(self):
        key = "renfe-gtfs-av-ld-md"
        dates = ["2026-12-16", "2026-12-17", "2026-12-18"]
        versions = {key + "-" + d: "sha" + d for d in dates}
        rows = [
            source()
            | {
                "fuente": key,
                "operador": "renfe",
                "edición": key + "-" + d,
                "sha256": "sha" + d,
                "días": [d],
                "días_originales": dates if d != dates[-1] else None,
            }
            for d in dates
        ]
        offers, errors = read(rows, versions)
        self.assertFalse(errors)
        self.assertEqual(
            [r["edición"] for d in dates for r in offers["renfe", "12345", d]], list(versions)
        )
        for bad in [
            {"días": dates[:2]},
            {"días": dates[1:]},
            {"días_originales": None},
            {"días_originales": dates[::2]},
            {"fuente": "otra"},
        ]:
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                read([rows[0], rows[1] | bad, rows[2]], versions)

    def test_dos_ediciones_de_una_fuente_el_mismo_dia_aunque_cambie_el_tren(self):
        old = source() | {"fuente": "s"}
        new = old | {"edición": "fecha2", "viaje": "otro", "número": "45678"}
        with self.assertRaisesRegex(ValueError, "Dos ediciones"):
            read([old, new], {"fecha": "hash", "fecha2": "hash"})

    def test_la_api_puede_distinguir_dos_descargas_de_un_dia_con_su_huella(self):
        d = {
            "id": "origen-2026-12-16",
            "retrieved_on": "2026-12-16",
            "source_id": "origen",
            "sha256": "ab" * 32,
            "valid_to": "2027-03-10",
            "operator_id": "sncf",
        }
        published = d | {"id": d["id"] + "-abababab"}
        expected = {"datasets": [d]}
        self.assertEqual(
            validate_coverage(expected, {"datasets": [published]}), {d["id"]: published["id"]}
        )
        for change in (
            {"id": "otro"},
            {"id": d["id"] + "-abababaf"},
            {"sha256": "ab" * 31 + "cd"},
            {"operator_id": "otro"},
            {"valid_to": "2027-03-11"},
        ):
            with self.assertRaises(ValueError):
                validate_coverage(expected, {"datasets": [published | change]})
        with self.assertRaises(ValueError):
            validate_coverage(expected, {"datasets": [published, published]})

    def test_relevo_del_raiano_no_suplanta_la_seleccion_del_dia_16(self):
        item = {
            "id": "cp-raiano-2026-12-22",
            "source_id": "cp-raiano",
            "retrieved_on": "2026-12-22",
            "valid_from": "2026-12-22",
            "sha256": "78c61ea7d5c67eaa7ea7e164541078df4cc120a214ba008818aadd1b82f433bf",
        }
        known = declared({"datasets": [item]})
        self.assertEqual(
            known["cp-raiano-2026-12-19"],
            "ba13af42909adf89f7043842d9b0005edf553b7a1af78e4b7c9af8c3948552f1",
        )
        self.assertEqual(
            known["cp-raiano-2026-12-16"],
            "1048fe2ed91bdbf03d72cf1b991f4737c54b8bf937726c90dcd9d944835ea9b3",
        )
        for patch_data in (
            {"sha256": "otra"},
            {"valid_from": "2026-12-13"},
            {"retrieved_on": "2026-12-20"},
        ):
            with self.assertRaisesRegex(ValueError, "Revisar el relevo de CP"):
                declared({"datasets": [item | patch_data]})

    def test_un_operador_caducado_no_se_pierde(self):
        d = {"id": "edición", "source_id": "origen", "retrieved_on": "2026-12-01", "sha256": "hash"}
        cov = {"datasets": [], "unavailable_datasets": [d]}
        self.assertEqual(declared(cov), {"edición": "hash"})
        with self.assertRaises(ValueError):
            validate_coverage(cov, {"datasets": []})

    def test_suma_por_tramo_y_operador_en_fichas_compartidas(self):
        actual, _ = read([source()])
        cov = {"datasets": [{"id": "fecha"}], "reference_date": "2026-12-20"}
        counts = {s[0]: {"renfe": 1} for s in source()["pasos"]}
        f = {
            "segments": [{"id": k} for k in counts],
            "counts": dict.fromkeys(counts, 1),
            "counts_by_operator": counts,
        }
        self.assertEqual(segment_counts(actual, cov, [f, f]), 2)
        f["counts_by_operator"]["L:B:C"] = {"otro": 1}
        with self.assertRaises(ValueError):
            segment_counts(actual, cov, [f])

    def test_dos_billetes_no_pueden_coincidir_en_un_tramo_o_par_de_paradas(self):
        day = "2026-12-21"
        rec = {
            "número": "37431",
            "otro": "00631",
            "producto": "Regional",
            "servicio": "Intercity",
            "desde": "a",
            "hasta": "b",
            "paradas": "2",
            "fechas": day,
            "estado": "plazas documentadas #698",
            "huella": "sha",
        }
        next_rec = rec | {"número": "37631", "desde": "b", "hasta": "c"}
        calls = [("a", 0, 10), ("b", 60, 70), ("c", 120, 130)]
        passes = [("L:a:b", True), ("L:b:c", True)]
        src = {"edición": "fecha", "producto": "Regional", "sha256": "sha"}
        second = src | {"paradas": calls[1:], "pasos": passes[1:]}
        rows = {
            ("renfe", "37431", day): [src | {"paradas": calls[:2], "pasos": passes[:1]}],
            ("renfe", "37631", day): [second],
            ("renfe", "00631", day): [
                src | {"producto": "Intercity", "paradas": calls, "pasos": passes}
            ],
        }
        for order in [[rec, next_rec], [next_rec, rec]]:
            self.assertEqual(
                plazas_por_dia(rows, {"fecha"}, day, order), {"37431": "00631", "37631": "00631"}
            )
        second["pasos"] = passes[:1]
        with self.assertRaisesRegex(ValueError, "Se solapan"):
            plazas_por_dia(rows, {"fecha"}, day, [rec, next_rec])
        second.update({"paradas": calls[:2], "pasos": passes[1:]})
        with self.assertRaisesRegex(ValueError, "Se solapan"):
            plazas_por_dia(rows, {"fecha"}, day, [rec, rec | {"número": "37631"}])

    def test_plazas_documentadas_exigen_el_mismo_tren_y_sentido_en_esa_edicion(self):
        day = "2026-12-21"
        rec = {
            "número": "37",
            "otro": "04",
            "producto": "Regional",
            "servicio": "AVLO",
            "desde": "a",
            "hasta": "b",
            "paradas": "2",
            "fechas": day,
            "estado": "plazas documentadas #594",
            "huella": "hash",
        }
        corto = {
            "edición": "fecha",
            "sha256": "hash",
            "producto": "Regional",
            "paradas": [["a", 100, 110, True, False], ["b", 145, 150, False, True]],
            "pasos": [["L:a:b", True, "estimado"]],
        }
        largo = corto | {
            "producto": "AVLO",
            "paradas": [["prev", 50, 50], ["a", 98, 110], ["b", 145, 153]],
            "pasos": [["L:prev:a", True, "estimado"], *corto["pasos"]],
        }

        def link(train, registro=rec):
            compiled = {("renfe", "37", day): [corto], ("renfe", "04", day): [train]}
            return plazas_por_dia(compiled, {"fecha"}, day, [registro])

        self.assertEqual(link(largo), {"37": "04"})
        avant = rec | {"producto": "AVANT", "servicio": "AVE", "estado": "plazas documentadas #671"}
        ave = largo | {"producto": "AVE"}
        pareja = {
            ("renfe", "37", day): [corto | {"producto": "Avant"}],
            ("renfe", "04", day): [ave],
        }
        self.assertEqual(plazas_por_dia(pareja, {"fecha"}, day, [avant]), {"37": "04"})
        ticket_avlo = avant | {
            "servicio": "AVLO",
            "estado": "plazas documentadas #710",
            "número": "34154",
            "otro": "04154",
        }
        ofertas = {
            ("renfe", "34154", day): [corto | {"producto": "Avant"}],
            ("renfe", "04154", day): [largo],
        }
        self.assertEqual(plazas_por_dia(ofertas, {"fecha"}, day, [ticket_avlo]), {"34154": "04154"})
        for cambio in ({"estado": "plazas documentadas #671"}, {"servicio": "AVE"}):
            with self.assertRaisesRegex(ValueError, "incoherente"):
                plazas_por_dia(ofertas, {"fecha"}, day, [ticket_avlo | cambio])

        with self.assertRaisesRegex(ValueError, "incoherente"):
            link(ave, avant)
        with self.assertRaisesRegex(ValueError, "incoherente"):
            plazas_por_dia(pareja, {"fecha"}, day, [avant | {"estado": "plazas documentadas #594"}])
        self.assertEqual(link(largo, rec | {"estado": "revisar"}), {})
        self.assertEqual(link(largo, rec | {"fechas": "2026-12-20"}), {})
        for cambio in [
            {"sha256": "otra edición"},
            {"producto": "Intercity"},
            {"pasos": [["L:a:b", False, "estimado"]]},
            {"pasos": [["L:prev:a", True, "estimado"]]},
            {"paradas": [["a", 98, 111], ["b", 145, 153]]},
        ]:
            with self.subTest(cambio=cambio), self.assertRaises(ValueError):
                link(largo | cambio)

    def test_detalle_publicado_medianoche_y_dias_sueltos(self):
        s = source()
        self.assertEqual(minute(86461), "00:01 (+1)")
        detail = {
            "operator_id": "renfe",
            "id": "ejemplo",
            "train_number": "12345",
            "product": "Regional",
            "resolution": "completa",
            "valid_from": "2026-12-18",
            "valid_to": "2026-12-20",
            "stops": [
                {
                    "stop_id": "001",
                    "node_id": "A",
                    "arrival": "00:00",
                    "departure": "00:00",
                    "drop_off_type": 1,
                },
                {
                    "stop_id": "003",
                    "node_id": "C",
                    "arrival": "00:01",
                    "departure": "00:01",
                    "pickup_type": 1,
                },
            ],
        }
        self.assertEqual(verify_trip(detail, s), "coincide")
        previous = s | {"días_originales": s["días"], "días": s["días"][:1]}
        self.assertEqual(verify_trip(detail, previous), "coincide")
        self.assertIn("límites", verify_trip(detail | {"valid_to": "2026-12-18"}, previous))
        detail["stops"][0]["drop_off_type"] = 0
        self.assertIn("permisos", verify_trip(detail, s))

    def test_paso_de_elvas_con_hora_y_sin_parada(self):
        item = source() | {
            "operador": "cp",
            "número": "481",
            "paradas": [("94_57604", 46200, 46200, False, False)],
        }
        point = {
            "stop_id": "94_57604",
            "node_id": "frontera-badajoz-elvas",
            "arrival": "12:50",
            "departure": "12:50",
            "pickup_type": 1,
            "drop_off_type": 1,
        }
        detail = {
            "operator_id": "cp",
            "id": "ejemplo",
            "train_number": "481",
            "product": "Regional",
            "resolution": "completa",
            "valid_from": "2026-12-18",
            "valid_to": "2026-12-20",
            "stops": [point],
        }
        self.assertEqual(verify_trip(detail, item), "coincide")
        point["node_id"] = None
        self.assertIn("frontera de Elvas", verify_trip(detail, item))
        point["node_id"] = "frontera-badajoz-elvas"
        point["pickup_type"] = 0
        self.assertIn("permisos", verify_trip(detail, item))

    def test_consulta_ajena_al_visor_no_se_envia(self):
        with patch("verificar_servicio.subprocess.run") as send:
            with self.assertRaises(ValueError):
                query("https://example.invalid", "/api/services/123")
            send.assert_not_called()


if __name__ == "__main__":
    unittest.main()
