"""Cruce independiente de los dos GTFS de Renfe en la frontera de Portbou."""

import unittest
from collections import Counter
from dataclasses import replace
from datetime import date

from horarios import combine, inputs
from r11 import comparar, en_frontera


class RegionalPortbou(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        files = inputs()
        source, (raw, _, issues) = next(files)
        assert source == "renfe"
        cls.national = combine(raw, issues)
        source, (raw, _, issues) = next(files)
        assert source == "rodalies"
        cls.regional = [t for t in combine(raw, issues) if en_frontera(t)]

    def test_la_vuelta_no_se_duplica(self):
        observations = Counter()
        new = list(comparar(self.regional, self.national, observations))
        self.assertEqual(
            observations,
            {
                "15900 con ida solo en el regional hasta Cerbère": 11,
                "15904 tiene distinta hora en 79315": 19,
                "15916 tiene distinta hora en 79315": 19,
                "15918 termina en Portbou en un solo horario": 2,
                "15918 tiene distinta hora en 79316": 28,
                "R11 con ambas ofertas de ida y tiempos iguales": 82,
                "vuelta de la R11 comprobada por las dos paradas, los permisos y las horas": 159,
            },
        )
        self.assertEqual({t.number for t in new}, {"15900", "15918"})
        self.assertEqual(
            {day for t in new if t.number == "15900" for day in t.dates},
            {date(2026, 12, d) for d in (16, 17, 18, 21, 22, 23, 24, 28, 29, 30, 31)},
        )
        self.assertEqual(
            {day for t in new if t.number == "15918" for day in t.dates},
            {date(2027, 1, 13), date(2027, 1, 14)},
        )
        for trip in new:
            if trip.number == "15900":
                self.assertEqual(trip.sequence[-2:], ("79315", "79316"))
                self.assertEqual(len(trip.calls), 28)
                self.assertTrue(trip.calls[-1].alighting)
            else:
                self.assertEqual(trip.sequence[-1], "79315")

    def test_si_falta_el_regreso_hay_que_revisarlo(self):
        outbound = next(t for t in self.regional if t.number == "15900")
        self.assertFalse(en_frontera(replace(outbound, label="R1")))
        with self.assertRaisesRegex(ValueError, "cotejar el regreso"):
            list(comparar([outbound], [t for t in self.national if t.number != "30900"], Counter()))
