"""Comprueba los dos tubos de la 030 con las referencias del IGN y Adif."""

import gzip
import json
import unittest

from shapely import Point
from shapely.ops import substring

from albacete import comprobar_ancho
from guadarrama import troncales
from pertus import TO_GRID
from red import ROOT, Network, checked_path


class Abdalajis(unittest.TestCase):
    def test_ambos_tubos_contrastan_la_misma_seccion_de_adif(self):
        fuentes = json.loads((ROOT / "fuentes.json").read_bytes())
        enlaces = ["FFCC_TR290000000282", "FFCC_TR290000001002"]
        vias = troncales(checked_path(fuentes, "ign-gobantes-030", ROOT), enlaces)
        anchos = json.loads(
            gzip.decompress(checked_path(fuentes, "ign-gobantes-anchos", ROOT).read_bytes())
        )
        self.assertEqual(set(anchos), set(enlaces))
        seccion = Network.read(set()).sections["140300075"]
        self.assertEqual(seccion.length, 46425)
        eje = seccion.path
        norte = Point(TO_GRID(-4.7357447, 36.9662804))
        sur = Point(TO_GRID(-4.7230297, 36.9024738))
        for boca in (norte, sur):
            self.assertLess(boca.distance(eje), 1)
            self.assertLess(boca.distance(vias[0]), 1)
        for enlace, via, margen in zip(enlaces, vias, (13, 30), strict=True):
            comprobar_ancho(anchos[enlace], enlace, 1435)
            self.assertTrue(via.is_simple)
            inicio, fin = (eje.project(Point(via.coords[i])) for i in [0, -1])
            arco = substring(eje, inicio, fin)
            self.assertLess(arco.hausdorff_distance(via), margen)
            self.assertGreater(arco.length, 7200)
            self.assertLess(arco.length, 7300)
            self.assertLess(abs(arco.length - via.length), 12)
