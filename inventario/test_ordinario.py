from collections import Counter
from dataclasses import replace
from datetime import date
from unittest import TestCase

from castelldefels import ajustar
from datos_prueba import horarios_de_prueba
from horarios import combine
from ordinario import COMPLETOS, FECHAS, cotejar, resto, unir_18098, verificar_oferta
from r16 import corregir, por_fecha


class Ordinario(TestCase):
    @classmethod
    def setUpClass(cls):
        files = horarios_de_prueba()
        _, (principal, _, issues) = next(files)
        _, (regionales, _, _) = next(files)
        cls.regionales = regionales
        cls.nacionales = ajustar(
            corregir(combine(principal, issues), regionales, issues), regionales, issues
        )
        cls.issues = Counter()
        cls.cotejados = cotejar(cls.nacionales, regionales, cls.issues)
        cls.casos = por_fecha(t for t in cls.cotejados if t.number in COMPLETOS | {"18096"})
        cls.regional = por_fecha(
            t for t in regionales if t.number in COMPLETOS | {"18096", "18098"}
        )

    def test_mismo_servicio_sin_extender_las_fechas(self):
        self.assertEqual(len(FECHAS), 26)
        self.assertEqual(sum(1 for d, n in self.casos if d in FECHAS and n in COMPLETOS), 572)
        self.assertEqual(
            self.issues["18098, continuación del 18096 con salida de Vilanova a las 23:02"], 26
        )
        self.assertFalse(
            any(
                t.dates & FECHAS and t.number in COMPLETOS | {"18098"}
                for t in resto(self.regionales)
            )
        )
        self.assertEqual(max(FECHAS), date(2027, 1, 16))
        for dia in FECHAS | {date(2027, 1, 17), date(2027, 1, 24)}:
            t = self.casos[dia, "18096"]
            self.assertEqual(t.sequence.count("65402"), 2 if dia in FECHAS else 1)
            c = t.calls[t.sequence.index("71700")]
            self.assertEqual((c.arrival, c.departure), (82860, 82920 if dia in FECHAS else 82860))
            self.assertTrue(all(c.alighting and not c.boarding for c in t.calls[-3:]))

    def test_el_bloque_no_basta_para_identificar_la_continuacion(self):
        d = min(FECHAS)
        t = next(t for t in self.nacionales if t.number == "18096" and d in t.dates)
        a = self.regional[d, "18096"]
        b = self.regional[d, "18098"]
        for r in [
            replace(b, block="otro"),
            replace(b, calls=b.calls[1:]),
            replace(
                b, calls=(*b.calls[:-1], replace(b.calls[-1], arrival=b.calls[-1].arrival + 1))
            ),
        ]:
            with self.assertRaises(ValueError):
                unir_18098(t, a, r)
        with self.assertRaises(ValueError):
            cotejar(self.nacionales, [x for x in self.regionales if x is not b], Counter())

    def test_segundos_y_permisos_urbanos(self):
        d = min(FECHAS)
        t = self.casos[d, "18124"]
        local = self.regional[d, "18124"]
        self.assertGreater(verificar_oferta(t, local), 0)
        i = t.sequence.index("71801")
        for c in [
            replace(t.calls[i], boarding=True),
            replace(t.calls[i], departure=t.calls[i].departure + 1),
        ]:
            with self.assertRaises(ValueError):
                verificar_oferta(replace(t, calls=(*t.calls[:i], c, *t.calls[i + 1 :])), local)
