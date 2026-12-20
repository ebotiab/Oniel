"""Longitud compartida en El Chaparral y continuidad real en San Nicolás."""

from unittest import TestCase

from shapely import LineString, Point
from shapely.ops import substring

import extremadura as ex
from ejes import corridors, read_table
from red import Network


class Extremadura(TestCase):
    @classmethod
    def setUpClass(cls):
        claves = {k for v in read_table("ejes") for k in v["secuencia"].split()[::2]}
        cls.red = Network.read(claves | {"37604"})
        cls.ejes = corridors(cls.red)

    def test_el_chaparral_separa_los_dos_brazos_en_la_aguja(self):
        a, b, c = [self.red.sections[k] for k in (ex.MONFRAGUE, ex.PLASENCIA, ex.DIRECTO)]
        self.assertEqual((a.length, b.length, c.length), (2226, 2616, 4781))
        self.assertEqual(a.length + b.length, 2176 + 2666)
        self.assertEqual(a.path.coords[-1], b.path.coords[0])
        self.assertEqual(c.path.coords[0], b.path.coords[0])
        self.assertEqual(self.red.points["B3500"], Point(b.path.coords[0]))
        with self.assertRaisesRegex(ValueError, "Solapamiento"):
            ex.bifurcacion(a.path, b.path, b.path)
        with self.assertRaisesRegex(ValueError, "aguja"):
            ex.bifurcacion(a.path, b.path, substring(c.path, 5, c.path.length))

    def test_la_026_llega_a_la_520_por_la_via_abierta(self):
        via = self.red.sections[ex.MONTIJO].path
        aguja = self.red.points["san-nicolas-comun"]
        self.assertLess(via.distance(aguja), 0.01)
        self.assertAlmostEqual(via.project(aguja), 16056, delta=4)
        after = self.ejes["026"].cut("san-nicolas-comun", "37606")
        self.assertEqual({q.part.section.line for q in after}, {"520"})

    def test_el_tunel_exige_acuerdo_entre_las_dos_bocas_y_el_eje(self):
        g = self.red.sections[ex.TUNEL].path
        corta = LineString([g.coords[0], g.coords[1]])
        with self.assertRaisesRegex(ValueError, "longitudes"):
            ex.comprobar_tunel(corta, corta, g)

    def test_san_nicolas_exige_ambos_accesos_y_distingue_las_dos_vias(self):
        (q,) = self.ejes["520"].cut("37604", "san-nicolas-comun")
        p = q.part
        via, enlace = p.section.san_nicolas
        base = ([(0, p.length - 146)], [ex.VIA_520], 5.0, {"línea": "la-isla-san-nicolas"})
        completo = ex.llegada_san_nicolas(p, base, via, enlace)
        self.assertEqual(completo[0], [(0, p.length)])
        self.assertEqual(completo[3]["últimos_m"], 146)
        for manual in [
            (via, via),
            (enlace, via),
            (via, None),
            (None, enlace),
            (via.reverse(), enlace),
            (substring(via, 0, via.length - 0.4), enlace),
            (via, substring(enlace, 0, enlace.length - 0.3)),
        ]:
            self.assertEqual(ex.llegada_san_nicolas(p, base, *manual), base)
        incompleto = ([(0, p.length - 500)], *base[1:])
        self.assertEqual(ex.llegada_san_nicolas(p, incompleto, via, enlace), incompleto)
