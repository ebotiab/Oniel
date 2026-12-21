import unittest
from datetime import date

from vigentes import comprobar


class Vigencia(unittest.TestCase):
    def setUp(self):
        self.p = {
            "patrón": "x",
            "operador": "renfe",
            "ámbito": "AV+MD",
            "origen": "a",
            "destino": "b",
            "desde": "2026-12-15",
            "hasta": "2026-12-16",
            "días": "2",
        }
        self.c = {"patrón": "x", "estado": "pendiente de comprobar en producción"}
        self.v = {"patrón": "x", "operador": "renfe", "número": "00001", "comprobación": "coincide"}
        self.a = {"patrón": "x", "número": "00001", "referencia": "aviso"}
        self.dia = date(2026, 12, 16)

    def test_inclusivo_y_sin_duplicar_variantes_ni_categorias(self):
        r = comprobar([self.p], [self.c], [self.v, self.v | {"número": "00002"}], [], self.dia)
        self.assertEqual(r["vigentes"], {"AV": 1, "MD": 1, "ambas": 1, "total": 1})

    def test_fin_anterior_al_dia_no_suma(self):
        r = comprobar([self.p], [self.c], [self.v], [self.a], date(2026, 12, 17))
        self.assertEqual(r["vigentes"]["total"], 0)
        self.assertEqual(len(r["solo_histórico"]), 1)
        self.assertFalse(r["incidencias"])

    def test_contradiccion_pendiente(self):
        r = comprobar([self.p], [self.c], [self.v], [self.a], self.dia)
        self.assertEqual(r["vigentes"]["total"], 0)
        self.assertEqual(r["incidencias"], {"x": "aviso"})

    def test_falta_la_api_o_cambia_un_numero_aplazado(self):
        for v in ([], [self.v | {"número": "00002"}], [self.v | {"comprobación": "error"}]):
            with self.assertRaises(ValueError):
                comprobar([self.p], [self.c], v, [self.a], self.dia)


if __name__ == "__main__":
    unittest.main()
