"""Casos de cambio y conservación de los calendarios internacionales."""

import unittest
from datetime import date

from ediciones_sncf import audit, compare


class Editions(unittest.TestCase):
    def test_actualizacion_diaria(self):
        actual = audit("sncf-2026-12-16-2209")
        self.assertEqual(actual["bajas"], {"2026-12-15": 18})
        self.assertEqual(actual["coincidencias"], 2952)
        self.assertEqual(actual["cambios"], {})
        self.assertEqual(actual["altas"], {})
        self.assertTrue(actual["mismas_paradas"])

    def test_fecha_cambiada_o_servicio_nuevo(self):
        key = date(2026, 12, 20), "12345"
        other = key[0], "23456"
        report = compare({key: (90, 118)}, {key: (90, 119), other: (90, 118)})
        self.assertEqual(report["altas"], {"2026-12-20": 1})
        self.assertEqual(report["cambios"], {"2026-12-20": 1})
        self.assertEqual(report["coincidencias"], 0)

    def test_sin_periodo_comun(self):
        with self.assertRaisesRegex(ValueError, "solapan"):
            compare({(date(2026, 12, 16), "1"): ()}, {(date(2026, 12, 17), "1"): ()})
