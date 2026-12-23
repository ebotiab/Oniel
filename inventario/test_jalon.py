"""Extremos reales de la 052 y la 282 sin presumir la continuidad por Grisén."""

from unittest import TestCase

from shapely import LineString, Point

import jalon as j
from ejes import corridors, read_table
from red import Network


class Cambiador(TestCase):
    @classmethod
    def setUpClass(cls):
        claves = {k for v in read_table("ejes") for k in v["secuencia"].split()[::2]}
        cls.red = Network.read(claves)
        cls.ejes = corridors(cls.red)

    def test_sentidos_y_orden_de_los_dos_anchos(self):
        eje = self.ejes["052"]
        partes = [(j.ESTANDAR, 3822), (j.IBERICA, 872)]
        for a, b, esperado in [("B4015", "A7070", partes), ("A7070", "B4015", partes[::-1])]:
            pasos = eje.cut(a, b)
            self.assertEqual([(k.part.section.key, k.part.length) for k in pasos], esperado)
            self.assertEqual([pasos[0].destination, pasos[1].origin], ["70715", "70715"])
        self.assertEqual(eje.length, 4694)
        sec = self.red.sections
        for s in [j.ESTANDAR, j.IBERICA]:
            self.assertLess(Point(sec[s].path.coords[-1]).distance(self.red.points["70715"]), 0.1)
        self.assertLess(abs(sec[j.IBERICA].path.length - 872), 1)

    def test_los_dos_extremos_conservan_las_longitudes_de_las_principales(self):
        secciones = self.red.sections
        for a, b, enlace, nudo, antes, despues in [
            (j.CALATAYUD, j.ZARAGOZA, j.ESTANDAR, "B4015", 51583 - 99, 16823 + 99),
            (j.RICLA, j.GRISEN, j.IBERICA, "A7070", 28152 - 517, 6043 + 517),
        ]:
            iz, der = secciones[a], secciones[b]
            self.assertEqual((iz.length, der.length), (antes, despues))
            self.assertEqual(iz.path.coords[-1], der.path.coords[0])
            p = Point(iz.path.coords[-1])
            self.assertLess(p.distance(self.red.points[nudo]), 3)
            self.assertLess(p.distance(Point(secciones[enlace].path.coords[0])), 3)
        self.assertEqual(self.ejes["702"].length, 5846)

    def test_los_dos_itinerarios_por_grisen_evitan_casetas(self):
        seleccion = [v for v in read_table("itinerarios") if " 052 " in v["ejes"]]
        self.assertEqual(
            {(v["grupo"], v["de"], v["a"]) for v in seleccion},
            {("IC", "60000", "80100"), ("IC", "60000", "81100")},
        )
        self.assertEqual(len(seleccion), 2)
        for v in seleccion:
            self.assertIn("B4015 052 A7070 200-este 70706 702 81209 700", v["ejes"])
            self.assertNotIn("70800", v["ejes"])
        fichas = [v["línea_oniel"] for v in read_table("correspondencias") if v["eje"] == "702"]
        self.assertEqual(fichas, ["enlace-grisen"])

    def test_rechaza_un_salto_una_vuelta_atras_y_una_aguja_fuera_de_la_via(self):
        tramo = LineString(((0, 0), (100, 0)))
        final = LineString(((100, 0), (200, 0)))
        with self.assertRaisesRegex(ValueError, "Discontinuidad"):
            j.cadena(final, tramo)
        with self.assertRaisesRegex(ValueError, "Vuelta atrás"):
            j.cadena(tramo, tramo.reverse())
        with self.assertRaisesRegex(ValueError, "aguja"):
            j.extremos(tramo, final, Point(81, 30), 100)
