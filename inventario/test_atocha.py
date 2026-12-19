"""Atocha separa dos plataformas del mismo ancho. En la sierra se comprueba la curva."""

import unittest
from pathlib import Path

from shapely import LineString, Point
from shapely.ops import substring

from atocha import ESTE, SUR, elementos, sierra, traza
from cotejo import LineGeometry, parallel_intervals
from guadarrama import troncales
from red import Network

BASE = Path(__file__).parent / "originales"


class SalidasDeAtocha(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sections = Network.read(set()).sections

    def test_dos_caminos_distintos_con_identicos_extremos(self):
        for par in (SUR, ESTE):
            first, second = [self.sections[k] for k in par]
            self.assertEqual(
                (first.origin, first.destination, second.origin, second.destination),
                ("60000", "B6000", "B6000", "C4003"),
            )
            self.assertEqual((first.length, second.length), (2500, 300))
            self.assertEqual(first.contraste_ign.coords[-1], second.contraste_ign.coords[0])
        for a, b in [*zip(SUR, ESTE, strict=True), *zip(ESTE, SUR, strict=True)]:
            seccion = self.sections[a]
            geom, otra = seccion.contraste_ign, self.sections[b].contraste_ign
            self.assertGreater(geom.distance(otra), 7)

            def match(tramo, geom=geom, seccion=seccion, otra=otra):
                data = LineGeometry([], continuation=("linea:a:b", tramo))
                return parallel_intervals(geom, seccion.length, data, otra, tolerance=3)[0]

            self.assertEqual(match(geom), [(0, seccion.length)])
            self.assertEqual(match(otra), [])
            self.assertEqual(match(substring(geom, 90, geom.length))[-1][1], seccion.length)
            self.assertGreater(match(substring(geom, 90, geom.length))[0][0], 50)

    def test_una_via_con_la_referencia_erronea_no_basta(self):
        ways, nodes = [
            elementos(BASE / f"osm-atocha-{k}_2026-12-19.json.gz") for k in ("ways", "nodes")
        ]
        ways[142311629]["tags"]["ref"] = "010"
        with self.assertRaisesRegex(ValueError, "equivocada"):
            traza("050", ways, nodes)
        ways[1071149141]["nodes"].reverse()
        with self.assertRaisesRegex(ValueError, "discontinua"):
            traza("010", ways, nodes)

    def test_la_recta_del_tunel_de_sierra_morena_no_sirve(self):
        path = BASE / "ign-010-sierra-cordoba_2026-12-19.gml.gz"
        (interior,) = troncales(path, ["FFCC_TR140000000283"])
        via = self.sections["140100130"].path
        sierra(path, via)
        a, b = [via.project(Point(interior.coords[i])) for i in [0, -1]]
        cuerda = LineString([*substring(via, 0, a).coords, *substring(via, b, via.length).coords])
        with self.assertRaisesRegex(ValueError, "curva"):
            sierra(path, cuerda)
