"""Horarios y permisos de las plazas de Proximidad en trenes pasantes."""

import unittest
from collections import Counter
from dataclasses import replace
from datetime import date, timedelta

from algeciras import contrastar as separar
from cartagena import BILLETES, PARADAS, contrastar
from guadalquivir import contrastar as agrupar
from horarios import inputs
from huercal import contrastar as huercal
from programa import rail_portion


class Cartagena(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        raw, cls.stations, issues = dict(inputs())["renfe"]
        servicios = list(huercal(separar(agrupar(raw, issues), issues), issues))
        cls.trenes = [t for t in servicios if "61307" in t.sequence]
        cls.cortos = [
            t
            for t in servicios
            if t.number == "11093" and "61015" in t.sequence and "61307" not in t.sequence
        ]

    def test_navidad_y_ano_nuevo_solo_desde_murcia(self):
        self.assertEqual(len(self.cortos), 2)
        self.assertCountEqual(
            [d for corto in self.cortos for d in corto.dates],
            [date(2026, 12, 25), date(2027, 1, 1)],
        )
        for corto in self.cortos:
            self.assertEqual(tuple(corto.sequence), ("61200", "61015", "61012", "61005", "60600"))
            camino, notas = rail_portion(corto, self.stations)
            self.assertFalse(camino)
            self.assertIn("Archena", notas[0])

    def test_ofertas_y_trenes_por_dia(self):
        registro = Counter()
        trenes = list(contrastar(self.trenes, registro))
        self.assertEqual(sum(len(t.dates) for t in self.trenes), 1053)
        self.assertEqual(sum(len(t.dates) for t in trenes), 862)
        self.assertEqual(sorted(registro.values()), [2, 29, 40, 40, 41, 41])
        autocares = [t for t in trenes if not rail_portion(t, self.stations)[0]]
        self.assertEqual({t.number for t in autocares}, {"11092", "11093", "11182", "11183"})
        self.assertEqual(sum(len(t.dates) for t in autocares), 158)
        fechas = {date(2026, 12, 16) + timedelta(days=i) for i in range(40)}
        for numero in ("11092", "11093", "11182", "11183"):
            omitidas = {date(2026, 12, 25), date(2027, 1, 1)} if numero == "11093" else set()
            self.assertCountEqual(
                [d for t in autocares if t.number == numero for d in t.dates], fechas - omitidas
            )
        self.assertTrue(all("Archena" in rail_portion(t, self.stations)[1][0] for t in autocares))
        trenes = [t for t in trenes if rail_portion(t, self.stations)[0]]
        self.assertEqual(sum(len(t.dates) for t in trenes), 704)
        muestras = Counter(d for t in trenes for d in t.dates)
        self.assertEqual(
            (len(muestras), min(muestras), max(muestras)),
            (41, date(2026, 12, 15), date(2027, 1, 24)),
        )
        self.assertEqual(muestras[date(2026, 12, 18)], 20)
        for t in trenes:
            if t.number in BILLETES:
                self.assertIn(t.number, {"37460", "37463"})
                self.assertEqual(t.dates, {date(2026, 12, 15)})
            if t.number in {"01460", "01463"}:
                self.assertEqual(
                    sum(day.boarding and day.alighting for day in t.calls if day.stop in PARADAS), 3
                )
            if t.number == "35623":
                self.assertEqual(
                    [(p.arrival, p.departure) for p in t.calls if p.stop == "61304"],
                    [(75840, 75900)],
                )

    def test_rechaza_una_venta_o_un_minuto_distintos(self):
        for numero, campo in [("37463", "boarding"), ("38623", "departure")]:

            def cambio(t, numero=numero, campo=campo):
                if t.number != numero:
                    return t
                return replace(
                    t,
                    calls=tuple(
                        replace(p, **{campo: False if campo == "boarding" else 75900})
                        if p.stop == "61304"
                        else p
                        for p in t.calls
                    ),
                )

            with self.assertRaisesRegex(ValueError, "Hora o permiso"):
                list(contrastar(map(cambio, self.trenes), Counter()))

    def test_no_pierde_la_oferta_si_falta_la_rama(self):
        with self.assertRaisesRegex(ValueError, "oferta de 38604"):
            list(contrastar([t for t in self.trenes if t.number != "35604"], Counter()))
