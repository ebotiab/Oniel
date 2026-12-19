"""Contraste de los dos extremos del plan alternativo del Guadalquivir."""

import unittest
from collections import Counter
from dataclasses import replace
from datetime import date

from control import without_rail
from datos_prueba import horarios_de_prueba
from ejes import read_table
from guadalquivir import CORTE, contrastar, en_tren, mismo_tren
from horarios import combine


class Transbordos(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        raw, _, issues = dict(horarios_de_prueba())["renfe"]
        cls.todos = combine(raw, issues)
        cls.numeros = {t.number: t for t in cls.todos}
        cls.cuentas = Counter()
        cls.trenes = contrastar(raw, cls.cuentas)

    def test_conservar_las_estaciones_sin_prolongar_la_suspension(self):
        plans = list(read_table("suspensiones"))
        codes = list(read_table("paradas-suspendidas"))
        reviewed = without_rail(date(2026, 12, 17), plans, codes)
        self.assertIn("03100", reviewed)
        self.assertIn("50403", reviewed)
        self.assertIn("56004", reviewed)
        self.assertTrue({"50413", "50202", "50500"}.isdisjoint(reviewed))
        self.assertNotIn("03100", without_rail(date(2026, 9, 5), plans, codes))
        self.assertNotIn("03100", without_rail(date(2026, 12, 18), plans, codes))

    def test_todas_las_fechas_y_los_dos_sentidos(self):
        self.assertEqual(
            sorted(
                v
                for k, v in self.cuentas.items()
                if k.startswith(("solo carretera", "tarifa con", "transbordo en"))
            ),
            [134, 576, 928],
        )
        self.assertFalse(any(CORTE.intersection(t.sequence) for t in self.trenes))
        self.assertEqual(
            sum(len(t.dates) for t in self.todos) - sum(len(t.dates) for t in self.trenes),
            710 + 215,
        )
        for lugar, numeros in (
            ("50202", ("18031", "18032", "00694", "00697", "18034")),
            ("50413", ("13203", "13202")),
            ("50500", ("13001", "13035")),
        ):
            for n in numeros:
                trenes = [t for t in self.trenes if t.number == n]
                self.assertTrue(trenes)
                for tren in trenes:
                    self.assertIn(lugar, (tren.sequence[0], tren.sequence[-1]))
                    parada = tren.calls[tren.sequence.index(lugar)]
                    self.assertEqual(parada.arrival, parada.departure)
                    self.assertNotEqual(parada.boarding, parada.alighting)
        for n, m in (("00694", 753), ("00697", 978), ("18034", 1204)):
            train = en_tren(self.numeros[n])
            self.assertEqual(train.calls[train.sequence.index("50202")].arrival, 60 * m)

    def test_palma_del_rio_y_cordoba_con_el_billete_del_valle(self):
        self.assertEqual(self.cuentas["billete del Valle en el mismo regional de Cádiz"], 215)
        for numero in ("38015", "38030", "38031", "38032", "38103", "38120"):
            self.assertFalse(any(t.number == numero for t in self.trenes))
            principal = "130" + numero[-2:]
            self.assertTrue(any(t.number == principal for t in self.trenes))
        # Si faltara el regional un día, no se puede retirar una tarifa por su número.
        raw, _, _ = dict(horarios_de_prueba())["renfe"]
        with self.assertRaisesRegex(ValueError, "38015"):
            contrastar([t for t in raw if t.number != "13015"], Counter())

    def test_solo_con_la_misma_oferta_y_el_mismo_dia(self):
        copia = self.numeros["38079"]
        real = next(t for t in self.todos if t.number == "13079" and t.dates & copia.dates)
        a = en_tren(copia)
        b = en_tren(real)
        self.assertTrue(mismo_tren(a, b))
        self.assertFalse(mismo_tren(replace(a, calls=tuple(reversed(a.calls))), b))
        c = a.calls[-1]
        self.assertFalse(
            mismo_tren(replace(a, calls=(*a.calls[:-1], replace(c, arrival=c.arrival + 120))), b)
        )
        with self.assertRaisesRegex(ValueError, "38079"):
            contrastar([copia], Counter())

    def test_no_alargar_el_cuadro_ni_aceptar_un_tren_nuevo(self):
        t = self.numeros["00694"]
        with self.assertRaisesRegex(ValueError, "calendario"):
            en_tren(replace(t, dates=frozenset([date(2027, 1, 25)])))
        with self.assertRaisesRegex(ValueError, "modo"):
            en_tren(replace(t, number="99099"))
        self.assertIsNone(en_tren(self.numeros["35279"]))
        self.assertIsNone(en_tren(self.numeros["13331"]))
