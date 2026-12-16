"""Atribución del andén de vía ibérica de Barcelona-Sants."""

import unittest

from shapely import Point

from cotejo import LineGeometry, intervals, sants_platform
from red import TO_GRID, project

SANTS = (2.1406683, 41.3788044)
ORIGIN = (2.140168, 41.3788825)
IN = "tarragona-barcelona:vilanova-i-la-geltru:barcelona-sants"
OUT = "barcelona-girona-portbou:barcelona-sants:barcelona-passeig-de-gracia"


def sample(key, points):
    line, start, end = key.split(":")
    props = dict(seq=1, from_node_id=start, to_node_id=end, line_id=line)
    return {
        "segments": [dict(id=key, **props)],
        "segment_features": {
            "features": [
                {
                    "geometry": {"type": "LineString", "coordinates": points},
                    "properties": props,
                }
            ]
        },
    }


class Plataforma(unittest.TestCase):
    def test_ambos_tramos_en_la_misma_parada(self):
        a = sample(IN, [(2.1395311, 41.378157), SANTS])
        b = sample(OUT, [SANTS, (2.1415, 41.3794)])
        origin = Point(TO_GRID(*ORIGIN))
        platform = sants_platform(b, a, origin)
        self.assertEqual(platform[0], IN)
        self.assertLess(platform[1].length, 60)
        axis = project({"geometry": {"type": "LineString", "coordinates": [ORIGIN, SANTS]}})
        self.assertNotEqual(intervals(axis, 40, LineGeometry([b]))[0], [(0, 40)])
        self.assertEqual(
            intervals(axis, 40, LineGeometry([b], continuation=platform))[0], [(0, 40)]
        )

    def test_no_acredita_una_prolongacion_si_falta_continuidad(self):
        a = sample(IN, [(2.1395311, 41.378157), SANTS])
        b = sample(OUT, [SANTS, (2.1415, 41.3794)])
        early = sample(IN, [(2.1395311, 41.378157), (2.140396, 41.37864)])
        origin = Point(TO_GRID(*ORIGIN))
        self.assertIsNone(sants_platform(b, early, origin))
        self.assertIsNone(sants_platform(b, a, Point(TO_GRID(2.1395311, 41.378157))))
        self.assertIsNone(sants_platform(b, a, Point(TO_GRID(2.1400042, 41.3790068))))
        self.assertIsNone(sants_platform(b, None, origin))
        self.assertIsNone(sants_platform(None, a, origin))
