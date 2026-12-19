"""Cobertura de cada sección en la línea 080 y condiciones para no prolongarla."""

import unittest
from dataclasses import replace

import shapely
from pyproj import Transformer
from shapely import LineString, Point
from shapely.affinity import translate
from shapely.ops import substring

from cotejo import comprobar_tunel
from guadarrama import SALIDA, TUNEL, continuacion
from red import TO_GRID, Network, Part


def ficha(traza, identificador=TUNEL):
    to_ll = Transformer.from_crs(25830, 4326, always_xy=True).transform
    track = shapely.transform(traza, to_ll, interleaved=False)
    line, origin, end = identificador.split(":")
    segment = dict(seq=0, id=identificador, line_id=line, from_node_id=origin, to_node_id=end)
    return dict(
        segments=[segment],
        segment_features=dict(
            features=[
                dict(type="Feature", properties=segment, geometry=shapely.geometry.mapping(track))
            ]
        ),
    )


class MadridValladolid(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sections = Network.read(set()).sections

    def test_longitudes_de_adif_sin_doble_conteo_en_c0809(self):
        for code, length, spans in [
            ("110800020", 50351, [(0, 50253)]),
            ("110800030", 16308, [(933, 16308)]),
        ]:
            with self.subTest(section=code):
                s = self.sections[code]
                self.assertEqual(s.length, length)
                part = Part(s, s.origin, s.destination, 0, s.length)
                track = s.contraste_ign
                covered, ids, reference = comprobar_tunel(part, ficha(track), spans, [TUNEL])
                self.assertEqual(covered, [(0, length)])
                self.assertEqual(ids, [TUNEL])
                self.assertEqual(reference["intervalos_adif"], spans)
                self.assertEqual(reference["desvío_ign_m"], 0.0)

    def test_un_hueco_o_un_tramo_distinto_no_acreditan_el_tunel(self):
        s = self.sections["110800030"]
        part = Part(s, s.origin, s.destination, 0, s.length)
        spans = [(933, s.length)]
        t = s.contraste_ign
        for line in (
            None,
            ficha(translate(t, 200, 0)),
            ficha(t, SALIDA),
            ficha(substring(t, 350, t.length)),
        ):
            self.assertEqual(comprobar_tunel(part, line, spans, [TUNEL]), (spans, [TUNEL], None))
        self.assertEqual(comprobar_tunel(part, ficha(t), [], []), ([], [], None))
        self.assertEqual(
            comprobar_tunel(replace(part, start=1), ficha(t), spans, [TUNEL]),
            (spans, [TUNEL], None),
        )
        self.assertEqual(comprobar_tunel(part, ficha(t), [(3000, s.length)], [TUNEL])[2], None)

    def test_se_admite_solo_la_continuacion_por_el_anden(self):
        s = self.sections["110800080"]
        a = TO_GRID(-4.726872, 41.641998)
        b = TO_GRID(-4.726821, 41.642015)
        p = Point(s.path.coords[-1])
        t = s.contraste_ign
        self.assertEqual(s.length, 19410)
        before = LineString([(a[0] - 100, a[1]), a])
        after = LineString(
            [
                b,
                TO_GRID(-4.72627, 41.642205),
                TO_GRID(-4.726186, 41.642234),
                TO_GRID(-4.723639, 41.643114),
            ]
        )
        tramo, validado = continuacion(before, after, t, p)
        self.assertEqual(tramo, SALIDA)
        self.assertAlmostEqual(validado.length, 128.12, places=1)
        self.assertLess(validado.length, after.length)
        self.assertIsNone(continuacion(before, after.reverse(), t, p))
        self.assertIsNone(continuacion(None, after, t, p))
        self.assertIsNone(continuacion(before, None, t, p))
        self.assertIsNone(continuacion(before, after, None, p))
        self.assertIsNone(continuacion(translate(before, -30, 0), after, t, p))
        self.assertIsNone(continuacion(before, after, translate(t, 100, 0), p))
        self.assertIsNone(continuacion(before, after, t, translate(p, 10, 0)))
