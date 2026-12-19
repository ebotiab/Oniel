"""Segunda fuente para la curva de Torralba y la unión de andenes en Delicias."""

import unittest
from pathlib import Path

from shapely import LineString, Point
from shapely.affinity import translate
from shapely.ops import substring

from red import Network
from torralba import HACIA_MIRAFLORES, anden, torralba


class Linea200(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sections = Network.read(set()).sections

    def test_el_tunel_de_la_200_conserva_la_curva(self):
        ref = self.sections["022000140"]
        ign = ref.contraste_ign
        self.assertTrue(3296 < ign.length < 3303)
        fuente = Path(__file__).parent / "originales/ign-200-torralba_2026-12-19.gml.gz"
        a, b = sorted(ref.path.project(Point(ign.coords[i])) for i in (0, -1))
        self.assertLess(ign.hausdorff_distance(substring(ref.path, a, b)), 6)
        recta = LineString(
            [*substring(ref.path, 0, a).coords, *substring(ref.path, b, ref.path.length).coords]
        )
        with self.assertRaisesRegex(ValueError, "bocas"):
            torralba(fuente, recta)

    def test_anden_conectado_y_marcador_de_otra_via(self):
        tramo = self.sections["022000260"]
        fin = Point(tramo.path.coords[-1])
        eje = tramo.contraste_ign
        llegada = substring(eje, eje.length - 44, 0)
        salida = LineString([*substring(eje, eje.length - 44, eje.length).coords, fin])
        segmento, resto = anden(llegada, salida, eje, fin)
        self.assertEqual(segmento, HACIA_MIRAFLORES)
        self.assertTrue(42 < resto.length < 46)
        self.assertIsNone(anden(llegada, None, eje, fin))
        self.assertIsNone(anden(llegada, translate(salida, yoff=38), eje, fin))
        salto = LineString([salida.coords[0], translate(salida.interpolate(20), yoff=8), fin])
        self.assertIsNone(anden(llegada, salto, eje, fin))
        self.assertIsNone(anden(llegada, salida, eje, salida.interpolate(30)))
