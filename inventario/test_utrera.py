"""Atribución del arranque de la línea de Osuna en la doble vía de Utrera."""

import unittest

from shapely import Point

from cotejo import LineGeometry, intervals, utrera_junction
from red import TO_GRID, project
from test_sants import sample


class Utrera(unittest.TestCase):
    def test_empalme_de_la_422_en_la_400(self):
        origin = (-5.8187387, 37.2101185)
        needle = (-5.818289, 37.209785)
        footprint = (-5.818331, 37.209752)
        coords = [(-5.819484, 37.210729), (-5.8184, 37.209808), footprint]
        incoming = "sevilla-cadiz:dos-hermanas:bif-utrera"
        outgoing = "utrera-osuna-bobadilla:bif-utrera:el-sorbito"
        a = sample(incoming, coords)
        b = sample(outgoing, [needle, (-5.816805, 37.208717)])
        start = Point(TO_GRID(*origin))
        axis = project({"geometry": {"type": "LineString", "coordinates": [origin, needle]}})
        approach = utrera_junction(b, a, start)
        name, track = approach
        self.assertEqual(name, incoming)
        self.assertAlmostEqual(track.length, 54.445, places=2)
        self.assertNotEqual(intervals(axis, 54, LineGeometry([b]))[0], [(0, 54)])
        self.assertEqual(
            intervals(axis, 54, LineGeometry([b], continuation=approach))[0], [(0, 54)]
        )
        self.assertIsNone(utrera_junction(b, None, start))
        self.assertIsNone(utrera_junction(None, a, start))
        self.assertIsNone(utrera_junction(b, a, Point(TO_GRID(*needle))))
        self.assertIsNone(utrera_junction(b, sample(incoming, coords[:-1]), start))
        self.assertIsNone(utrera_junction(sample(outgoing, [footprint, needle]), a, start))
        self.assertIsNone(utrera_junction(b, sample(incoming, coords[::-1]), start))
        wrong = sample("sevilla-cadiz:bif-utrera:utrera", coords)
        self.assertIsNone(utrera_junction(b, wrong, start))
