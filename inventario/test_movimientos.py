"""No se acortan los pasos ferroviarios al último destino a la venta."""

import json
import unittest
from datetime import date

from contraste_horario import reconcile
from horarios import Call, Train
from programa import technical, time_fingerprint
from test_contraste import read, source


class Movimientos(unittest.TestCase):
    def setUp(self):
        self.inicial = ["000", 0, 0, False, False]
        self.final = ["004", 120, 120, False, False]
        self.calls = [self.inicial, *source()["paradas"], self.final]
        self.row = source() | {
            "paradas": self.calls,
            "pasos": [["L:D:A", True, "estimado"], *source()["pasos"], ["L:C:E", True, "estimado"]],
        }
        self.period = "2026-12-18 2026-12-20"
        self.move = {
            "tren": "12345",
            "fechas": self.period,
            "secuencia": ["000", "001", "003", "004"],
            "huella": time_fingerprint(self.calls),
        }
        self.nodes = {"000": "D", "001": "A", "003": "C", "004": "E"}
        self.network = {
            "P": {
                "tramos_oniel": "L:A:B L:B:C",
                "estado": "pendiente de revisión",
                "movimientos": json.dumps([["L:D:A", "L:A:B", "L:B:C", "L:C:E"]]),
            }
        }

    def check(self, row):
        actual, _ = read([row])
        p = {
            "operador": "renfe",
            "ámbito": "MD",
            "paradas": ["001", "003"],
            "calendario": {"12345": self.period},
            "huellas": [["renfe", "12345", time_fingerprint(source()["paradas"]), self.period]],
            "observaciones": [],
            "movimientos": [self.move],
        }
        return reconcile({"P": p}, actual, self.network, self.nodes, "2026-12-16")

    def test_original(self):
        t = Train(
            "renfe",
            "T",
            "12345",
            "Regional",
            "r",
            tuple(Call(*x) for x in self.calls),
            frozenset({date(2026, 12, 18)}),
        )
        self.assertEqual(
            technical(t, {}, ("001", "003")), (tuple(self.move["secuencia"]), self.move["huella"])
        )
        self.assertIsNone(technical(t, {}, ("001",)))
        self.assertEqual(self.check(self.row)[0][0][3], 2)

    def test_ni_venta_ni_recorte(self):
        for x in [
            source(),
            self.row | {"pasos": self.row["pasos"][:-1]},
            self.row | {"paradas": [*self.calls[:-1], ["004", 120, 120, False, True]]},
            self.row | {"paradas": [*self.calls[:-1], ["004", 180, 180, False, False]]},
        ]:
            self.assertEqual(self.check(x)[2], [])
        self.network["P"]["tramos_oniel"] = "L:A:C"
        self.assertEqual(self.check(self.row)[2], [])

    def test_movimiento_solo_en_su_fecha(self):
        self.move["fechas"] = "2026-12-18"
        self.assertEqual(self.check(self.row)[0][0][3], 1)
        self.assertEqual(self.check(self.row)[2], [])

    def test_ruta_no_comprobada(self):
        self.network["P"]["movimientos"] = "[[]]"
        self.assertEqual(self.check(self.row)[2], [])
