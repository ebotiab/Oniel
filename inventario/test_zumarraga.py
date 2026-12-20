"""Las vías de la 100 comparten el eje. La traza en obras queda fuera."""

import gzip
import json
from unittest import TestCase

from shapely import LineString, Point
from shapely.ops import substring

from albacete import comprobar_ancho
from altsasu import operativa
from guadarrama import troncales
from red import ROOT, Network, checked_path
from zumarraga import OBRAS, SALIDA, TUNEL, eje_contrastado, via


class Zumarraga(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.seccion = Network.read(set()).sections["011000410"]
        cls.fuentes = json.loads((ROOT / "fuentes.json").read_bytes())

    def archivo(self, nombre):
        return checked_path(self.fuentes, nombre, ROOT)

    def test_curva_de_la_100_entre_las_dos_bocas(self):
        eje = self.seccion.contraste_ign
        self.assertEqual(len(eje.coords), 27)
        self.assertAlmostEqual(eje.length, 878.42, delta=0.01)
        a, b = (self.seccion.path.project(Point(eje.coords[i])) for i in (0, -1))
        self.assertLess(eje.hausdorff_distance(substring(self.seccion.path, a, b)), 0.3)
        for k in (157720731, 28027771):
            _, _, anterior = via(self.archivo, k, True)
            self.assertGreater(anterior.hausdorff_distance(eje), 60)

    def test_no_se_invierte_ni_se_endereza_el_tunel(self):
        eje, salida, obra = troncales(self.archivo("ign-100-zum-eje"), [TUNEL, SALIDA, OBRAS])
        cuerda = LineString([eje.coords[0], eje.coords[-1]])
        for t, s in [
            (eje.reverse(), salida),
            (eje, salida.reverse()),
            (cuerda, salida),
            (obra, salida),
        ]:
            with self.assertRaises(ValueError):
                eje_contrastado(self.seccion.path, t, s)

    def test_el_eje_de_ancho_estandar_sigue_en_obras(self):
        anchos, estados = (
            json.loads(gzip.decompress(self.archivo("ign-100-zum-" + k).read_bytes()))
            for k in ("anchos", "estados")
        )
        with self.assertRaises(ValueError):
            operativa(estados[OBRAS], OBRAS)
        with self.assertRaises(ValueError):
            comprobar_ancho(anchos[OBRAS], OBRAS, 1668)
        with self.assertRaises(ValueError):
            operativa(estados[TUNEL], OBRAS)
