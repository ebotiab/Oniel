from collections import Counter
from dataclasses import replace
from datetime import date
from unittest import TestCase

from castelldefels import ENLACE, HORAS, PLAN, SALIDAS, ajustar, comparar, descontar
from datos_prueba import horarios_de_prueba
from horarios import combine
from r16 import corregir


class Plan(TestCase):
    @classmethod
    def setUpClass(cls):
        files = horarios_de_prueba()
        _, (raw, _, issues) = next(files)
        _, (regional, _, _) = next(files)
        cls.trenes = corregir(combine(raw, issues), regional, issues)
        cls.regional = regional
        cls.resultado = ajustar(cls.trenes, regional, issues)
        cls.casos = {
            (t.number, d): t for t in cls.resultado if t.number in HORAS for d in t.dates & PLAN
        }

    def test_dos_ediciones_siete_dias_sin_enlace_por_carretera(self):
        self.assertEqual(len(self.casos), 168)
        for (n, d), t in self.casos.items():
            self.assertFalse({"79400", "71802", "71801"}.intersection(t.sequence))
            sale = n in SALIDAS
            c = t.calls[0 if sale else -1]
            self.assertEqual((c.stop, c.boarding, c.alighting), (ENLACE, sale, not sale))
            self.assertEqual(c.arrival, c.departure)
            if n == "15060":
                self.assertEqual(c.arrival, 709 * 60)
            if n == "18120":
                self.assertEqual(c.arrival, 442 * 60)
            if n == "18121":
                self.assertEqual(c.departure, 409 * 60)
            if n == "15061":
                self.assertEqual(c.departure, 559 * 60)
            self.assertIn(d, PLAN)

    def test_antes_y_despues_del_corte_no_cambia_la_oferta(self):
        def firmas(trenes):
            return {
                (t.number, d, t.calls) for t in trenes if t.number in HORAS for d in t.dates - PLAN
            }

        originales = firmas(self.trenes)
        self.assertEqual(firmas(self.resultado), originales)
        self.assertEqual(sum(d == date(2026, 12, 22) for n, d, c in originales), 24)
        self.assertEqual(firmas(descontar(self.regional)), firmas(self.regional))
        self.assertFalse(any(t.dates & PLAN for t in descontar(self.regional) if t.number in HORAS))

    def test_exige_los_dias_y_los_segundos(self):
        n = "18121"
        r = next(t for t in self.regional if t.number == n and t.dates & PLAN)
        calls = self.casos[n, min(r.dates & PLAN)].calls
        for i in [0, 1, -1]:
            changed = list(r.calls)
            changed[i] = replace(changed[i], departure=changed[i].departure + 1)
            with self.assertRaises(ValueError):
                comparar(calls, replace(r, calls=tuple(changed)))
        with self.assertRaisesRegex(ValueError, "Falta 18121"):
            ajustar(self.trenes, [t for t in self.regional if t is not r], Counter())
        with self.assertRaisesRegex(ValueError, "Comprobar la oferta"):
            ajustar(self.trenes, [*self.regional, r], Counter())

    def test_rechaza_un_permiso_indebido_y_un_cambio_en_la_estancia(self):
        r = next(t for t in self.regional if t.number == "18124" and t.dates & PLAN)
        calls = self.casos["18124", min(r.dates & PLAN)].calls
        i = r.sequence.index("65402")
        for c in [
            replace(r.calls[i], boarding=False),
            replace(r.calls[i], arrival=r.calls[i].arrival + 1),
        ]:
            changed = (*r.calls[:i], c, *r.calls[i + 1 :])
            with self.assertRaises(ValueError):
                comparar(calls, replace(r, calls=changed))
