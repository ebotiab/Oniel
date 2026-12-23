"""Comprobar el ámbito, los calendarios y los controles de cambios de la E1."""

import json
import unittest
from collections import Counter
from datetime import date

from calendario_e1 import BASE, PREVIA, PROGRAMADOS, REYES, analizar, leer, original


class CambiosE1(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.antes = leer(original(PREVIA))
        cls.despues = leer(original(BASE))

    def test_resultado_y_dias_sin_respaldo(self):
        r = analizar(self.antes, self.despues)
        self.assertEqual(r, json.loads((BASE / "resultado.json").read_bytes()))
        dias = [8, *range(11, 16), *range(18, 23), *range(25, 30)]
        self.assertEqual(
            r["días sin regional en el fichero"], [str(date(2027, 1, n)) for n in dias]
        )

    def test_los_cortos_no_reintroducen_la_oferta_metropolitana(self):
        altas = self.despues[1] - self.antes[1]
        for fecha in PROGRAMADOS:
            totales = Counter()
            for (dia, tipo, ps), n in altas.items():
                if fecha == dia:
                    totales[tipo] += n
                    if tipo == "corto":
                        self.assertEqual(
                            (ps[0][2], ps[-1][2], len(ps)), ("Durango", "Elgoibar", 13)
                        )
            self.assertEqual(totales, {"excluido": 103, "regional": 65, "corto": 1})

    def test_el_especial_de_hendaia_no_se_cuenta_dos_veces(self):
        for _, edicion in (self.antes, self.despues):
            especiales = [(d, n) for (d, t, _), n in edicion.items() if t == "frontera"]
            self.assertEqual(especiales, [(date(2027, 1, 2), 1)])

    def test_un_cambio_en_reyes_obliga_a_revisar_la_oferta(self):
        periodo, trenes = self.despues
        modificados = Counter(trenes)
        k = next(k for k in trenes if k[0] == REYES and k[1] == "regional")
        modificados[k] += 1
        with self.assertRaises(AssertionError):
            analizar(self.antes, (periodo, modificados))

    def test_una_baja_en_el_periodo_comun_no_pasa_inadvertida(self):
        periodo, trenes = self.despues
        modificados = Counter(trenes)
        k = next(k for k in trenes if k[0] == date(2026, 12, 24) and k[1] == "regional")
        del modificados[k]
        with self.assertRaises(AssertionError):
            analizar(self.antes, (periodo, modificados))


if __name__ == "__main__":
    unittest.main()
