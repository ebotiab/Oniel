"""La oferta regional que usa la 740 y el servicio exclusivo de la C1."""

import json
import unittest
from datetime import date

from datos_prueba import horarios_de_prueba
from ferrol import NUMEROS
from horarios import ROOT, combine
from programa import commuter


class Costa(unittest.TestCase):
    def test_delimitacion_de_la_c1_y_los_regionales(self):
        cruce = json.loads((ROOT / "criterios/ferrol-c1.json").read_bytes())
        self.assertEqual(cruce["solo_c1"], [["71800", "2026-12-25"]])
        self.assertEqual(
            cruce["coincidencias_completas"], [["71800", "2027-01-01", "7180022027-01-01"]]
        )
        comunes = cruce["regionales_hasta_ribadeo_o_mas"]
        self.assertEqual(set(comunes), NUMEROS)
        self.assertEqual(sum(comunes.values()), 236)
        self.assertEqual(
            cruce["diferencias_en_salidas_de_la_oferta_local"],
            {"71830 05107 120 s": 30, "71830 05127 120 s": 30, "71832 05139 60 s": 30},
        )
        raw, _, issues = dict(horarios_de_prueba())["renfe"]
        largos = set()
        unicamente = []
        for t in combine(raw, issues):
            if t.number not in NUMEROS:
                continue
            if "05193" in t.sequence:
                self.assertIsNone(commuter(t.number, t.sequence))
                largos.add(t.number)
            else:
                self.assertEqual(len(t.sequence), 24)
                self.assertEqual(commuter(t.number, t.sequence), "C1 de Ferrol")
                unicamente.extend((t.number, dia) for dia in t.dates)
        self.assertEqual(largos, NUMEROS)
        self.assertEqual(unicamente, [("71800", date(2027, 1, 1))])
        self.assertIsNone(commuter("71802", ("05139", "21010")))
        self.assertIsNone(commuter("71800", ("05193", "05139", "21010")))
