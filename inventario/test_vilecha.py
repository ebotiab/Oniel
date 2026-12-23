"""La oferta en un sentido del 37071 no se extiende a otros trenes."""

from copy import deepcopy
from datetime import date
from unittest import TestCase

from vilecha import EJE, FECHAS, HUELLA, NUMERO, PARTES, reviewed

DIA = date(2026, 12, 16)


class Vilecha(TestCase):
    def setUp(self):
        ida = [["a:0-1", 1], *([t, 1] for t in PARTES)]
        self.esperado = {
            "regional": {
                "ámbito": "MD",
                "tramos": ida,
                "huellas": [["renfe", NUMERO, HUELLA, FECHAS]],
            },
            "ida": {"ámbito": "AV", "tramos": ida, "huellas": []},
            "vuelta": {
                "ámbito": "AV",
                "tramos": [[t, -1] for t in PARTES[::-1]],
                "huellas": [],
            },
        }

    def test_un_regional_y_los_dos_sentidos_de_alta_velocidad(self):
        self.assertEqual(reviewed(DIA, self.esperado), {(EJE, t, "MD", 1) for t in PARTES})
        self.assertEqual(reviewed(date(2027, 1, 24), self.esperado), set())
        del self.esperado["regional"]
        self.assertEqual(reviewed(DIA, self.esperado), set())

    def test_otro_tren_u_otra_hora_obligan_a_revisar(self):
        otro = self.esperado | {"otro": self.esperado["regional"]}
        with self.assertRaisesRegex(ValueError, "regionales"):
            reviewed(DIA, otro)
        cambio = deepcopy(self.esperado)
        cambio["regional"]["huellas"][0][2] = "otra"
        with self.assertRaisesRegex(ValueError, "37071"):
            reviewed(DIA, cambio)
        del self.esperado["vuelta"]
        with self.assertRaisesRegex(ValueError, "sentido"):
            reviewed(DIA, self.esperado)
