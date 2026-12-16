"""Resolución de líneas paralelas y fondos de saco con las mismas referencias en cada corte."""

import json
import unittest

from shapely import LineString, Point

from accesos import REFERENCES, cadiz_stop, city_stop, identify, tracks
from ejes import path
from horarios import ROOT
from red import Network, checked_path


class AccessTests(unittest.TestCase):
    def test_cada_plataforma_se_acredita_por_separado(self):
        own = LineString([(0, 0), (500, 0)])
        other = LineString([(0, 10), (500, 10)])
        reported = LineString([(0, 3), (500, 3)])
        self.assertIsNotNone(identify(own, reported, other, own, other))
        self.assertIsNone(identify(other, reported, own, own, other))
        self.assertIsNone(identify(own, reported, own, own, other))
        self.assertIsNone(identify(own, reported, other, own, own))
        self.assertIsNone(identify(own.reverse(), reported, other, own, other))
        self.assertIsNone(identify(LineString([(0, 0), (200, 0)]), reported, other, own, other))

    def test_al_sur_de_planetario_las_dos_referencias_son_distintas(self):
        records = json.loads((ROOT / "fuentes.json").read_text())
        rail = [tracks(checked_path(records, "osm-planetario-" + k), k) for k in REFERENCES]
        self.assertTrue(all(x.length > 3000 for x in rail))
        self.assertEqual(0, rail[0].intersection(rail[1]).length)

    def test_ciudad_real_termina_en_el_anden(self):
        model = Network.read({"50100", "37200", "94005"})
        (leg,) = path(model, "94005", "522", "37200")
        (tail,) = path(model, "37200", "522", "tope-522")
        self.assertEqual(leg.part.length + tail.part.length, 2557)
        self.assertIn(tail.part.length, (162, 163))
        self.assertEqual(leg.part.end, tail.part.start)
        records = json.loads((ROOT / "fuentes.json").read_text())
        way = checked_path(records, "osm-ciudad-real-522")
        with self.assertRaisesRegex(ValueError, "Cambió"):
            city_stop(way, leg.part.section.path.reverse())
        self.assertLess(
            Point(leg.part.geometry.coords[-1]).distance(city_stop(way, leg.part.section.path)), 1
        )

    def test_cadiz_se_detiene_antes_de_las_toperas_y_de_la_nave_antigua(self):
        model = Network.read({"51407", "51409", "51404", "51405"})
        legs = path(model, "51407", "400", "51405")
        (tail,) = path(model, "51405", "400", "fondo-400")
        self.assertEqual(sum(s.part.length for s in legs), 3962)
        self.assertEqual(tail.part.length, 212)
        self.assertEqual(legs[-1].part.end, tail.part.start)
        records = json.loads((ROOT / "fuentes.json").read_text())
        way = checked_path(records, "osm-cadiz-400")
        line = tail.part.section.path
        with self.assertRaisesRegex(ValueError, "Cambió"):
            cadiz_stop(way, line.reverse())
        self.assertLess(Point(tail.part.geometry.coords[0]).distance(cadiz_stop(way, line)), 1)
