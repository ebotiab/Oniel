"""El corte no crea trenes a Algeciras, ni borra las paradas de la línea."""

import unittest
from collections import Counter
from dataclasses import replace
from datetime import date, timedelta

from algeciras import AUTOBUSES, BILLETES, contrastar
from datos_prueba import horarios_de_prueba
from guadalquivir import contrastar as agrupar


class Algeciras(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        raw, _, issues = dict(horarios_de_prueba())["renfe"]
        cls.trenes = agrupar(raw, issues)

    def test_todos_los_dias_de_las_tres_ediciones(self):
        conteo = Counter()
        result = contrastar(self.trenes, conteo)
        self.assertEqual([t for t in self.trenes if "55020" not in t.sequence], result)
        self.assertEqual(sum(v for k, v in conteo.items() if k.startswith("autobús")), 406)
        self.assertEqual(sum(v for k, v in conteo.items() if k.startswith("billete")), 80)
        for i in range(41):
            dia = date(2026, 12, 15) + timedelta(days=i)
            esperados = set(AUTOBUSES)
            if dia in {date(2026, 12, 25), date(2027, 1, 1)}:
                esperados.remove("13063")
            if dia in {date(2026, 12, 24), date(2026, 12, 31)}:
                esperados.remove("13076")
            if i:
                esperados.update(BILLETES)
            self.assertEqual(
                {t.number for t in self.trenes if "55020" in t.sequence and dia in t.dates},
                esperados,
            )
            self.assertEqual(
                {t.number for t in result if dia in t.dates and t.number in BILLETES.values()},
                set(BILLETES.values()),
            )

    def test_una_coincidencia_parcial_no_respalda_el_billete(self):
        dia = date(2026, 12, 18)
        m = {t.number: t for t in self.trenes if dia in t.dates}
        ida, ave = m["09331"], m["02193"]
        falta = replace(ave, dates=ave.dates - {dia})
        a, b, p, c, d = ave.calls
        for trenes in [
            [],
            [ave, ave],
            [falta],
            [m["02197"]],
            [replace(ave, calls=(a, b, c, d))],
            [replace(ave, calls=(a, b, replace(p, arrival=p.arrival + 60), c, d))],
            [replace(ave, calls=(a, b, p, replace(c, departure=c.departure - 60), d))],
        ]:
            with self.assertRaisesRegex(ValueError, "09331"):
                contrastar([ida, *trenes], Counter())

    def test_si_cambia_el_recorrido_o_el_periodo_hay_que_volver_a_comprobarlo(self):
        bus = next(t for t in self.trenes if t.number == "35064")
        for oferta in [
            [bus, bus],
            [replace(bus, calls=bus.calls[1:])],
            [replace(bus, dates={date(2027, 1, 25)})],
            [replace(bus, label="AVE")],
        ]:
            with self.assertRaisesRegex(ValueError, "35064"):
                contrastar(oferta, Counter())
