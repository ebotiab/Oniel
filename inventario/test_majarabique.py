"""Cruce con San Jerónimo, vehículos y continuidad física al norte de Sevilla."""

import unittest
from collections import defaultdict

from shapely import LineString, Point

from ejes import corridors
from itinerarios import itinerary, read_rules
from majarabique import AGUJA, CAMBIO, CRUCE, MAJA
from pasos_majarabique import ORIGINALES, identificar, leer_paquetes, medir, posiciones, referencia
from red import Network


class Cambiador(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ejes = corridors(Network.read(set("60000 50500 51405 51003 43011 43019".split())))

    def test_solo_intervalos_exclusivos(self):
        enlace = self.ejes["442"]
        self.assertEqual(enlace.stations, (MAJA, CAMBIO, CRUCE, AGUJA))
        self.assertEqual(
            [t.part.key for t in enlace.steps],
            ["140160010:0-679", "044420010:0-162", "044420010:162-1011"],
        )
        self.assertEqual(self.ejes["454"].stations, (CRUCE, "B5073"))
        self.assertEqual([t.part.length for t in self.ejes["454"].steps], [1163])
        self.assertEqual([t.part.length for t in self.ejes["400"].cut(AGUJA, "B5101")], [334])

    def test_cadiz_y_huelva_por_santa_justa(self):
        reg = read_rules()
        for seq in [
            ("60000", "51405"),
            ("60000", "50500", "51003", "51405"),
            ("60000", "51003", "43011", "43019"),
        ]:
            for calls in [seq, seq[::-1]]:
                legs, reason = itinerary(self.ejes, reg, "IC", calls, "renfe")
                self.assertTrue(legs, reason)
                self.assertEqual(
                    sum(leg.part.length for leg in legs if leg.part.section.line in {"016", "442"}),
                    1690,
                )
                self.assertNotIn("454", [leg.part.section.line for leg in legs])
                self.assertIn("51003", [leg.destination for leg in legs])
                self.assertTrue(
                    all(a.destination == b.origin for a, b in zip(legs, legs[1:], strict=False))
                )

    def test_sin_parada_en_santa_justa_van_por_la_454(self):
        for calls in [
            ("60000", "50500", "43011", "43019"),
            ("60000", "50500", "51003", "43011", "43019"),
        ]:
            for seq in (calls, calls[::-1]):
                camino, estado = itinerary(self.ejes, read_rules(), "IC", seq, "renfe")
                self.assertEqual(estado, "asignado")
                lineas = {x.part.section.line for x in camino}
                self.assertEqual("454" in lineas, "51003" not in calls)

    def test_una_posicion_cercana_a_dos_ramas_no_decide(self):
        ejes = {"442": LineString([(0, 0), (50, 0)]), "454": LineString([(0, 10), (50, 10)])}
        self.assertEqual(identificar(Point(10, 4), ejes)[0], "indeterminado")
        self.assertEqual(identificar(Point(10, -16), ejes)[0], "indeterminado")
        self.assertEqual(identificar(Point(10, 10), ejes)[0], "454")

    def test_vehiculos_en_el_brazo_exclusivo_hacia_los_naranjos(self):
        pasos = defaultdict(set)
        for n, trip, _, _, _, via, *_ in medir(leer_paquetes(ORIGINALES, posiciones), referencia()):
            pasos[n, trip[-10:]].add(via)
        self.assertEqual(len(pasos), 19)
        self.assertTrue(all("442" in vias for vias in pasos.values()))
        self.assertFalse(any("454" in vias for vias in pasos.values()))
        self.assertEqual(sum("016" in vias for vias in pasos.values()), 18)
        self.assertEqual(
            {n for n, _ in pasos},
            {"02074", "02075", "02124", "02135", "02164", "02175", "02375", "02494"},
        )
