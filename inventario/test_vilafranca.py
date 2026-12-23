"""El acceso a Sants se comprueba por fecha y sentido, incluido el paso de medianoche."""

import gzip
import json
import tempfile
import unittest
from collections import Counter
from datetime import date, datetime, timedelta
from itertools import pairwise
from pathlib import Path

from shapely import Point

import hospitalet
from cotejo import calders_platform
from datos_prueba import horarios_de_prueba
from ejes import corridors, read_table
from horarios import ROOT, combine
from itinerarios import read_rules
from posiciones import positions
from programa import CASTELLDEFELS, DIVERTED, Pattern, periods, rail_portion
from r16 import corregir
from red import TO_GRID, Network, checked_path
from test_sants import sample
from vilafranca import diversion, passages


class Vilafranca(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        codes = {s for rec in read_table("ejes") for s in rec["secuencia"].split()[::2]}
        files = horarios_de_prueba()
        _, (raw, stations, issues) = next(files)
        _, (regional, _, _) = next(files)
        trains = corregir(combine(raw, issues), regional, issues)
        cls.cases = {}
        for t in trains:
            if t.number not in DIVERTED:
                continue
            for train in periods(t):
                seq, notes = rail_portion(train, stations)
                if not any(n.startswith("desvío por Vilafranca") for n in notes):
                    continue
                p = cls.cases.setdefault(seq, Pattern("renfe", "MD", seq, "Vilafranca"))
                p.add(train, notes)
        codes.update(code for seq in cls.cases for code in seq)
        model = Network.read(
            codes | {"37200", "37700", "04040", "78400", "71801", "60000", "92102", "B4043"}
        )
        cls.acceso = model.sections["022760200"]
        cls.axes = corridors(model)
        cls.rules = read_rules()
        cls.observations = tuple(positions(model))
        cls.confirmed = passages(cls.observations)

    def test_cuatro_por_sentido_y_dia_sin_atribuir_los_dos_accesos(self):
        days = Counter()
        approved = set()
        pending = set()
        full = []
        for p in self.cases.values():
            legs, access, records, complete = diversion(p, self.axes, self.rules, self.confirmed)
            self.assertEqual(sum(leg.part.length for leg in legs), 70979)
            self.assertEqual(sum(leg.part.length for leg in access), 3964)
            self.assertEqual(len(legs), 12)
            self.assertEqual(len(access), 1)
            if complete:
                full.append(p)
                self.assertIn(access[0], complete)
            for _, train, day, station, common, line, sources in records:
                self.assertEqual(common, "240")
                self.assertEqual(line, "276" if sources else "")
                days[day, station] += 1
                (approved if sources else pending).add((train, day))
        self.assertEqual(days, {(d, s): 4 for d in CASTELLDEFELS for s in ("71600", "71801")})
        self.assertEqual((len(approved), len(pending)), (27, 29))
        self.assertTrue(approved.isdisjoint(pending))
        self.assertEqual(approved | pending, {(n, d) for n in DIVERTED for d in CASTELLDEFELS})
        self.assertIn(("18096", date(2026, 12, 16)), approved)
        # El paso del 18096 ya es del 18, la salida fue el 17.
        for numero in ("17050", "17056", "18096"):
            self.assertIn((numero, date(2026, 12, 17)), approved)
        for numero in ("15032", "17050", "17056", "18096"):
            self.assertIn((numero, date(2026, 12, 18)), approved)
            self.assertIn((numero, date(2026, 12, 19)), approved)
        for numero in ("17501", "18093"):
            self.assertIn((numero, date(2026, 12, 18)), pending)
        self.assertEqual(len(full), 3)
        self.assertEqual(
            {(tuple(p.trains), frozenset(p.dates)) for p in full},
            {
                (("18096",), frozenset({date(2026, 12, 15)})),
                (("18096",), frozenset(CASTELLDEFELS) - {date(2026, 12, 15)}),
                (("17050",), frozenset(CASTELLDEFELS)),
            },
        )

    def test_sentido_de_los_pasos_del_19_y_20_por_la_276(self):
        fuentes = json.loads((ROOT / "fuentes.json").read_text())
        tramo = self.acceso
        self.assertEqual({tramo.origin, tramo.destination}, {"71801", "72305"})
        esperado = {
            ("15032", 19, "71600"): 6,
            ("15032", 20, "71600"): 6,
            ("17050", 20, "71600"): 8,
            ("17056", 20, "71600"): 6,
            ("18096", 20, "71600"): 3,
            ("18093", 20, "71801"): 3,
        }
        for (numero, dia, desde), cantidad in esperado.items():
            fuentes_del_tren = self.confirmed[numero, date(2026, 12, dia), desde]
            if numero == "17056":
                self.assertEqual(len(fuentes_del_tren), 4)
                # Las dos consultas siguientes comprueban el sentido del mismo viaje.
                fuentes_del_tren = set(fuentes_del_tren) | {
                    "posiciones-2026-12-21_000005",
                    "posiciones-2026-12-21_000029",
                }
            if numero in {"17056", "18096"}:
                instantes = [
                    datetime.fromisoformat(fuentes[ref]["consulta"])
                    for ref in sorted(fuentes_del_tren)
                ]
                for antes, despues in pairwise(instantes):
                    self.assertEqual(despues - antes, timedelta(seconds=24))
            self.assertEqual(len(fuentes_del_tren), cantidad)
            distancias = []
            for ref in sorted(fuentes_del_tren):
                with gzip.open(checked_path(fuentes, ref)) as f:
                    datos = json.load(f)
                if numero in {"17056", "18096"}:
                    (viaje,) = [
                        item["vehicle"]["trip"]["tripId"]
                        for item in datos["entity"]
                        if item["id"] == "VP_" + numero
                    ]
                    self.assertEqual(viaje, numero + "12026-12-19")
                (posicion,) = [
                    item["vehicle"]["position"]
                    for item in datos["entity"]
                    if item["id"] == "VP_" + numero
                ]
                lugar = Point(*TO_GRID(posicion["longitude"], posicion["latitude"]))
                self.assertLess(lugar.distance(tramo.path), 1)
                distancias.append(tramo.path.project(lugar))
            salida_de_sants = desde == "71801"
            creciente = (tramo.origin == "71801") == salida_de_sants
            for a, b in pairwise(distancias):
                self.assertGreater((b - a) if creciente else (a - b), 30)
            self.assertGreater(abs(distancias[0] - distancias[-1]), 700)
            self.assertNotIn(
                (numero, date(2026, 12, dia), "71600" if salida_de_sants else "71801"),
                self.confirmed,
            )

    def test_ocho_entradas_y_una_salida_con_las_dos_consultas_del_archivo(self):
        fuentes = set()
        for (numero, dia), (viaje, cantidad) in hospitalet.SALIDAS.items():
            salida = numero == "18093" and dia == date(2026, 12, 21)
            origen, otro = ("71801", "71600") if salida else ("71600", "71801")
            claves = self.confirmed[numero, dia, origen]
            self.assertEqual(len(claves), cantidad)
            self.assertNotIn((numero, dia, otro), self.confirmed)
            filas = [r for r in self.observations if r[2] in claves]
            self.assertEqual({r[3] for r in filas}, {viaje})
            self.assertEqual({r[5] for r in filas}, {"022760200"})
            self.assertTrue(all(r[6] < 1 and not r[7] for r in filas))
            self.assertEqual(
                {datetime.fromisoformat(r[0]).day for r in filas}, {dia.day + (numero == "18096")}
            )
            fuentes.update(claves)
        self.assertEqual(len(fuentes), 69)
        self.assertEqual(len(hospitalet.SALIDAS), 9)
        self.assertEqual(
            sum(r[0].startswith("2026-12-22") for r in self.observations if r[2] in fuentes), 5
        )
        self.assertEqual(fuentes, {r[2] for r in self.observations if r[4] == hospitalet.ESTADO})
        self.assertNotIn(("15032", date(2026, 12, 17), "71600"), self.confirmed)
        self.assertIn(("17056", date(2026, 12, 21), "71600"), self.confirmed)
        self.assertNotIn(("17056", date(2026, 12, 22), "71600"), self.confirmed)

    def test_no_cambia_de_dia_ni_de_viaje_en_el_archivo(self):
        noche = datetime.fromisoformat("2026-12-20T00:10:29+01:00")
        fila = {"trip_id": "1809612026-12-18"}
        self.assertEqual(
            hospitalet.identificar(noche, "18096", fila), ("18096", date(2026, 12, 19))
        )
        self.assertIsNone(hospitalet.identificar(noche + timedelta(days=1), "18096", fila))
        with self.assertRaises(ValueError):
            hospitalet.identificar(noche, "18096", {"trip_id": "1809612026-12-20"})

        origen = datetime.fromisoformat("2026-12-22T00:00:01+01:00")
        nuevo = origen + timedelta(seconds=15)
        antes = {"trip_id": "1809612026-12-20"}
        despues = {"trip_id": "1809612026-12-22"}
        for hora, serie, otra in [(origen, antes, despues), (nuevo, despues, antes)]:
            self.assertEqual(
                hospitalet.identificar(hora, "18096", serie), ("18096", date(2026, 12, 21))
            )
            with self.assertRaisesRegex(ValueError, "Otra edición"):
                hospitalet.identificar(hora, "18096", otra)

    def test_falta_una_posicion_o_cambia_el_sentido(self):
        a = datetime.fromisoformat("2026-12-16T13:44:52+01:00")
        b = a + timedelta(seconds=15)
        c = b + timedelta(seconds=60)
        inicio = (a, a, 2323)
        fin = (b, b, 2195)
        hospitalet.comprobar_serie([inicio, fin], 2)
        hospitalet.comprobar_serie([inicio, (b, b, 2556)], 2, desde_sants=True)
        with self.assertRaises(ValueError):
            hospitalet.comprobar_serie([inicio, fin], 2, desde_sants=True)
        for malos in (
            [inicio],
            [fin, inicio],
            [inicio, inicio],
            [inicio, (b, b, 2500)],
            [inicio, (b, a, 2195)],
            [inicio, (b, b, 2274)],
            [inicio, (c, c, 2195)],
        ):
            with self.assertRaises(ValueError):
                hospitalet.comprobar_serie(malos, 2)

    def test_no_prolonga_la_observacion_a_la_salida_siguiente(self):
        header = "número\tsalida\tdesde\tfuente\n"
        entry = "18096\t2026-12-16\t71600\tposiciones-2026-12-17_0011\n"
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            (directory / "criterios").mkdir()
            f = directory / "criterios" / "pasos-hospitalet.tsv"
            for text in (
                entry * 2,
                entry.replace("2026-12-16", "2026-12-17"),
                entry.replace("2026-12-16", "2026-12-22"),
                entry.replace("_0011", "_0010"),
            ):
                f.write_text(header + text)
                with self.assertRaises(ValueError):
                    passages(self.observations, directory)

    def test_no_descuenta_el_mismo_anden_dos_veces(self):
        first = (1.5246987, 41.1859748)
        stop = (1.525809, 41.186017)
        arrival = "tarragona-barcelona:torredembarra:sant-vicenc-de-calders"
        departure = (
            "sant-vicenc-vilafranca:sant-vicenc-de-calders:vilafranca-del-penedes-convencional"
        )
        origin = Point(TO_GRID(*first))
        coast = sample(arrival, [(1.524, 41.1858), stop])
        inland = sample(departure, [stop, (1.5265683, 41.1862321)])
        key, piece = calders_platform(inland, coast, origin)
        self.assertEqual(key, arrival)
        self.assertLess(piece.length, 95)
        self.assertIsNone(calders_platform(inland, None, origin))
        self.assertIsNone(calders_platform(inland, coast, Point(TO_GRID(1.524, 41.1858))))
        gap = sample(arrival, [first, (1.5257932, 41.1860822)])
        self.assertIsNone(calders_platform(inland, gap, origin))
