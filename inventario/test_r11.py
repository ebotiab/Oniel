"""Cruce independiente de los dos GTFS de Renfe en la frontera de Portbou."""

import json
import unittest
from collections import Counter
from dataclasses import replace
from datetime import date

from datos_prueba import horarios_de_prueba
from horarios import ROOT, combine, read_trains
from r11 import comparar, en_frontera


class RegionalPortbou(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        files = horarios_de_prueba()
        source, (raw, _, issues) = next(files)
        assert source == "renfe"
        cls.national = combine(raw, issues)
        source, (raw, _, issues) = next(files)
        assert source == "rodalies"
        cls.regional = [t for t in combine(raw, issues) if en_frontera(t)]

    def test_el_horario_del_16_requeria_once_idas_regionales(self):
        anterior = json.loads((ROOT / "fuentes.json").read_text())["renfe-20261216"]
        raw, _, issues = read_trains("renfe", ROOT / anterior["archivo"])
        anterior_regional = json.loads((ROOT / "fuentes.json").read_text())["rodalies-20261216"]
        trenes, _, avisos = read_trains("rodalies", ROOT / anterior_regional["archivo"])
        frontera = [t for t in combine(trenes, avisos) if en_frontera(t)]
        self.comprobar(
            frontera,
            combine(raw, issues),
            (16, 17, 18, 21, 22, 23, 24, 28, 29, 30, 31),
            82,
            19,
            28,
            159,
        )

    def test_la_vuelta_no_se_duplica(self):
        self.comprobar(
            self.regional, self.national, (16,), 114, 24, 29, 192, (13, 14, 16, 17, 18, 19, 20, 21)
        )

    def comprobar(
        self,
        regional,
        oferta,
        dias_solo_regional,
        iguales,
        portbou,
        cerbere,
        vueltas,
        sin_cruce=(13, 14),
    ):
        observations = Counter()
        new = list(comparar(regional, oferta, observations))
        self.assertEqual(
            observations,
            {
                "15900 con ida solo en el regional hasta Cerbère": len(dias_solo_regional),
                "15904 tiene distinta hora en 79315": portbou,
                "15916 tiene distinta hora en 79315": portbou,
                "15918 termina en Portbou en un solo horario": len(sin_cruce),
                "15918 tiene distinta hora en 79316": cerbere,
                "R11 con ambas ofertas de ida y tiempos iguales": iguales,
                "vuelta de la R11 comprobada por las dos paradas, los permisos y las horas": vueltas,
            },
        )
        self.assertEqual({t.number for t in new}, {"15900", "15918"})
        self.assertEqual(
            {day for t in new if t.number == "15900" for day in t.dates},
            {date(2026, 12, d) for d in dias_solo_regional},
        )
        self.assertEqual(
            {day for t in new if t.number == "15918" for day in t.dates},
            {date(2027, 1, d) for d in sin_cruce},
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
