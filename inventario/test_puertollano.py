"""Evitar que la reapertura duplique el plan anterior."""

import unittest
from datetime import date

from programa import PAT_DAYS, periods, rail_portion
from test_inventario import trip


class AvantPuertollano(unittest.TestCase):
    def test_cambio_de_plan_en_los_dos_sentidos(self):
        day = date(2026, 12, 17)
        for stops in ("60000 37200 37300", "37300 37200 60000"):
            t = trip("08061", stops, product="AVANT", days=PAT_DAYS | {day})
            before, after = list(periods(t))
            self.assertEqual(before.dates, PAT_DAYS)
            self.assertEqual(after.dates, {day})
            self.assertEqual(rail_portion(before, {})[0], ())
            self.assertEqual(
                rail_portion(after, {})[0], tuple(stops.replace("37300", "37700").split())
            )

    def test_el_refuerzo_sigue_terminando_en_ciudad_real(self):
        t = trip("35816", "18000 37200 37300", product="AVANT")
        self.assertEqual(list(periods(t)), [t])
        self.assertEqual(rail_portion(t, {})[0], ("18000", "37200"))

    def test_no_se_retiran_los_avant_con_otra_secuencia(self):
        t = trip("08072", "60600 03208 60000 92102", product="AVANT")
        self.assertEqual(rail_portion(t, {})[0], t.sequence)
