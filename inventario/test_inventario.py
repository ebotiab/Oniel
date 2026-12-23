"""Pruebas de los criterios, independientes de los cambios en el visor."""

import hashlib
import json
import tempfile
import unittest
from collections import Counter
from dataclasses import replace
from datetime import date
from pathlib import Path

import numpy as np
from shapely import LineString, Point

from catalogo import compare_catalogue
from control import parallels, review_parts, reviewed_intervals, scope_for, suspended_parts
from cotejo import (
    LineGeometry,
    geometria_de_rama,
    intervals,
    local_snapshot,
    matches,
    parallel_intervals,
    total,
    verify_release,
)
from ejes import corridors, read_table
from horarios import DAYS, ROOT, Call, Train, calendars, combine, national, seconds
from itinerarios import itinerary, ordered, read_rules
from pertus import chain, export_connection
from posiciones import positions, supported
from programa import (
    PAT_DAYS,
    Pattern,
    add_raiano,
    dates_as_ranges,
    paso_burgos,
    periods,
    rail_portion,
    regional_sections,
    same_section,
)
from r16 import brazo, completar, por_fecha, verificar_parcial
from recortar import kind
from red import Network, Section, divide
from sagrera import roof


def trip(number, sequence, *, product="Regional", days=PAT_DAYS):
    calls = tuple(Call(s, i * 60, i * 60, True, True) for i, s in enumerate(sequence.split()))
    return Train("renfe", number, number, product, "", calls, days)


class Publicacion(unittest.TestCase):
    def test_los_ultimos_metros_de_reus_exigen_la_ficha_del_ramal(self):
        costa = "tarragona-barcelona"
        rama = "reus-bif-vila-seca"
        # Incluso si la vía de Tarragona se aproxima a la 210, su polilínea no
        # acredita el brazo de Reus en una publicación anterior.
        eje = LineGeometry([])
        for codigo in ("022100120", "022100125"):
            self.assertIsNone(geometria_de_rama(codigo, [costa], {}, eje))
        self.assertIsNone(geometria_de_rama("022100120", [rama, costa], {}, eje))
        self.assertIs(geometria_de_rama("022100140", [costa], {}, eje), eje)
        doc = {"segments": [], "segment_features": {"features": []}}
        local = geometria_de_rama("022100125", [rama, costa], {f"lines/{rama}.json": doc}, eje)
        self.assertIsInstance(local, LineGeometry)
        self.assertIsNot(local, eje)

    def test_el_tunel_de_zaragoza_no_se_prolonga_hacia_tardienta(self):
        tunel = "zaragoza-delicias-miraflores"
        monzon = "miraflores-tardienta-lleida"
        eje = LineGeometry([])
        self.assertIsNone(geometria_de_rama("022000280", [tunel], {}, eje))
        self.assertIs(geometria_de_rama("022000270", [tunel], {}, eje), eje)
        doc = {"segments": [], "segment_features": {"features": []}}
        local = geometria_de_rama("022000280", [tunel, monzon], {f"lines/{monzon}.json": doc}, eje)
        self.assertIsInstance(local, LineGeometry)
        self.assertIsNot(local, eje)

    def test_no_atribuye_los_dos_accesos_metricos_a_santander_por_el_ancho(self):
        from types import SimpleNamespace
        from unittest.mock import patch

        from cotejo import parallel_rules

        a = "087700155"
        b = "087800005"
        linea = "oviedo-llanes-santander"
        secciones = {k: SimpleNamespace(gauge="ME") for k in (a, b)}
        regla = {
            "sección": a,
            "alternativa": b,
            "ejes": "770",
            "línea_oniel": linea,
            "ancho_mm": "1000",
            "contraste": "Por Torrelavega",
        }

        def reglas():
            return parallel_rules(secciones, {a: [a, b]}, {"770": [linea]})

        with patch("cotejo.read_table", return_value=[regla]):
            self.assertEqual(reglas(), {("770", a): regla})
            regla["ancho_mm"] = "1668"
            with self.assertRaisesRegex(ValueError, "Revisar el par"):
                reglas()
            regla["ancho_mm"] = "1000"
            regla["línea_oniel"] = "santander-bilbao"
            with self.assertRaisesRegex(ValueError, "correspondencia exclusiva"):
                reglas()

    def test_solo_metros_de_una_plataforma_distinguible(self):
        from shapely import STRtree

        ref = LineString([(0, 0), (100, 0)])

        def line(y):
            f = LineGeometry([])
            f.index = STRtree([LineString([(0, y), (100, y)])])
            f.keys = np.array(["eje:a:b"])
            return f

        other = LineString([(0, 10), (100, 10)])
        self.assertEqual(parallel_intervals(ref, 100, line(1), other)[0], [(0, 100)])
        for y in [4, 5, 8, 10, 42]:
            self.assertEqual(parallel_intervals(ref, 100, line(y), other)[0], [])
        # A 3,2 m, comprobar la décima de metro da una cota suficiente.
        # Un trazado intermedio, superpuesto o a menos de 3 m sigue fuera.
        paralela = LineString([(0, 3.2), (100, 3.2)])
        self.assertEqual(parallel_intervals(ref, 100, line(0), paralela)[0], [])
        self.assertEqual(parallel_intervals(ref, 100, line(0), paralela, fine=True)[0], [(0, 100)])
        for y in (0.16, 1.6, 3.2):
            self.assertEqual(parallel_intervals(ref, 100, line(y), paralela, fine=True)[0], [])
        for d in (0, 2.98, 3.0):
            vecino = LineString([(0, d), (100, d)])
            self.assertEqual(parallel_intervals(ref, 100, line(0), vecino, fine=True)[0], [])
        mixto = LineString([(0, 10), (40, 10), (50, 1), (100, 1)])
        parte, ids, _, metrics = parallel_intervals(ref, 100, line(1), mixto)
        self.assertEqual(ids, ["eje:a:b"])
        self.assertGreater(metrics["ventaja_mínima_sobre_la_alternativa_m"], 3)
        self.assertEqual(parte[0][0], 0)
        self.assertTrue(40 <= parte[0][1] < 50)

    def test_instantanea_local_sin_acta_y_con_fichas_identificadas(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "lines").mkdir()
            for name in ("coverage.json", "alternatives.json"):
                (root / name).write_text("{}")
            index = root / "index.json"
            index.write_text(json.dumps({"lines": [{"id": "p"}]}))
            ficha = root / "lines/p.json"
            with self.assertRaises(FileNotFoundError):
                local_snapshot(root)
            ficha.write_text(json.dumps({"line": {"id": "q"}}))
            with self.assertRaisesRegex(ValueError, "Ficha ajena"):
                local_snapshot(root)
            ficha.write_text(json.dumps({"line": {"id": "p"}}))
            self.assertEqual(
                set(local_snapshot(root)),
                {"index.json", "coverage.json", "alternatives.json", "lines/p.json"},
            )
            for lines in [["p", "p"], ["../q"], [""]]:
                index.write_text(json.dumps({"lines": [{"id": key} for key in lines]}))
                with self.assertRaisesRegex(ValueError, "Identificador"):
                    local_snapshot(root)

    def test_los_enlaces_pueden_anticipar_fichas_pero_no_duplicarlas(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "criterios").mkdir()
            path = root / "criterios/correspondencias.tsv"
            for ids in ["", "a a", "/a", "../a", "ñ"]:
                path.write_text(f"eje\tlínea_oniel\nI001\t{ids}\n")
                with self.assertRaisesRegex(ValueError, "Referencia"):
                    matches(root)
            path.write_text("eje\tlínea_oniel\nI001\tllers-frontera-pertus\n")
            self.assertEqual(matches(root), {"I001": ["llers-frontera-pertus"]})


class Calendario(unittest.TestCase):
    def test_domingo_completo_excepcion_positiva_y_cancelacion(self):
        week = dict.fromkeys(DAYS, "0")
        week.update(service_id="p", sunday="1", start_date="20261201", end_date="20261231")
        actions = [
            dict(service_id=key, exception_type=action, date=day)
            for key, action, day in [
                ("p", "2", "20261213"),
                ("p", "1", "20261225"),
                ("s", "1", "20270101"),
            ]
        ]
        dates = calendars([week], actions)
        self.assertEqual(dates["p"], {date(2026, 12, i) for i in [6, 20, 25, 27]})
        self.assertEqual(dates["s"], {date(2027, 1, 1)})
        with self.assertRaises(ValueError):
            calendars([week], actions + actions)
        self.assertEqual(seconds("25:10:00"), 90600)

    def test_no_se_rellenan_los_huecos(self):
        days = {date(2026, 12, i) for i in [1, 2, 3, 7, 9, 10]}
        self.assertEqual(
            dates_as_ranges(days), "2026-12-01/2026-12-03 2026-12-07 2026-12-09/2026-12-10"
        )
        self.assertEqual(dates_as_ranges(set()), "")

    def test_tren_con_fragmentos_distintos_segun_el_dia(self):
        from collections import Counter

        a = trip("14", "A B")
        b = Train(
            "renfe",
            "b",
            "14",
            "Regional",
            "",
            (Call("B", 60, 60, True, True), Call("C", 95, 95, True, True)),
            frozenset({date(2026, 12, 16)}),
        )
        result = combine([a, b], Counter())
        self.assertEqual(
            {(t.sequence, min(t.dates).day) for t in result},
            {(("A", "B"), 15), (("A", "B", "C"), 16)},
        )

    def test_raiano_tiene_dos_sentidos_y_cuatro_trenes(self):
        recipes = {}
        audit = {}
        add_raiano(recipes, audit)
        self.assertEqual(
            {p.sequence for p in recipes.values()}, {("37606", "37610"), ("37610", "37606")}
        )
        self.assertEqual(audit["cp"]["días_con_servicio"], 364)
        self.assertEqual(audit["cp"]["viajes_leídos"], 6)
        self.assertEqual(audit["cp"]["trenes_día"], 1454)
        self.assertEqual(
            {n for p in recipes.values() for n in p.notices},
            {f"Sin confirmar el {x} del 25/12 en el cuadro general de CP" for x in ("481", "482")},
        )
        self.assertEqual(sum(len(p.trains) for p in recipes.values()), 4)


class RegionalTortosa(unittest.TestCase):
    def test_mismas_paradas_en_dos_itinerarios(self):
        normal = Pattern("renfe", "MD", ("79400", "71801", "71600", "65400"))
        obras = replace(normal, via="Vilafranca")
        self.assertNotEqual(obras.key, normal.key)
        self.assertEqual(
            itinerary({}, None, obras.group, obras.sequence, obras.operator, obras.via),
            ((), "sin asignar"),
        )

    def test_solo_una_visita_entre_las_dos_estaciones_contiguas(self):
        local = trip("18052", "65314 65402 65400 65401 65402")
        calls = (local.calls[0], *local.calls[2:])
        self.assertEqual(completar(calls, local.calls), local.calls)
        with self.assertRaisesRegex(ValueError, "paso único"):
            completar(calls, local.calls[2:])
        with self.assertRaisesRegex(ValueError, "paso único"):
            completar(calls, (*local.calls, local.calls[1]))

    def test_diferencias_documentadas_por_parada_y_dia(self):
        tramo = trip("18096", "65402 65401 65400")
        cambio = (*tramo.calls[:2], replace(tramo.calls[2], arrival=540, departure=540))
        verificar_parcial(tramo, cambio, True)
        with self.assertRaisesRegex(ValueError, "discordante"):
            verificar_parcial(tramo, cambio, False)
        otra = (tramo.calls[0], replace(tramo.calls[1], arrival=61), cambio[-1])
        with self.assertRaisesRegex(ValueError, "discordante"):
            verificar_parcial(tramo, otra, True)

    def test_solape_incompatible(self):
        a, b = date(2026, 12, 16), date(2026, 12, 17)
        t = trip("18055", "65400 65314", days=frozenset({a}))
        u = replace(t, dates=frozenset({b}))
        self.assertEqual(len(por_fecha([t, u])), 2)
        with self.assertRaisesRegex(ValueError, "dos ofertas"):
            por_fecha([t, u, t])

    def test_union_de_los_permisos_en_el_empalme(self):
        oferta = trip("18084", "65312 65314 65400 71500")
        parte = replace(
            trip("18054", "65400 71500"),
            calls=(replace(oferta.calls[2], alighting=False), oferta.calls[3]),
        )
        combinado = brazo(parte, oferta)
        self.assertEqual(combinado, oferta.calls)
        with self.assertRaisesRegex(ValueError, "18084"):
            brazo(trip("18054", "65400 71500"), oferta)


class Ambito(unittest.TestCase):
    def test_se_clasifica_el_servicio_y_el_modo(self):
        self.assertEqual(kind("rodalies", "R11", "2"), "regional")
        self.assertEqual(kind("rodalies", "R13", "3"), "autobús")
        for code in ("RG1", "RT2", "RL4", "C1", "R2S"):
            self.assertEqual(kind("rodalies", code, "2"), "cercanías")
        self.assertEqual(kind("fgc", "RL1", "2"), "cercanías")
        self.assertEqual(kind("fgc", "RL2", "2"), "regional")
        self.assertEqual(kind("rodalies", "R999", "2"), "revisar")

    def test_rodalia_y_regional_se_distinguen_aun_en_el_mismo_fichero(self):
        for number, stops in [
            ("15213", "71500 65411"),
            ("15610", "78500 78400"),
            ("15635", "78600 78400"),
        ]:
            self.assertFalse(rail_portion(trip(number, stops), {})[0])
        self.assertTrue(rail_portion(trip("15061", "71600 71500 65411"), {})[0])
        self.assertTrue(rail_portion(trip("15213", "71500 71801"), {})[0])

    def test_dos_transbordos_coinciden_solo_unos_dias(self):
        day1, day2 = date(2026, 12, 21), date(2026, 12, 22)
        case = trip(
            "15047", "79400 71801 71600 72101 73100 73003 78400", days=frozenset({day1, day2})
        )
        first, last = periods(case)
        self.assertEqual(first.dates, {day1})
        self.assertEqual(last.dates, {day2})
        self.assertEqual(rail_portion(first, {})[0], ("71600", "72101", "73100"))
        self.assertEqual(rail_portion(last, {})[0], ("79400", "71801", "71600", "72101", "73100"))
        direct = trip("18096", "65000 71600 71700 71801 79400")
        self.assertEqual(rail_portion(direct, {})[0], ("65000", "71600", "71801", "79400"))
        train = trip("18054", "65312 65314 65400 71500 71600 71801 79400")
        self.assertEqual(rail_portion(train, {})[0], ("65312", "65314", "65400", "71500", "71600"))

    def test_no_asigna_a_la_via_compartida_los_autobuses_del_corredor_vecino(self):
        for number, stops in [
            ("35803", "04040 70801 70800 70700 70600"),
            ("18502", "65000 65200 67200 04040"),
            ("17307", "82100 84101 70400 70302 17000"),
            ("35800", "37200 37300"),
        ]:
            self.assertFalse(rail_portion(trip(number, stops), {})[0])
        self.assertTrue(rail_portion(trip("37437", "04040 70801 70800 81200 81100"), {})[0])
        self.assertTrue(
            rail_portion(trip("35869", "65400 04104 71801", product="AVANT EXP"), {})[0]
        )

    def test_autobus_entero_mixto_y_tren_con_numeracion_parecida(self):
        self.assertFalse(rail_portion(trip("35801", "18000 37200 37300"), {})[0])
        self.assertEqual(
            rail_portion(trip("35816", "37300 37200 18000"), {})[0], ("37200", "18000")
        )
        self.assertEqual(rail_portion(trip("35824", "65000 65002"), {})[0], ("65000", "65002"))
        self.assertEqual(
            rail_portion(trip("12607", "20200 22200 22201 22300 22308"), {})[0], ("20200", "22200")
        )
        self.assertFalse(rail_portion(trip("00420", "22308 22402 94346"), {})[0])
        self.assertFalse(rail_portion(trip("88146", "61200 06006 07004"), {})[0])
        self.assertEqual(
            rail_portion(trip("71891", "05778 05803 05776"), {})[0], ("05803", "05776")
        )

    def test_el_corte_de_zafra_solo_afecta_a_los_servicios_de_madrid(self):
        for number, seq in [("17902", "18000 40100 51003"), ("17907", "51003 40100 18000")]:
            self.assertEqual(
                rail_portion(trip(number, seq), {})[0],
                tuple(k for k in seq.split() if k != "51003"),
            )
        self.assertEqual(
            rail_portion(trip("1", "40000 40100 51003"), {})[0], ("40000", "40100", "51003")
        )

    def test_el_regreso_desde_cerbere_no_es_un_bucle_de_barcelona(self):
        through = replace(trip("15900", "71801 79315 79316 79315"), source="rodalies", label="R11")
        outbound, inbound = regional_sections([through], [], Counter())
        self.assertEqual(outbound.dates, through.dates)
        self.assertEqual(inbound.calls, through.calls[-2:])
        self.assertEqual(rail_portion(outbound, {})[0], ("71801", "79315", "C7931"))
        self.assertEqual(rail_portion(inbound, {})[0], ("C7931", "79315"))
        no_pickup = replace(
            through,
            calls=(
                *through.calls[:-2],
                replace(through.calls[-2], boarding=False),
                through.calls[-1],
            ),
        )
        with self.assertRaisesRegex(ValueError, "permiso de regreso"):
            list(regional_sections([no_pickup], [], Counter()))

    def test_un_fragmento_exige_una_coincidencia_unica_por_dia(self):
        base = trip("15032", "71204 71210 71600 71801 79400")
        short = replace(base, source="rodalies", number="33552", label="R15", calls=base.calls[1:])
        self.assertTrue(same_section(short, base))
        issues = Counter()
        self.assertEqual(list(regional_sections([short], [base], issues)), [])
        self.assertEqual(sum(issues.values()), len(PAT_DAYS))
        moved = replace(short, calls=(replace(short.calls[0], departure=121), *short.calls[1:]))
        self.assertFalse(same_section(moved, base))
        for group in ([], [replace(base, dates=frozenset({min(PAT_DAYS)}))], [base, base]):
            with self.assertRaisesRegex(ValueError, "33552 y 15032"):
                list(regional_sections([short], group, Counter()))

    def test_el_plan_de_les_borges_se_aplica_al_horario_regional(self):
        for calls in ("78400 73003 73100 71600 79400", "79400 71600 73100 73003 78400"):
            t = replace(trip("15041", calls), source="rodalies", label="R13")
            seq, notes = rail_portion(t, {})
            self.assertIn("73100", seq)
            self.assertNotIn("73003", seq)
            self.assertNotIn("78400", seq)
            self.assertTrue(notes)

    def test_extranjeras_solo_hasta_la_frontera(self):
        self.assertEqual(
            national(trip("1", "71801 04307 87089 87912", product="AVE"), {}),
            ("71801", "04307", "límite-pertús"),
        )
        self.assertEqual(
            national(trip("2", "79316 79315 79300"), {}), ("límite-portbou", "79315", "79300")
        )
        self.assertEqual(national(trip("3", "94002 94004"), {}), ("94002", "94004"))


class Infraestructura(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        codes = {s for rec in read_table("ejes") for s in rec["secuencia"].split()[::2]}
        codes.update(("37603", "37604", "37608", "37611", "37500", "35400", "60400"))
        codes.update(("05299", "05297", "15217", "56310", "56100"))
        codes.update(
            "50100 50102 04104 65422 65402 65312 65311 65300 65000 64100 60600 60500 60406".split()
        )
        cls.network = Network.read(
            codes
            | {
                "50202",
                "50413",
                "73003",
                "73100",
                "37200",
                "37700",
                "04040",
                "78400",
                "71801",
                "60000",
                "92102",
                "B4043",
                "14114",
                *"23005 23009 23010 23011 23000 23001 31303 31304 31306 31308".split(),
                *"10504 10503 10502 10501 31002 31006 31104 31106 31107 31108 31109 31112".split(),
                *"50500 50504 50506 50507 50600".split(),
                *"35400 35402 35405 35406".split(),
                *"42005 42006 42008 42009 42012 42013 42015 42016 42018 42019 42020 43019".split(),
                *"30002 37500 40002 40004 40005 40006 40008 40100 40105 40107 40108 40113 40115 40119 40122 50700 51003".split(),
            }
        )
        cls.axes = corridors(cls.network)
        cls.rules = read_rules()

    def test_montijo_y_guadiana_no_duplican_la_entrada_en_badajoz(self):
        nueva, antigua = (self.axes[k] for k in ("026", "520"))
        common = antigua.cut("san-nicolas-comun", "37606")
        self.assertEqual(common, nueva.cut("san-nicolas-comun", "37606"))
        self.assertEqual(sum(r.part.length for r in common), 1125 + 15710)
        self.assertEqual([x.part.section.key for x in common], ["045200157", "045200160"])
        ramas = {r.part.key for r in nueva.steps} & {r.part.key for r in antigua.steps}
        self.assertEqual(ramas, {r.part.key for r in common})
        self.assertEqual(
            [self.axes[k].length for k in ("520-A", "520-ME", "520-MO")], [923, 415, 432]
        )
        isla = antigua.cut("la-isla-520", "B3750")
        self.assertEqual(sum(r.part.length for r in isla), 1113)
        self.assertEqual(self.axes["520-A"].stations, ("la-isla-520", "B3750"))
        self.assertNotEqual(isla, self.axes["520-A"].steps)
        self.assertIn("37604", antigua.stations)
        self.assertNotIn("37604", nueva.stations)

    def test_los_enlaces_de_montijo_se_eligen_por_las_paradas(self):
        from itinerarios import itinerary, read_rules

        rules = read_rules()
        for stops, required, absent in [
            (
                ["37200", "37500", "37611", "37603", "37608", "37604", "37606"],
                {"045200157", "520-LI", "045200147"},
                {"520-ME", "520-MO", "150260130"},
            ),
            (
                ["60400", "37500", "37611", "37603", "37608", "37606"],
                {"520-LI", "520-MO", "150260130"},
                {"520-ME", "150260110"},
            ),
            (
                ["35400", "37500", "37603", "37606"],
                {"520-ME", "520-MO", "150260130", "150260110"},
                {"520-LI"},
            ),
            (
                ["35400", "37500", "37606"],
                {"150260110", "150260120", "150260130"},
                {"520-LI", "520-ME", "520-MO"},
            ),
        ]:
            for seq in (stops, stops[::-1]):
                legs, reason = itinerary(self.axes, rules, "MD", seq, "renfe")
                self.assertEqual(reason, "asignado")
                sections = {x.part.section.key for x in legs}
                self.assertLessEqual(required, sections)
                self.assertFalse(absent & sections)
                if "520-MO" in sections:
                    self.assertEqual(
                        [x.part.key for x in legs if x.part.section.key == "150260120"],
                        ["150260120:1992-2802"],
                    )
                    self.assertNotIn("045200148:1208-2753", {x.part.key for x in legs})
                self.assertEqual((legs[0].origin, legs[-1].destination), (seq[0], seq[-1]))
        self.assertEqual(
            itinerary(
                self.axes, rules, "MD", ["37606", "35400"], "renfe", "Montijo por contrastar"
            ),
            ((), "sin asignar"),
        )

    def test_villallana_mide_solo_la_parte_separada(self):
        arc = self.axes["130-I"]
        self.assertEqual(arc.stations, ("villallana-sur", "ujo-sur"))
        self.assertEqual(arc.length, 2803)
        for k in ("130", "984"):
            self.assertEqual(
                [s.part.length for s in self.axes[k].steps if s.part.section.key == "061300170"],
                [3681, 3354, 68],
            )
            self.assertNotIn("130-VILLALLANA-I", {s.part.section.key for s in self.axes[k].steps})

    def test_los_nueve_pasos_de_villallana_estan_fuera_del_tunel(self):
        import gzip
        import json
        from collections import defaultdict

        from shapely import Point

        from red import ROOT, TO_GRID, checked_path

        raw = json.loads((ROOT / "fuentes.json").read_text())
        sections = self.network.sections
        m = defaultdict(set)
        for r in positions(self.network):
            if r[5] != "061300170" or r[7] or r[2][19:21] not in {"17", "18"}:
                continue
            with gzip.open(checked_path(raw, r[2])) as f:
                entity = json.load(f)["entity"]
            a = next(
                e["vehicle"]["position"]
                for e in entity
                if e.get("vehicle", {}).get("trip", {}).get("tripId") == r[3]
            )
            pt = Point(*TO_GRID(a["longitude"], a["latitude"]))
            pk = sections["061300170"].path.project(pt)
            if 3680 < pk < 6910 and sections["130-VILLALLANA-I"].path.distance(pt) >= 80:
                self.assertEqual(r[0][:10], r[1][:10])
                self.assertLess(r[6], 10)
                m[r[2][19:21], r[3][:5]].add(pt)
        # Exigimos varias posiciones diferentes por tren y día. El 04190
        # figura dos veces en el original con las mismas coordenadas.
        self.assertEqual(
            {k: len(v) for k, v in m.items() if len(v) > 1},
            {
                ("17", "04060"): 2,
                ("17", "04170"): 3,
                ("17", "04190"): 3,
                ("18", "04060"): 5,
                ("18", "04080"): 5,
                ("18", "04110"): 5,
                ("18", "04140"): 5,
                ("18", "04170"): 4,
                ("18", "04190"): 5,
            },
        )

    def test_pasos_de_asturias_por_dia_sin_duplicar_las_ramas_del_04140(self):
        import gzip
        import json
        from collections import defaultdict
        from datetime import datetime
        from zoneinfo import ZoneInfo

        from shapely import Point

        from red import ROOT, TO_GRID, checked_path

        sections = self.network.sections
        sources = json.loads((ROOT / "fuentes.json").read_text())
        groups = defaultdict(list)
        for key, source in sorted(sources.items()):
            if not key.startswith(("posiciones-2026-12-19_", "posiciones-2026-12-20_")):
                continue
            with gzip.open(checked_path(sources, key)) as f:
                obj = json.load(f)
            date = datetime.fromtimestamp(
                int(obj["header"]["timestamp"]), ZoneInfo("Europe/Madrid")
            ).date()
            # También hay una captura a las 00:21 del 19 cuya cabecera aún cae el 18.
            # No es una de las circulaciones de las dos jornadas que se contrastan.
            if date.day not in (19, 20):
                continue
            self.assertEqual(date, datetime.fromisoformat(source["consulta"]).date())
            seen = set()
            for item in obj["entity"]:
                v = item.get("vehicle", {})
                number = v.get("trip", {}).get("tripId", "")[:5]
                if number not in ("04110", "04140", "04280", "12100") or not v.get("position"):
                    continue
                coord = v["position"]
                pt = Point(*TO_GRID(coord["longitude"], coord["latitude"]))
                if (number, pt) in seen:
                    continue
                seen.add((number, pt))
                for code, parallel in [
                    ("061300170", "130-VILLALLANA-I"),
                    ("061320010", "061300190"),
                    ("061320020", "061300190"),
                    ("061300190", "061320020"),
                ]:
                    path = sections[code].path
                    if path.distance(pt) > 10 or sections[parallel].path.distance(pt) < 80:
                        continue
                    if code == "061300190" and sections["061320010"].path.distance(pt) < 80:
                        continue
                    groups[date.day, number, "Lena" if code == "061300170" else "Padrún"].append(
                        (code, pt)
                    )
        lena = {
            (d, n): len({p for _, p in ps}) for (d, n, part), ps in groups.items() if part == "Lena"
        }
        self.assertEqual(
            lena,
            {
                (19, "04110"): 3,
                (19, "04140"): 5,
                (19, "04280"): 4,
                (20, "04110"): 5,
                (20, "04140"): 5,
            },
        )
        for d, n, count in [(19, "04110", 4), (20, "04140", 6)]:
            points = groups[d, n, "Padrún"]
            self.assertEqual(len({p for _, p in points}), count)
            self.assertEqual({k for k, _ in points}, {"061320010", "061320020"})
        contradiccion = groups[19, "12100", "Padrún"]
        # Un punto junto al límite entre las dos secciones de la 132
        # puede caer dentro del margen de ambas. Se cuenta una sola vez.
        por_tunel = {p for k, p in contradiccion if k == "061300190"}
        por_estacion = {p for k, p in contradiccion if k in {"061320010", "061320020"}}
        self.assertEqual((len(por_tunel), len(por_estacion)), (3, 1))
        self.assertFalse(por_tunel & por_estacion)

    def test_la_132_no_se_extiende_a_otros_numeros_ni_a_la_vuelta(self):
        from contraste_horario import por_olloniego

        original = {"leon-oviedo-gijon:padrun-sur:padrun-norte", "otro"}
        esperado = {"variante-olloniego:padrun-sur:padrun-norte", "otro"}
        for n, d, fin in [
            ("04060", 15, "15100"),
            ("04110", 16, "15100"),
            ("04140", 16, "15203"),
            ("04060", 17, "15100"),
            ("04170", 20, "15122"),
            ("04060", 18, "15100"),
            ("04170", 18, "15122"),
            ("04110", 19, "15100"),
            ("04140", 20, "15203"),
        ]:
            dia = f"2026-12-{d}"
            calls = ["15211", fin]
            self.assertEqual(por_olloniego(original, "renfe", n, dia, calls), esperado)
            for op, num, fecha, seq in [
                ("renfe", n, dia, calls[::-1]),
                ("renfe", n, "2026-12-21", calls),
                ("renfe", "12100", dia, calls),
                ("otro", n, dia, calls),
            ]:
                self.assertEqual(por_olloniego(original, op, num, fecha, seq), original)
        self.assertIsNone(por_olloniego(None, "renfe", "04110", "2026-12-19", ["15211", "15100"]))
        # La posición de una sola sección el 16 no permite acreditar el paso completo.
        self.assertEqual(
            por_olloniego(original, "renfe", "04060", "2026-12-16", ["15211", "15100"]),
            original,
        )

    def test_el_padrun_no_suma_dos_veces_la_plataforma_comun(self):
        arc = self.axes["132"]
        self.assertEqual(arc.stations, ("padrun-sur", "15207", "padrun-norte"))
        self.assertEqual(
            [(leg.part.section.key, leg.part.length) for leg in arc.steps],
            [("061320020", 2426), ("061320010", 1486)],
        )
        self.assertEqual(arc.length, 3912)
        self.assertEqual(5320 - arc.length, 1304 + 104)
        self.assertNotIn("15207", self.axes["984"].stations)

    def test_olloniego_se_acredita_por_viaje_en_las_dos_secciones_el_18(self):
        for viaje, cantidad in (("0406012026-12-17", 3), ("0417012026-12-18", 7)):
            muestra = [
                v
                for v in positions(self.network)
                if v[3] == viaje
                and v[2].startswith("posiciones-2026-12-18_")
                and v[5].startswith("06132")
                and not v[7]
            ]
            self.assertEqual(len(muestra), cantidad)
            self.assertEqual({v[5] for v in muestra}, {"061320010", "061320020"})
            self.assertTrue(all(v[0][:10] == v[1][:10] == "2026-12-18" for v in muestra))
            self.assertTrue(all(v[6] < 10 for v in muestra))

    def test_leon_distingue_la_salida_por_quintana_y_las_vias_paralelas(self):
        horas = {
            ("00621", "132515"): "068360020",
            ("00621", "132627"): "068380010",
            ("00621", "133451"): "110840090",
            ("00622", "171542"): "110840090",
            ("00622", "173542"): "068380010",
            ("04088", "075524"): "068360020",
            ("04088", "075700"): "068380010",
            ("04179", "201912"): "110840090",
            ("04179", "202913"): "068380010",
            ("04179", "203113"): "068360020",
            ("12601", "123457"): "068380010",
            ("12601", "123721"): "068360020",
            ("12604", "193627"): "068380010",
            ("12613", "071253"): "068360020",
        }
        obs = {
            (r[3][:5], r[2][-6:]): r[5:]
            for r in positions(self.network)
            # La fecha del identificador de Renfe puede preceder al día del paso.
            if r[2].startswith("posiciones-2026-12-17_")
            and r[1].startswith("2026-12-17")
            and r[3].endswith(
                "2026-12-16"
                if r[3][:5] in {"04060", "04161", "12601", "12604", "12613"}
                else "2026-12-17"
            )
        }
        for key, section in horas.items():
            via, d, other = obs[key]
            self.assertEqual((via, other), (section, ""))
            self.assertLess(d, 1)
        # En los cambiadores la vía más cercana no identifica por sí sola el paso.
        for key, section in [
            (("00621", "133027"), "061820010"),
            (("00622", "172718"), "111800010"),
            (("04060", "074500"), "061840010"),
            (("04060", "074724"), "111860010"),
            (("04161", "183119"), "061840010"),
        ]:
            via, _, other = obs[key]
            self.assertTrue(other)
            self.assertIn(section, [via, *other.split()])

    def test_las_dos_entradas_de_leon_se_separan_en_las_agujas(self):
        for eje, rama in (("186", "061840010"), ("180", "061820010")):
            sec = self.network.sections[rama]
            self.assertLess(
                self.network.points[sec.destination].distance(Point(sec.path.coords[-1])), 10
            )
            self.assertEqual(sec.gauge, "I")
            self.assertIn(rama, {leg.part.section.key for leg in self.axes[eje].steps})
        parts = [p for p in self.network.parts.values() if p.section.key == "061300070"]
        self.assertEqual(sum(i.length for i in parts), 3780)
        self.assertTrue(any(i.a == "aguja-184" and i.b == "B1507" for i in parts))

    def test_la_800_por_lugo_cuenta_solo_una_vez_los_trenes_de_ferrol_desde_betanzos(self):
        linea = self.axes["800"]
        partes = [s.part for s in linea.cut("20300", "31412")]
        self.assertEqual(
            [v.section.key for v in partes],
            [f"068000{i}0" for i in (13, 14, 15, 16, 17, 18, 18, 19, 20, 21)],
        )
        self.assertEqual(
            [v.length for v in partes],
            [35057, 34538, 4062, 37217, 51210, 400, 19938, 400, 2800, 2186],
        )
        self.assertEqual(sum(v.length for v in partes), 187808)
        self.assertEqual([s.part for s in linea.cut("20400", "31412")], partes[-5:])
        self.assertEqual(partes[-5].a, "20400")
        self.assertEqual(partes[-1].b, "31412")
        self.assertEqual(sum(v.length for v in partes[-5:]), 25724)
        for code, section, metres in [("800", "068000210", 114), ("822", "068220150", 115)]:
            tramos = [v for v in self.network.parts.values() if v.section.key == section]
            self.assertEqual(len(tramos), 2)
            a, b = sorted(tramos, key=lambda v: v.start)
            self.assertEqual((a.b, b.a, b.b, b.length), ("31412", "31412", f"fondo-{code}", metres))
            self.assertEqual(a.length + b.length, a.section.length)

    def test_el_ferrocarril_de_la_costa_no_comparte_via_con_la_linea_de_betanzos(self):
        costa = self.axes["740"]
        ferrol = costa.cut("21010", "05193")
        self.assertEqual(
            [s.part.section.key for s in ferrol], [f"0874000{i}0" for i in range(1, 8)]
        )
        self.assertEqual(sum(s.part.length for s in ferrol), 146310)
        self.assertEqual(sum(s.part.length for s in costa.cut("05139", "21010")), 52592)
        self.assertEqual(
            [s.part.key for s in costa.cut("05193", "21010")], [s.part.key for s in ferrol[::-1]]
        )
        otros = [*self.axes["804"].steps, *costa.cut("05193", "05325")]
        self.assertTrue({s.part.key for s in ferrol}.isdisjoint(s.part.key for s in otros))

    def test_la_costa_de_lugo_a_asturias_y_la_inversion_en_trubia(self):
        costa = self.axes["740"].cut("05193", "05325")
        self.assertEqual(sum(s.part.length for s in costa), 122982)
        self.assertIn(("05299", "05297"), [(s.origin, s.destination) for s in costa])
        self.assertGreater(self.axes["740"].cut("05299", "05297")[0].part.length, 3000)
        via_pravia = self.axes["762"]
        via_oviedo = self.axes["760"]
        self.assertNotIn("05308", via_pravia.stations)
        self.assertIn("paso-762-soto", via_pravia.stations)
        self.assertIn("05308", via_oviedo.stations)
        viaje = [*via_pravia.cut("05325", "05311"), *via_oviedo.cut("05311", "15211")]
        (acceso,) = via_oviedo.cut("aguja-trubia", "05311")
        self.assertEqual(acceso.part.length, 291)
        self.assertEqual(
            [s.origin for s in viaje if s.part == acceso.part], ["aguja-trubia", "05311"]
        )
        self.assertEqual(sum(s.part.length for s in viaje), 28574 + 12109)
        self.assertEqual(sum({s.part.key: s.part.length for s in viaje}.values()), 40392)
        self.assertEqual(
            [s.reverse() for s in reversed(via_pravia.steps)],
            list(via_pravia.cut("05311", "05325")),
        )

    def test_oviedo_santander_por_llanes_y_la_corredoria(self):
        costa = self.axes["770"]
        cantabria = self.axes["780"]
        tren = costa.cut("15211", "14223")
        self.assertEqual(sum(s.part.length for s in tren), 216929)
        self.assertEqual([s.reverse() for s in reversed(tren)], list(costa.cut("14223", "15211")))
        self.assertEqual(
            [s.part.key for s in tren],
            [s.part.key for s in (*costa.cut("15211", "05571"), *costa.cut("05571", "14223"))],
        )
        self.assertIn("15217", costa.stations)
        self.assertIn("05621", costa.stations)
        self.assertTrue({s.part.key for s in tren}.isdisjoint(s.part.key for s in cantabria.steps))

    def test_betanzos_una_via_dos_pasos_por_el_acceso_a_la_estacion(self):
        ocho = self.axes["800"]
        cuatro = self.axes["804"]
        camino = [*ocho.cut("31412", "20400"), *cuatro.cut("20400", "21010")]
        (comun,) = ocho.cut("20400", "aguja-804")
        self.assertEqual(comun.part.length, 400)
        self.assertEqual([s.origin for s in camino if s.part == comun.part], ["aguja-804", "20400"])
        self.assertEqual(sum(s.part.length for s in cuatro.cut("aguja-804", "21010")), 42451)
        self.assertEqual(sum(s.part.length for s in camino), 25724 + 400 + 42451)
        self.assertEqual(sum({s.part.key: s.part.length for s in camino}.values()), 25724 + 42451)
        self.assertNotIn("21006", cuatro.stations)
        self.assertNotIn("21011", cuatro.stations)

    def test_el_celta_usa_el_enlace_sin_pasar_por_la_estacion_de_guillarei(self):
        mino = self.axes["810-mino"]
        self.assertEqual(mino.scope, "MD")
        self.assertEqual(self.axes["810"].scope, "AV+MD")
        self.assertEqual(sum(s.part.length for s in mino.steps), 129949)
        celta = [
            *mino.cut("22308", "A2220"),
            *self.axes["816"].cut("A2220", "A2240"),
            *self.axes["814"].cut("A2240", "22403"),
        ]
        self.assertEqual(
            [s.part.section.key for s in celta],
            [
                "068120010",
                "068100070",
                "068100060",
                "068100060",
                "068160010",
                "068140020",
                "068140025",
            ],
        )
        self.assertNotIn("22200", [s.origin for s in celta])
        self.assertEqual(sum(s.part.length for s in celta[-3:]), 988 + 1942 + 2700)

    def test_desde_redondela_comparten_la_aguja_el_mino_y_la_824(self):
        mino = self.axes["810-mino"].cut("22300", "A2220")
        arcade = self.axes["824"].cut("22300", "B2300")
        self.assertEqual(arcade[0].part, mino[0].part)
        self.assertEqual((arcade[0].destination, arcade[0].part.length), ("aguja-824", 334))
        self.assertEqual(sum(s.part.length for s in arcade[1:]), 1648 + 5800)
        self.assertEqual(sum(s.part.length for s in mino), 24230)
        self.assertEqual(
            {s.part.key for s in arcade} & {s.part.key for s in mino}, {mino[0].part.key}
        )
        self.assertEqual(
            self.axes["824"].cut("B2300", "31400"), self.axes["850"].cut("B2300", "31400")
        )

    def test_portela_y_padron_distinguen_tres_itinerarios_en_ambos_sentidos(self):
        for salida in ("22308", "08223"):
            for llamadas, portela, padron in (
                (("23005", "23009", "23010", "23011"), True, True),
                (("23009", "23010", "23011"), False, True),
                ((), False, False),
            ):
                viaje = (salida, "23004", *llamadas, "31400")
                ida, vuelta = [
                    itinerary(self.axes, self.rules, "MD", seq, "renfe")[0]
                    for seq in (viaje, viaje[::-1])
                ]
                self.assertTrue(ida, viaje)
                self.assertEqual(tuple(s.reverse() for s in ida[::-1]), vuelta)
                claves = {s.part.section.key for s in ida}
                self.assertEqual("068240004" in claves, salida == "22308")
                self.assertEqual("068500020" in claves, salida == "08223")
                self.assertEqual("068280003" in claves, portela)
                self.assertEqual("068240027" in claves, not portela)
                self.assertEqual("068180020" in claves, padron)
                self.assertEqual("068240042" in claves, not padron)
                self.assertEqual(len({s.part.key for s in ida}), len(ida))

    def test_el_mino_termina_el_tren_en_guillarei_en_ambos_sentidos(self):
        paradas = ("20200", "20300", "22100", "22102", "22200")
        for seq in (paradas, paradas[::-1]):
            route = itinerary(self.axes, self.rules, "MD", seq, "renfe")[0]
            self.assertTrue(route)
            self.assertNotIn("068100050", {s.part.section.key for s in route})
            self.assertEqual(
                sum(s.part.length for s in route), 156101 + 26780 + 50008 + 2200 + 15234
            )

    def test_la_046_no_acredita_la_336_aunque_las_dos_compartan_la_354(self):
        lav = ["lav-monforte-murcia"]
        acceso = object()
        for tramo in ("004", "010", "020", "030", "040", "045", "055"):
            self.assertIsNone(geometria_de_rama("033360" + tramo, lav, {}, acceso))
        for tramo in ("133540020", "133540030"):
            self.assertIs(geometria_de_rama(tramo, lav, {}, acceso), acceso)

    def test_la_lav_sola_no_acredita_los_tramos_convencionales_de_toro_y_coreses(self):
        for section in ("068200005", "068200015", "068200025", "068220015", "068220020"):
            self.assertIsNone(geometria_de_rama(section, ["lav-olmedo-ourense"], {}, object()))
        self.assertIsNone(geometria_de_rama("169820065", ["medina-zamora-sanabria"], {}, object()))

    def test_medina_comparte_el_tronco_pero_exige_pasada_por_el_cambiador(self):
        av, ramal = self.axes["982"], self.axes["190"]
        desvio = "medina-av-salamanca"
        ambas = av.cut("08240", desvio)
        self.assertEqual(ambas, ramal.cut("08240", desvio))
        self.assertEqual([(t.part.section.key, t.part.length) for t in ambas], [("169820020", 760)])
        separados = ramal.cut(desvio, "B3200")
        self.assertEqual(
            [(t.part.section.key, t.part.length) for t in separados],
            [("161900010", 461), ("011880010", 2953)],
        )
        s = self.network.sections
        self.assertEqual(s["011200003"].length + s["011200005"].length, 24640)
        self.assertEqual(s["011200003"].length, 6727)
        self.assertIn(self.network.points[desvio].coords[0], s["169820020"].path.coords)
        for nodo, claves in (
            (desvio, [("161900010", 0)]),
            ("08241", [("161900010", -1), ("011880010", 0)]),
            ("B3200", [("011880010", -1), ("011200003", -1), ("011200005", 0)]),
            ("B3019", [("068200025", -1), ("169820050", -1), ("169820065", 0)]),
            ("B3021", [("169820065", -1), ("068220015", 0)]),
        ):
            for clave, i in claves:
                self.assertEqual(s[clave].path.coords[i], self.network.points[nodo].coords[0])
        for clave in ["161900010", "011880010"]:
            self.assertIsNone(geometria_de_rama(clave, ["lav-olmedo-ourense"], {}, object()))
        self.assertIsNone(
            geometria_de_rama("169820020", ["enlace-medina-av-salamanca"], {}, object())
        )

    def test_zamora_tiene_dos_salidas_y_una_sola_via_mixta_hasta_valorio(self):
        regional, av = self.axes["820"], self.axes["982"]
        for axis, key, metros in [(regional, "068200025", 490), (av, "169820050", 475)]:
            salida = axis.cut("30200", "B3019")
            self.assertEqual({s.part.section.key for s in salida}, {key})
            self.assertEqual(sum(s.part.length for s in salida), metros)
        comun = regional.cut("B3019", "B3021")
        self.assertEqual(comun, av.cut("B3019", "B3021"))
        self.assertEqual(sum(s.part.length for s in comun), 2405)
        self.assertEqual({s.part.section.key for s in comun}, {"169820065"})
        paradas = (
            "10600",
            "10504",
            "10503",
            "10502",
            "10501",
            "10500",
            "31002",
            "31006",
            "30200",
            "31104",
            "31106",
            "31107",
            "31108",
            "31109",
            "31112",
            "31200",
        )
        for stops in [paradas, paradas[::-1]]:
            route = itinerary(self.axes, self.rules, "MD", stops, "renfe")[0]
            rec = [
                s
                for s in route
                if s.part.section.key
                in {"068200005", "068200015", "068200025", "169820065", "068220015", "068220020"}
            ]
            self.assertEqual(sum(s.part.length for s in rec), 196250)
            self.assertNotIn("169820050", {s.part.section.key for s in route})
            self.assertEqual(len(rec), len({s.part.key for s in rec}))

    def test_las_dos_salidas_de_zafra_comparten_la_via_hasta_la_aguja(self):
        eje = self.axes["512"]
        (comun,) = eje.cut("40100", "aguja-512")
        self.assertEqual(comun, self.axes["516"].cut("40100", "aguja-512")[0])
        self.assertEqual(comun.part.length, 436)
        self.assertEqual(sum(s.part.length for s in eje.cut("aguja-512", "limite-512")), 180_774)
        (paralela,) = eje.cut("limite-512", "aguja-huelva")
        self.assertEqual(paralela.part.length, 1298)
        acceso = self.axes["440"]
        self.assertEqual(sum(t.part.length for t in acceso.cut("43023", "aguja-huelva")), 1275)
        self.assertEqual(sum(t.part.length for t in acceso.cut("aguja-huelva", "43019")), 2519)
        for cabecera in ("40100 42005 42006 42008", "42008"):
            viajeros = tuple((cabecera + " 42009 42012 42013 42015 42020 43019").split())
            trayecto = (*eje.cut(viajeros[0], "aguja-huelva"), *acceso.cut("aguja-huelva", "43019"))
            for seq in (viajeros, viajeros[::-1]):
                ruta, estado = itinerary(self.axes, self.rules, "MD", seq, "renfe")
                self.assertEqual(estado, "asignado")
                self.assertEqual(
                    [s.part.key for s in ruta],
                    [s.part.key for s in (trayecto if seq == viajeros else trayecto[::-1])],
                )
                self.assertEqual(len(ruta), len({s.part.key for s in ruta}))

    def test_los_regionales_de_extremadura_se_separan_en_zafra(self):
        norte = tuple("37500 40002 40004 40005 40006 40008 40100".split())
        sur = tuple("40105 40107 40108 40113 40115 40119 40122 50700".split())
        eje = self.axes["516"]
        for seq in (norte, norte[::-1]):
            ruta, estado = itinerary(self.axes, self.rules, "MD", seq, "renfe")
            self.assertEqual(estado, "asignado")
            self.assertEqual(ruta, eje.cut(seq[0], seq[-1]))
            self.assertEqual(sum(s.part.length for s in ruta), 65_190)
            self.assertEqual({s.part.section.key for s in ruta}, {"045160010"})
        for origen in (("30002", "35400"), ("35400",)):
            tren = origen + norte + sur + ("51003",)
            for seq, desde, hasta in (
                (tren, "37500", "aguja-rosales"),
                (tren[::-1], "aguja-rosales", "37500"),
            ):
                ruta, estado = itinerary(self.axes, self.rules, "MD", seq, "renfe")
                self.assertEqual(estado, "asignado")
                tramos = tuple(s for s in ruta if s.part.section.key.startswith("04516"))
                self.assertEqual(tuple(eje.cut(desde, hasta)), tramos)
                self.assertEqual(sum(s.part.length for s in tramos), 204_300)
                self.assertEqual(len({s.part.section.key for s in tramos}), 7)
                self.assertEqual(len(tramos), len({s.part.key for s in tramos}))

    def test_por_lora_no_se_cruza_el_anden_de_los_trenes_de_extremadura(self):
        tren = tuple("50500 50504 50506 50507 50600 51003".split())
        eje = self.axes["400"]
        acceso = eje.cut("aguja-rosales", "B5101")
        self.assertEqual(sum(x.part.length for x in acceso), 27959)
        self.assertEqual(sum(x.part.length for x in eje.cut("50500", "B5101")), 122874)
        for seq in (tren, tren[::-1]):
            ruta, estado = itinerary(self.axes, self.rules, "MD", seq, "renfe")
            self.assertEqual(estado, "asignado")
            self.assertEqual(ruta, eje.cut(seq[0], seq[-1]))
            nodos = {s.destination for s in ruta}
            self.assertIn("rosales-400", nodos)
            self.assertIn("aguja-rosales", nodos)
            self.assertNotIn("50700", nodos)
            self.assertEqual(len(ruta), len({s.part.key for s in ruta}))

    def test_los_regionales_de_caceres_terminan_antes_de_la_frontera(self):
        paradas = ("35400", "35402", "35405", "35406")
        for seq in (paradas, paradas[::-1]):
            ruta, estado = itinerary(self.axes, self.rules, "MD", seq, "renfe")
            self.assertEqual(estado, "asignado")
            self.assertEqual(ruta, self.axes["502"].cut(seq[0], seq[-1]))
            self.assertEqual(sum(s.part.length for s in ruta), 87_200)
            self.assertEqual({s.part.section.key for s in ruta}, {"055020004", "055020006"})
            self.assertEqual(len(ruta), len({s.part.key for s in ruta}))
            self.assertNotIn("35407", {s.destination for s in ruta})

    def test_de_ourense_a_santiago_los_accesos_son_comunes_a_las_dos_plataformas(self):
        antigua = self.axes["822-ant"]
        rapida = self.axes["082"]
        for origen, destino in (("22100", "B0860"), ("B0861", "31400")):
            self.assertEqual(antigua.cut(origen, destino), rapida.cut(origen, destino))
        ramal = antigua.cut("B0860", "B0861")
        self.assertEqual(sum(s.part.length for s in ramal), 125671)
        self.assertEqual(
            {s.part.section.key for s in ramal},
            {"068220083", "068220090", "068220100", "068220111"},
        )
        self.assertTrue(
            {s.part.key for s in ramal}.isdisjoint(s.part.key for s in rapida.cut("22100", "31400"))
        )
        for stops in (("22100", "31304"), ("22100", "31303", "31304", "31306", "31308", "31400")):
            for seq in (stops, stops[::-1]):
                route = itinerary(self.axes, self.rules, "MD", seq, "renfe")[0]
                self.assertEqual(tuple(route), tuple(antigua.cut(seq[0], seq[-1])))
                if len(stops) == 2:
                    self.assertNotIn("068220111", {s.part.section.key for s in route})
        self.assertNotEqual(antigua.cut("22100", "31400"), rapida.cut("22100", "31400"))

    def test_el_sil_cambia_de_linea_en_monforte_sin_solapar_tramos(self):
        p = [s.part for s in self.axes["800"].cut("20200", "20300")]
        o = [s.part for s in self.axes["810"].cut("20300", "22100")]
        self.assertEqual(
            [s.section.key for s in p], ["068000085", "068000095", "068000105", "068000120"]
        )
        self.assertEqual([s.section.key for s in o], ["068100010", "068100020"])
        self.assertEqual([v.length for v in p], [14771, 7577, 36314, 51439])
        self.assertEqual([v.length for v in o], [28183, 17817])
        self.assertEqual(sum(v.length for v in p + o), 156101)
        self.assertEqual(p[-1].b, o[0].a)
        self.assertEqual(p[-1].b, "20300")

    def test_la_800_de_quintana_raneros_a_ponferrada_pasa_por_astorga_y_folgoso(self):
        steps = self.axes["800"].steps
        tramo = [
            s.part for s in steps if s.part.section.key in ("068000050", "068000060", "068000070")
        ]
        self.assertEqual(
            [(v.a, v.b) for v in tramo],
            [("20002", "20100"), ("20100", "20105"), ("20105", "20200")],
        )
        self.assertEqual([v.length for v in tramo], [41825, 32244, 44396])
        self.assertEqual(sum(v.length for v in tramo), 118465)

    def test_la_144_empieza_en_villabona_y_termina_en_aviles(self):
        steps = self.axes["144"].steps
        self.assertEqual([s.part.section.key for s in steps], ["061440010", "061440020"])
        arm = self.network.sections["061440010"]
        self.assertLess(self.network.points["15301"].distance(Point(arm.path.coords[0])), 15)
        self.assertEqual(arm.length, 10723 - 252)
        self.assertEqual(steps[-1].part.b, "16403")
        self.assertEqual(sum(s.part.length for s in steps), 17700 - 252)

    def test_el_04193_sale_de_la_084_hacia_la_164_sin_ocultar_las_paralelas(self):
        # Se conserva la hora de cabecera de Renfe separada de la hora de descarga.
        # Durante la maniobra hay puntos próximos a dos vías y otro fuera del margen.
        muestras = {
            fila[2][-6:]: fila[4:]
            for fila in positions(self.network)
            if fila[3] == "0419312026-12-17" and fila[2].startswith("posiciones-2026-12-17_203")
        }
        for clave, tramo, otros in (
            ("203201", "110840010", ""),
            ("203449", "111580010", "110840020"),
            ("203625", "111580010", "110840020"),
            ("203801", "011640006", ""),
        ):
            estado, via, distancia, paralela = muestras[clave]
            self.assertEqual((estado, via, paralela), ("posición", tramo, otros))
            self.assertLess(distancia, 1)
        self.assertEqual(muestras["203713"], ("fuera del margen", "", "", ""))

    def test_los_enlaces_de_cerrato_se_miden_entre_agujas(self):
        vias = self.network.sections
        soto = vias["111700010"]
        estandar = vias["111580010"]
        iberico = vias["011560010"]
        self.assertEqual((soto.origin, soto.destination), ("aguja-170", "aguja-170-este"))
        self.assertEqual(soto.length, 4388)
        self.assertEqual((estandar.origin, estandar.destination), ("aguja-158", "08201"))
        self.assertEqual((iberico.origin, iberico.destination), ("08201", "B1401"))
        self.assertNotEqual(estandar.gauge, iberico.gauge)
        self.assertEqual(estandar.path.coords[-1], iberico.path.coords[0])
        self.assertTrue(1320 < estandar.path.length < 1340)
        self.assertTrue(410 < iberico.path.length < 430)
        self.assertNotEqual(iberico.path, vias["011640003"].path)

    def test_santander_por_venta_de_banos_y_por_el_cambiador(self):
        for escala in (True, False):
            via = ("11000",) if escala else ()
            ida = ("10600", *via, "14100", "14114", "14202", "14213", "14223")
            for paradas in (ida, ida[::-1]):
                pasos, estado = itinerary(self.axes, self.rules, "MD", paradas, "renfe", "")
                self.assertEqual(estado, "asignado")
                self.assertEqual(
                    (pasos[0].origin, pasos[-1].destination), (paradas[0], paradas[-1])
                )
                puntos = [p.origin for p in pasos]
                self.assertEqual("11000" in puntos, escala)
                self.assertEqual(puntos.count("08201"), int(not escala))
                self.assertEqual(puntos.count("B1401"), int(not escala))
                self.assertEqual(puntos.count("A1500"), 1)
                self.assertNotIn("aguja-170-este", puntos)

    def test_valladolid_miranda_se_separa_por_numero_en_ambos_sentidos(self):
        normal = ("10600", "11014", "11200")
        for paradas in (normal, normal[::-1]):
            recorridos = {}
            for n in ("37631", "37632", "37167", "37267", "37086", "37186", "99999"):
                via = paso_burgos("renfe", "MD", paradas, n)
                pasos, estado = itinerary(self.axes, self.rules, "MD", paradas, "renfe", via)
                if n == "99999":
                    self.assertEqual((pasos, estado), ((), "sin asignar"))
                    continue
                self.assertEqual(estado, "asignado")
                self.assertEqual(
                    (pasos[0].origin, pasos[-1].destination), (paradas[0], paradas[-1])
                )
                puntos = [p.origin for p in pasos]
                clasica = n in {"37631", "37632"}
                self.assertEqual("11000" in puntos, clasica)
                self.assertEqual("08020" in puntos, not clasica)
                self.assertEqual("B0814" in puntos, not clasica)
                recorridos[n] = Pattern("renfe", "MD", paradas, via=via).key
            self.assertEqual(recorridos["37631"], recorridos["37632"])
            self.assertEqual(recorridos["37167"], recorridos["37086"])
            self.assertNotEqual(recorridos["37167"], recorridos["37631"])
        self.assertEqual(paso_burgos("renfe", "AV", normal, "37167"), "")
        self.assertEqual(paso_burgos("renfe", "MD", normal[:2], "37167"), "")
        self.assertEqual(paso_burgos("sncf", "MD", normal, "37167"), "")

    def test_el_valle_del_jalon_solo_cuenta_para_av_hasta_grisen(self):
        eje = "200-este"
        axis = self.axes[eje]
        checks = reviewed_intervals(self.axes, read_table("revisiones"))
        av = checks[eje, "AV"]
        md = checks[eje, "MD"]
        self.assertEqual(av, review_parts(axis, "A7070:70706,70800:04040"))
        self.assertEqual(md, review_parts(axis, "70101:04040"))
        self.assertEqual(checks["200-centro", "MD"], review_parts(self.axes["200-centro"], "-"))
        self.assertNotIn(("930", "MD"), checks)
        self.assertLess(av, md)
        self.assertTrue(review_parts(axis, "A7070:70706") <= av)
        self.assertFalse(av & review_parts(axis, "70706:70800"))
        self.assertTrue(review_parts(axis, "A7070:70800") <= md)
        both = {"eje": eje, "ámbito": "AV+MD", "intervalos": "70800:04040"}
        with self.assertRaisesRegex(ValueError, "duplicada"):
            reviewed_intervals(self.axes, [both, {**both, "ámbito": "AV"}])
        with self.assertRaisesRegex(ValueError, "ajeno"):
            reviewed_intervals(self.axes, [{**both, "ámbito": "Cercanías"}])

    def test_transbordos_no_suman_trenes_y_terminan_en_los_puntos_del_aviso(self):
        plans = list(read_table("suspensiones"))
        rows = list(read_table("infraestructura-suspendida"))
        sources = json.loads((ROOT / "fuentes.json").read_text())
        today = date(2026, 12, 16)
        held = suspended_parts(today, self.axes, plans, rows, sources)
        for axis, a, b, group in [
            ("400", "50500", "50202", "AV"),
            ("402", "03100", "A5031", "MD"),
            ("404", "A5030", "A0300", "MD"),
            ("410", "56310", "56312", "AV"),
            ("610", "65200", "A7080", "MD"),
            ("200-centro", "17000", "70101", "MD"),
            ("200-este", "70101", "70800", "MD"),
            ("810-mino", "22200", "aguja-824", "MD"),
        ]:
            self.assertEqual(
                {p for k, p, g in held if k == axis and g == group},
                {leg.part.key for leg in self.axes[axis].cut(a, b)},
            )
        self.assertEqual(
            {p for k, p, g in held if k == "400" and g == "MD"},
            review_parts(self.axes["400"], "50202:A5030,A5031:50413"),
        )
        eje_410 = self.axes["410"]
        norte = {p.part.key for p in eje_410.cut("50300", "B5601")}
        sur = {p.part.key for p in eje_410.cut("56310", "56312")}
        self.assertEqual({p for k, p, g in held if k == "410" and g == "MD"}, norte | sur)
        self.assertFalse((norte | sur) & {p.part.key for p in eje_410.cut("B5601", "56310")})
        self.assertEqual(sum(s.part.length for s in eje_410.cut("56100", "B5601")), 1008)
        self.assertEqual(self.axes["414"].length, 700)
        sierra_morena = [
            r
            for r in rows
            if r["eje"] in ("400", "402", "404", "410") and r["plan"] != "56310 56312"
        ]
        for when in (date(2026, 9, 5), date(2026, 12, 19)):
            self.assertFalse(suspended_parts(when, self.axes, plans, sierra_morena, sources))
        # El día 18 se volvió a consultar el aviso de los autobuses de Almería.
        self.assertEqual(
            set(suspended_parts(date(2026, 12, 18), self.axes, plans, sierra_morena, sources)),
            {("410", p, "MD") for p in norte},
        )
        almeria = [r for r in rows if r["plan"] == "56310 56312"]
        for when in (date(2024, 3, 4), date(2026, 12, 19)):
            self.assertFalse(suspended_parts(when, self.axes, plans, almeria, sources))
        with self.assertRaisesRegex(ValueError, "duplicada"):
            suspended_parts(today, self.axes, plans, rows + rows[:1], sources)
        with self.assertRaisesRegex(ValueError, "fuentes"):
            suspended_parts(today, self.axes, plans, rows, {})

    def test_teruel_separa_el_tronco_de_la_cim_de_los_accesos_compartidos(self):
        axis = self.axes["610"]
        self.assertEqual(axis.length, 314_836 + 11_313 + 700)
        self.assertEqual(axis.stations[-5:], ("B7081", "A7086", "B7082", "A7081", "A7080"))
        self.assertEqual(axis.stations[0], "65200")
        self.assertNotIn("04040", axis.stations)
        self.assertNotIn("65000", axis.stations)
        rows = [r for r in read_table("infraestructura-suspendida") if r["eje"] == "610"]
        plans = list(read_table("suspensiones"))
        sources = json.loads((ROOT / "fuentes.json").read_text())
        plan = next(p for p in plans if p["tramo"] == rows[0]["plan"])
        checked = date.fromisoformat(plan["revisión"])
        for day in (date(2025, 2, 16), date.fromordinal(checked.toordinal() + 1)):
            self.assertFalse(suspended_parts(day, self.axes, plans, rows, sources))
        held = suspended_parts(date(2026, 12, 17), self.axes, plans, rows, sources)
        self.assertEqual(set(held), {("610", s.part.key, "MD") for s in axis.steps})

    def test_antequera_separa_el_plan_a_ronda_de_los_trenes_de_osuna(self):
        rows = [r for r in read_table("infraestructura-suspendida") if r["eje"] in {"468", "428"}]
        held = suspended_parts(
            date(2026, 12, 18),
            self.axes,
            list(read_table("suspensiones")),
            rows,
            json.loads((ROOT / "fuentes.json").read_text()),
        )
        self.assertEqual(
            set(held),
            {("468", s.part.key, "MD") for s in self.axes["468"].cut("02030", "A0427")}
            | {("428", s.part.key, "AV") for s in self.axes["428"].steps},
        )
        self.assertNotIn(("468", "044180020:0-1000", "MD"), held)
        self.assertIn(("428", "044300100:0-2706", "AV"), held)

    def test_almuradiel_en_ambos_sentidos_sin_bajar_a_andalucia(self):
        for group, numbers, label in [
            ("MD", "17000 18000 60400 50100 50102 50202", "MD"),
            (
                "IC",
                "71801 04104 65422 65402 65312 65311 65300 65000 64100 60600 60500 60406 60400 50100 50102 50202",
                "AV",
            ),
        ]:
            codes = numbers.split()
            forward, result = itinerary(self.axes, self.rules, group, codes, "renfe")
            self.assertEqual(result, "asignado")
            self.assertEqual(scope_for(group, forward), label)
            self.assertEqual(forward[-1].destination, "50202")
            self.assertNotIn("50300", {leg.origin for leg in forward})
            reverse, _ = itinerary(self.axes, self.rules, group, codes[::-1], "renfe")
            self.assertEqual(reverse, tuple(step.reverse() for step in reversed(forward)))

    def test_limites_de_una_ficha_y_orden_inverso(self):
        axis = self.axes["100"]
        checked = review_parts(axis, "10600:17000,11014:11600")
        self.assertIn(axis.steps[0].part.key, checked)
        self.assertIn(axis.steps[-1].part.key, checked)
        self.assertTrue(all(x.part.key not in checked for x in axis.cut("10600", "11014")))
        with self.assertRaises(ValueError):
            review_parts(axis, "17000:10600,10400:10600")
        with self.assertRaises(ValueError):
            review_parts(axis, "17000:12345")

    def test_refuerzo_en_convencional_por_manzanares(self):
        pattern = Pattern("renfe", "AV+MD", ("18000", "37200"))
        pattern.days["renfe"].update(PAT_DAYS)
        pattern.trains["35816"].update(PAT_DAYS)
        self.assertTrue(supported(pattern))
        route, status = itinerary(
            self.axes, self.rules, pattern.group, pattern.sequence, pattern.operator
        )
        self.assertEqual(status, "asignado")
        self.assertEqual({leg.part.section.line for leg in route}, {"300", "400", "522"})
        back, _ = itinerary(
            self.axes, self.rules, pattern.group, pattern.sequence[::-1], pattern.operator
        )
        self.assertEqual(tuple(leg.reverse() for leg in reversed(route)), back)
        recorded = list(positions(self.network))
        for number, key in [
            ("35816", "033000090"),
            ("35816", "033000110"),
            ("35817", "044000010"),
            ("35822", "033000060"),
            ("35822", "033000080"),
        ]:
            self.assertIn(key, {leg.part.section.key for leg in route})
            self.assertTrue(
                any(
                    v[3].startswith(number) and v[5] == key and v[6] < 1 and not v[7]
                    for v in recorded
                )
            )
        self.assertTrue(
            any(v[3].startswith("35845") and v[4] == "supresión comunicada" for v in recorded)
        )
        pattern.days["renfe"].add(date(2026, 12, 17))
        self.assertFalse(supported(pattern))
        pattern.days["renfe"].remove(date(2026, 12, 17))
        pattern.trains["00001"].update(PAT_DAYS)
        self.assertFalse(supported(pattern))

    def test_canfranc_usa_la_212_en_los_dos_sentidos_y_vuelve_por_la_070(self):
        ramal = self.axes["204"]
        esperado = ["120700055", "022120010", "022040020", "022040030", "022040040", "022040050"]
        for a, b, claves in [("74200", "74217", esperado), ("74217", "74200", esperado[::-1])]:
            self.assertEqual([x.part.section.key for x in ramal.cut(a, b)], claves)
        self.assertEqual(
            [x.part.section.key for x in self.axes["204-directa"].cut("B7800", "A7400")],
            ["022040010"],
        )
        observadas = list(positions(self.network))
        for numero, muestras, tramos in [
            (
                "15645",
                ("084206", "084318", "084606", "085118", "085718", "085918"),
                ("022040020", "022120010", "120700055", "120700055", "120700055", "120700040"),
            ),
            (
                "15640",
                ("095959", "100111", "100511", "100559"),
                ("120700055", "120700055", "022120010", "022040020"),
            ),
        ]:
            for hora, seccion in zip(muestras, tramos, strict=True):
                filas = [
                    v
                    for v in observadas
                    if v[2] == "posiciones-2026-12-17_" + hora and v[3].startswith(numero)
                ]
                self.assertTrue(filas, (hora, numero))
                self.assertEqual({v[5] for v in filas}, {seccion})

    def test_los_dos_anchos_del_cambiador_de_zaragoza(self):
        ramal = self.axes["060"]
        esperado = ["120600010", "022900010"]
        self.assertEqual([x.part.section.key for x in ramal.cut("04031", "A7080")], esperado)
        self.assertEqual([x.part.section.key for x in ramal.cut("A7080", "04031")], esperado[::-1])
        observadas = list(positions(self.network))
        for numero, muestras in [
            ("00438", ("110801", "111044")),
            ("00622", ("113420", "113620")),
            # En sentido inverso solo se observa el tren antes y después de las agujas.
            ("00533", ("110249", "112332")),
        ]:
            tramos = esperado if numero != "00533" else ["022000250", "120540020"]
            for hora, seccion in zip(muestras, tramos, strict=True):
                filas = [
                    v
                    for v in observadas
                    if v[2] == "posiciones-2026-12-17_" + hora and v[3].startswith(numero)
                ]
                self.assertTrue(filas)
                self.assertEqual({v[5] for v in filas}, {seccion})
                self.assertTrue(all(v[6] < 1 for v in filas))

    def test_el_acceso_de_hospitalet_se_distingue_fuera_de_la_playa_de_vias(self):
        rec = {v[2]: v for v in positions(self.network) if v[3][:5] in {"18096", "17050", "15032"}}
        for source, number in [
            ("archivo-renfe-2026-12-15-17-20", "17050"),
            ("archivo-renfe-2026-12-15-23-12", "18096"),
            ("posiciones-2026-12-17_0011", "18096"),
            ("posiciones-2026-12-17_0012", "18096"),
        ]:
            row = rec[source]
            self.assertEqual((row[3][:5], row[5], row[7]), (number, "022760200", ""))
            self.assertLess(row[6], 1)
        self.assertIn("022000560", rec["archivo-renfe-2026-12-16-12-45"][7])
        self.assertIn("022500010", rec["posiciones-2026-12-17_0010"][7])

    def test_intercity_con_y_sin_linea_de_alta_velocidad(self):
        self.assertEqual(scope_for("IC", self.axes["984"].steps), "AV")
        self.assertEqual(scope_for("IC", self.axes["100"].steps), "otra LD en estudio")
        self.assertEqual(scope_for("IC", []), "por determinar")
        self.assertEqual(scope_for("MD", self.axes["984"].steps), "MD")

    def test_catalogo_por_codigo_y_por_gestor_sin_sumar_dos_ediciones(self):
        rows = list(compare_catalogue(self.network, {}, {}))
        coded = {row[0]: row for row in rows if row[0]}
        self.assertEqual(coded["I001"][2:5], ("19,8", "LFP-I001", 19800))
        self.assertIn("140100010", coded["010"][3])
        self.assertEqual(coded["RL2"][-1], "red autonómica")
        self.assertEqual(coded["E1"][-1], "red autonómica")
        self.assertEqual(sum(row[-1].startswith("puerto") for row in rows), 23)

    def test_el_haz_de_atocha_se_revisa_incluso_si_coincide_en_el_mapa(self):
        group = parallels(self.network)
        self.assertEqual(group["120500004"], ["120500004", "140100010"])
        self.assertEqual(group["120500004"], group["140100010"])
        self.assertNotIn("140100030", group)

    def test_sagrera_cubierta_sin_cambiar_la_longitud_oficial(self):
        south, north = [self.network.sections[s] for s in ("120500225", "120500235")]
        self.assertEqual((south.destination, north.origin), ("04320", "04320"))
        self.assertEqual(south.path.coords[-1], north.path.coords[0])
        self.assertEqual((south.length, north.length), (6691, 12813))
        union = LineString([*south.path.coords, *list(north.path.coords)[1:]])
        roof(union)
        with self.assertRaises(ValueError):
            roof(union, False)

    def test_portbou_separa_ambos_anchos_hasta_la_frontera(self):
        for limit, company, other, code, gauge, size in [
            ("C7931", "renfe", "sncf", "022700155", "I", 1198),
            ("SNCF-portbou", "sncf", "renfe", "677000-ES", "U", 1149),
        ]:
            track = self.network.sections[code]
            self.assertEqual((track.gauge, track.length), (gauge, size))
            for seq in [("79315", limit), (limit, "79315")]:
                path, reason = itinerary(self.axes, self.rules, "MD", seq, company)
                self.assertEqual(reason, "asignado")
                self.assertEqual([p.part.section.key for p in path], [code])
                self.assertEqual((path[0].origin, path[-1].destination), seq)
                self.assertFalse(itinerary(self.axes, self.rules, "MD", seq, other)[0])

    def test_pertus_hasta_el_limite_nacional(self):
        track = self.network.sections["LFP-I001"]
        self.assertEqual(track.length, 19800)
        self.assertLess(self.network.points["04313"].distance(Point(track.path.coords[0])), 10)
        self.assertEqual(self.network.points["LFP-frontera"], Point(track.path.coords[-1]))
        self.assertTrue(track.path.is_simple)
        self.assertGreater(track.path.length, 19000)
        self.assertLess(track.path.length, 19200)
        # La boca del túnel está a algo más de un kilómetro de la frontera.
        self.assertAlmostEqual(LineString(track.path.coords[-2:]).length, 1006.3, delta=0.1)
        route = self.axes["I001"].steps
        self.assertEqual(len(route), 1)
        self.assertEqual(route[0].part.section, track)

    def test_recorte_del_tubo_oriental_en_la_frontera(self):
        with tempfile.TemporaryDirectory() as folder:
            output = Path(folder) / "frontera.geojson"
            export_connection(output)
            feature = json.loads(output.read_text())
        self.assertEqual(feature["id"], "icgc-rtt-5423-es")
        start, end = feature["geometry"]["coordinates"]
        self.assertAlmostEqual(start[0], 2.86198772, places=7)
        self.assertAlmostEqual(start[1], 42.44593803, places=7)
        self.assertAlmostEqual(end[0], 2.86125817, places=7)
        self.assertAlmostEqual(end[1], 42.45495850, places=7)

    def test_no_inventa_un_enganche_en_la_frontera(self):
        links = [LineString([(0, 0), (1, 0)]), LineString([(1.12, 0), (2, 0)])]
        segment = chain(links, Point(0.1, 0), Point(1.9, 0))
        self.assertAlmostEqual(segment.length, 1.8)
        with self.assertRaisesRegex(ValueError, "enlace"):
            chain(links, Point(0.1, 0), Point(20, 0))

    def test_ida_y_vuelta_del_ramal(self):
        a, b = "60000", "92102"
        trips = [
            itinerary(self.axes, self.rules, "AV+MD", seq, "renfe")[0] for seq in [(a, b), (b, a)]
        ]
        self.assertTrue(trips[0])
        self.assertEqual(trips[0], tuple(t.reverse() for t in reversed(trips[1])))

    def test_una_directa_no_cuenta_dos_baipases_y_dos_entradas(self):
        a, b = "60000", "71801"
        direct = itinerary(self.axes, self.rules, "AV", (a, b), "renfe")[0]
        via = itinerary(self.axes, self.rules, "AV", (a, "04040", "78400", b), "renfe")[0]
        self.assertTrue(direct and via)
        self.assertFalse({"04040", "78400"}.intersection(e.origin for e in direct))
        self.assertTrue({"04040", "78400"}.issubset({e.origin for e in via}))
        self.assertFalse(ordered(("04040", "78400"), ["78400", "04040"]))
        self.assertEqual(
            itinerary(self.axes, self.rules, "AV", (a, "78400", "04040", b), "renfe")[0], ()
        )
        self.assertEqual(itinerary(self.axes, self.rules, "MD", ("79315", "C7931"), "sncf")[0], ())

    def test_cota_sobre_el_trazado_y_redondeo_conservador(self):
        class Recta:
            def distances(self, geometry, centres):
                # Distancia exacta a la recta y=0 de los puntos de un segmento.
                a, b = geometry.coords[0][1], geometry.coords[-1][1]
                return abs(a + (b - a) * centres), np.full(len(centres), "tramo")

        for distance in (0, 28, 36, 39):
            axis = LineString([(0, distance), (100, distance)])
            self.assertEqual(intervals(axis, 100, Recta())[:2], ([(0, 100)], ["tramo"]))
        far = LineString([(0, 41), (100, 41)])
        self.assertEqual(intervals(far, 100, Recta())[:2], ([], []))
        # Del metro 0 al 40,4 hay margen. Nunca se cuentan 41 ni se rellena
        # el extremo aunque el último metro esté cubierto en parte.
        cross = LineString([(0, 0), (0, 100)])
        for axis in (cross, cross.reverse()):
            spans, _, _ = intervals(axis, 101, Recta())
            self.assertEqual(len(spans), 1)
            self.assertIn(spans[0][1] - spans[0][0], (39, 40))
            self.assertEqual(spans[0][0] == 0, axis.coords[0][1] == 0)

    def test_union_de_solapes_y_plataformas_distintas(self):
        self.assertEqual(
            total([("a", 0, 30), ("a", 0, 30), ("a", 25, 40), ("a", 45, 50), ("b", 0, 30)]), 75
        )
        with self.assertRaises(ValueError):
            total([("a", 10, 8)])
        self.assertEqual(total([]), 0)

    def test_dos_referencias_no_cambian_los_metros(self):
        geo = LineString([(0, 0), (100, 0)])
        sec = Section("tramos", "id", "100", "a", "b", 123, "U", geo)
        split = list(divide(sec, {"x": Point(25, 2), "y": Point(50, 1)}))
        self.assertEqual([p.length for p in split], [31, 31, 61])
        self.assertEqual(intervals(None, 123, None), ([], [], None))

    def test_una_huella_divergente_bloquea_el_contraste(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            data = {
                "commit": "a" * 40,
                "base": "https://oniel.vercel.app/data/",
                "ficheros": [
                    {
                        "ruta": "index.json",
                        "coincide": True,
                        "sha256": hashlib.sha256(b"1").hexdigest(),
                    }
                ],
            }
            (d / "acta.json").write_text(json.dumps(data))
            (d / "index.json").write_text("2")
            with self.assertRaisesRegex(ValueError, "distinto"):
                verify_release(d)


if __name__ == "__main__":
    unittest.main()
