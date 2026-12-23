"""Casos de cambio y conservación de los calendarios internacionales."""

import unittest
from datetime import date

from ediciones_sncf import audit, compare
from recortar import french_mode


class Editions(unittest.TestCase):
    def test_actualizacion_diaria(self):
        actual = audit("sncf-2026-12-16-2209")
        self.assertEqual(actual["bajas"], {"2026-12-15": 18})
        self.assertEqual(actual["coincidencias"], 2952)
        self.assertEqual(actual["cambios"], {})
        self.assertEqual(actual["altas"], {})
        self.assertTrue(actual["mismas_paradas"])

    def test_cambio_del_18_en_portbou(self):
        report = audit("sncf-20261217")
        self.assertEqual(report["coincidencias"], 2932)
        self.assertEqual(report["bajas"], {"2026-12-15": 18, "2026-12-16": 18, "2026-12-18": 2})
        self.assertTrue(report["mismas_paradas"])
        self.assertFalse(report["altas"] or report["cambios"])

    def test_edicion_nocturna_del_22_en_portbou(self):
        report = audit("sncf", previous="sncf-20261218")
        self.assertEqual(report["coincidencias"], 2821)
        self.assertTrue(report["mismas_paradas"])
        self.assertEqual(report["trenes_día_después"], 2828)
        self.assertEqual(report["altas"], {})
        self.assertEqual(
            report["bajas"],
            {
                "2026-12-18": 17,
                "2026-12-19": 19,
                "2026-12-20": 13,
                "2026-12-21": 18,
                "2026-12-22": 2,
                "2026-12-23": 13,
            },
        )
        self.assertEqual(
            report["cambios"],
            {
                **{f"2027-02-{dia}": 1 for dia in range(22, 27)},
                "2027-05-16": 1,
                "2027-05-29": 1,
            },
        )

    def test_cinco_pasos_menos_el_domingo_20_en_portbou(self):
        report = audit("sncf-20261218", previous="sncf-20261217")
        self.assertEqual(report["coincidencias"], 2907)
        self.assertEqual(report["bajas"], {"2026-12-17": 18, "2026-12-20": 5})
        self.assertEqual(report["altas"], {"2026-12-18": 1})
        self.assertEqual(report["cambios"], {"2026-12-19": 1, "2026-12-20": 1})
        self.assertEqual(report["trenes_día_después"], 2910)
        self.assertTrue(report["mismas_paradas"])

    def test_autocares_en_ruta_ferroviaria(self):
        stops = ["StopPoint:OCECar TER-71793150", "StopPoint:OCECar TER-87785006"]
        for points in (stops, stops[::-1]):
            self.assertEqual(french_mode(points), "autobús")
        rail = [s.replace("OCECar", "OCETrain") for s in stops]
        self.assertEqual(french_mode(rail), "tren internacional")
        for mixed in ([stops[0], rail[1]], [rail[0], stops[1]], [*stops, "otro"]):
            with self.assertRaises(ValueError):
                french_mode(mixed)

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
