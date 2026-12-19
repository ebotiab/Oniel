"""Contraste independiente de las plazas regionales en los trenes de Madrid."""

import unittest
from collections import Counter
from dataclasses import replace
from datetime import date, timedelta

from algeciras import contrastar as separar
from datos_prueba import horarios_de_prueba
from guadalquivir import contrastar as agrupar
from huercal import BILLETES, OFERTA, contrastar


class Huercal(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        raw, _, issues = dict(horarios_de_prueba())["renfe"]
        cls.trenes = separar(agrupar(raw, issues), issues)

    def test_dos_numeros_del_mismo_tren_y_autobus_hasta_almeria(self):
        conteo = Counter()
        servicios = list(contrastar(self.trenes, conteo))
        self.assertFalse(any("56312" in t.sequence or t.number in BILLETES for t in servicios))
        self.assertEqual(sum(v for k, v in conteo.items() if k.startswith("billete")), 82)
        self.assertEqual(sum(v for k, v in conteo.items() if k.startswith("autobús")), 406)
        fechas = Counter()
        for t in servicios:
            if t.number not in OFERTA:
                continue
            self.assertEqual(t.sequence, tuple(i for i in OFERTA[t.number] if i != "56312"))
            if t.sequence[0] == "56310":
                h = t.calls[0]
                self.assertEqual((h.boarding, h.alighting), (True, False))
            else:
                h = t.calls[-1]
                self.assertEqual((h.boarding, h.alighting), (False, True))
            self.assertEqual(h.arrival, h.departure)
            for d in t.dates:
                fechas[d, t.number] += 1
        for i in range(41):
            d = date(2026, 12, 15) + timedelta(days=i)
            for n in set(OFERTA) - set(BILLETES):
                falta = (n == "13946" and d in {date(2026, 12, 24), date(2026, 12, 31)}) or (
                    n == "13951" and d in {date(2026, 12, 25), date(2027, 1, 1)}
                )
                self.assertEqual(fechas[d, n], int(not falta), (d, n))

    def test_sin_respaldo_en_la_misma_fecha_se_revisa(self):
        dia = date(2026, 12, 18)
        pares = {
            t.number: replace(t, dates=frozenset({dia})) for t in self.trenes if dia in t.dates
        }
        for venta, tren in BILLETES.items():
            otro = pares[venta]
            real = pares[tren]
            guadix = next(p for p in otro.calls if p.stop == "56200")
            for distinto in [
                replace(otro, dates=frozenset({dia + timedelta(days=1)})),
                replace(otro, calls=tuple(p for p in otro.calls if p != guadix)),
                replace(
                    otro,
                    calls=tuple(
                        p if p != guadix else replace(p, arrival=p.arrival + 60) for p in otro.calls
                    ),
                ),
                replace(
                    otro,
                    calls=tuple(
                        p if p != guadix else replace(p, boarding=not p.boarding)
                        for p in otro.calls
                    ),
                ),
            ]:
                with self.assertRaises(ValueError):
                    list(contrastar([distinto, real], Counter()))
