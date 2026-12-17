from dataclasses import replace
from datetime import date
from unittest import TestCase

from ediciones_renfe import compare, expand
from horarios import Call, Train, relevo
from programa import es_rl3_1917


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

    def test_el_relevo_conserva_el_historico_sin_solapar_ediciones(self):
        ayer, hoy = date(2026, 12, 16), date(2026, 12, 17)
        a = Train("renfe", "ant", "00876", "AVE", "r", (), frozenset({ayer, hoy}))
        b = replace(a, trip="nuevo")
        vieja = replace(a, number="00123", dates=frozenset({ayer}))
        viajes = relevo([a, vieja], [b], hoy)
        self.assertEqual(
            viajes, [replace(a, dates=frozenset({ayer})), vieja, replace(b, dates=frozenset({hoy}))]
        )
        with self.assertRaises(ValueError):
            relevo([a], [vieja], hoy)

    def test_15639_no_se_excluye_solo_por_los_extremos(self):
        stops = "78500 78408 78407 78406 78405 78404 78403 78402 78400".split()
        minutes = [1157, 1167, 1171, 1176, 1180, 1184, 1189, 1197, 1208]
        calls = tuple(
            Call(k, m * 60, m * 60, True, True) for k, m in zip(stops, minutes, strict=True)
        )
        t = Train("renfe", "a", "15639", "Regional", "r", calls, frozenset({date(2026, 12, 17)}))
        self.assertTrue(es_rl3_1917(t))
        self.assertFalse(es_rl3_1917(replace(t, number="15641")))
        self.assertFalse(es_rl3_1917(replace(t, calls=calls[:3] + calls[4:])))
        self.assertFalse(
            es_rl3_1917(replace(t, calls=(replace(calls[0], departure=69480), *calls[1:])))
        )
