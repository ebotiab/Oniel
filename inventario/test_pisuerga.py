import unittest
from dataclasses import replace
from datetime import timedelta

from horarios import Call, Train
from pisuerga import compare, same
from programa import INITIAL_DATE


class TestPisuerga(unittest.TestCase):
    def setUp(self):
        self.md = (
            Call("10600", 0, 10, True, False),
            Call("11014", 30, 34, True, True),
            Call("11200", 70, 70, False, True),
        )
        self.ld = (
            Call("17000", 0, 0, True, False),
            replace(self.md[0], arrival=5),
            self.md[1],
            replace(self.md[2], departure=80),
            Call("11300", 90, 90, False, True),
        )

    def test_solo_vale_el_mismo_tramo_sin_saltar_paradas(self):
        self.assertTrue(same(self.md, self.ld))
        self.assertFalse(same(self.md[::-1], self.ld))
        self.assertFalse(same(self.md[::2], self.ld))
        self.assertFalse(same(self.md[:1], self.ld))
        self.assertFalse(
            same(self.md, self.ld[:2] + (replace(self.md[1], arrival=31),) + self.ld[3:])
        )
        self.assertFalse(
            same(self.md, self.ld[:2] + (replace(self.md[1], departure=37),) + self.ld[3:])
        )

    def test_no_se_rellena_una_falta_con_otro_dia_y_no_se_elige_entre_dos_numeros(self):
        start = INITIAL_DATE
        prev = start - timedelta(days=1)
        later = start + timedelta(days=1)
        r = Train("renfe", "r", "37267", "MD", "ruta", self.md, frozenset((prev, start, later)))
        first = replace(r, number="04167", trip="f1", calls=self.ld, dates=frozenset((start,)))
        second = replace(first, number="04267", trip="f2")
        other = replace(first, source="iryo", trip="otro", dates=r.dates)
        self.assertEqual(
            compare([r, first, second, other]),
            [
                ("37267", start, r.sequence, ("04167", "04267")),
                ("37267", later, r.sequence, ()),
            ],
        )
