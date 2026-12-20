"""Las dos vías proceden de andenes distintos y se unen al norte de Príncipe Pío."""

import json
from unittest import TestCase

from shapely import Point
from shapely.ops import substring

from cotejo import via_de_paso
from principe_pio import CLAVE, SALIDA, comprobar_vias, representada
from red import ROOT, Network, Part, checked_path


class PrincipePio(TestCase):
    @classmethod
    def setUpClass(cls):
        d = Network.read(set()).sections[CLAVE]
        cls.parte = Part(d, "10000", "10001", 0, 6755)
        cls.eje = d.contraste_ign
        fuentes = json.loads((ROOT / "fuentes.json").read_bytes())
        cls.uno, cls.dos = comprobar_vias(lambda k: checked_path(fuentes, k, ROOT))

    def test_salida_desde_la_via_uno(self):
        fin = Point(self.eje.coords[-1])
        adif = self.parte.section.path
        self.assertAlmostEqual(self.eje.length, 773.83, places=2)
        self.assertEqual(round(adif.project(fin) / adif.length * self.parte.section.length), 784)
        self.assertGreater(Point(adif.coords[0]).distance(self.eje), 41)
        self.assertLess(adif.distance(fin), 0.2)
        estacion = self.uno.project(Point(438980.93956, 4474792.78933))
        via = substring(self.uno, estacion, self.uno.length)
        self.assertTrue(representada(via, self.eje))
        for otra in [
            None,
            via.reverse(),
            self.dos,
            substring(via, 110, via.length),
            substring(via, 0, 500),
        ]:
            self.assertFalse(representada(otra, self.eje))

    def test_falta_de_tramo_o_ancho_incorrecto(self):
        self.assertIsNone(via_de_paso(self.parte, {"segments": []}))
        for ancho, vias in [(1435, 2), (1668, 1)]:
            entrada = {"line": {"gauge_mm": ancho}, "segments": [{"id": SALIDA, "tracks": vias}]}
            with self.assertRaisesRegex(ValueError, "ancho"):
                via_de_paso(self.parte, entrada)
