"""La entrada desde Guadalajara en la aguja elegida para la línea 068."""

import unittest

from shapely import Point

from cotejo import LineGeometry, intervals, vallecas_junction
from red import TO_GRID, project
from test_sants import sample


class Perales(unittest.TestCase):
    def test_empalme_en_sentido_decreciente(self):
        origin = (-3.6176696, 40.3383229)
        needle = (-3.618553, 40.338091)
        guadalajara = (-3.611082, 40.339832)
        incoming = "lav-madrid-barcelona:bif-vallecas-av:guadalajara-yebes"
        branch = "enlace-perales-del-rio:bif-vallecas-av:bif-los-gavilanes"
        a = sample(incoming, [needle, guadalajara])
        b = sample(branch, [needle, (-3.621204, 40.337583)])
        start = Point(TO_GRID(*origin))
        path = project({"geometry": {"type": "LineString", "coordinates": [origin, needle]}})
        approach = vallecas_junction(b, a, start)
        name, track = approach
        self.assertEqual(name, incoming)
        self.assertTrue(79 < track.length < 80)
        self.assertNotEqual(intervals(path, 80, LineGeometry([b]))[0], [(0, 80)])
        self.assertEqual(
            intervals(path, 80, LineGeometry([b], continuation=approach))[0], [(0, 80)]
        )
        self.assertIsNone(vallecas_junction(b, None, start))
        self.assertIsNone(vallecas_junction(None, a, start))
        self.assertIsNone(vallecas_junction(b, a, Point(TO_GRID(-3.61765, 40.338323))))
        gap = sample(incoming, [(-3.6185714, 40.3381378), guadalajara])
        self.assertIsNone(vallecas_junction(b, gap, start))
        wrong = sample(
            "lav-madrid-barcelona:madrid-puerta-de-atocha:bif-vallecas-av", [origin, needle]
        )
        self.assertIsNone(vallecas_junction(b, wrong, start))
