from dataclasses import replace
from datetime import date
from unittest import TestCase

from ediciones_renfe import compare, expand
from horarios import Call, Train


class Fechas(TestCase):
    def test_cuentan_los_segundos_los_permisos_y_los_fragmentos(self):
        d = date(2026, 12, 17)
        ayer = date(2026, 12, 16)
        a = Call("a", 0, 60, True, False)
        b = Call("b", 125, 125, False, True)
        t = Train("renfe", "original", "07100", "AVE", "r", (a, b), frozenset({d, ayer}))
        otra = replace(t, trip="otra", route="nueva", dates=frozenset({d}))
        old = expand([t])
        same = compare(old, expand([otra]), d)
        self.assertEqual(same["diferencias"], {})
        self.assertEqual(same["anteriores_al_corte"], {"baja": 1})
        for runs in (
            [otra, otra],
            [replace(otra, calls=(replace(a, departure=61), b))],
            [replace(otra, calls=(a, replace(b, alighting=False)))],
            [replace(otra, calls=(b, a))],
            [replace(otra, label="AVANT")],
        ):
            self.assertEqual(compare(old, expand(runs), d)["diferencias"], {"cambio": 1})
        new = expand([replace(otra, number="07101")])
        self.assertEqual(compare(old, new, d)["diferencias"], {"alta": 1, "baja": 1})
