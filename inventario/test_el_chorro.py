"""Comprobaciones de El Chorro independientes de los servicios que conoce el visor."""

import json
import unittest
from collections import Counter
from dataclasses import replace
from datetime import date

from datos_prueba import horarios_de_prueba
from el_chorro import C2, PARCIALES, VIA, contrastar
from horarios import ROOT, combine
from programa import commuter


class ElChorro(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        raw, _, issues = dict(horarios_de_prueba())["renfe"]
        cls.trenes = combine(raw, issues)

    def test_las_dos_prolongaciones_de_la_c2_en_cada_sentido(self):
        prueba = json.loads((ROOT / "criterios/c2-malaga-20261218.json").read_bytes())
        self.assertEqual({r["oferta"]: r["viaje_c2"] for r in prueba["contraste"]}, C2)
        self.assertEqual({r["dias"] for r in prueba["contraste"]}, {24})
        ediciones = [*prueba["ediciones_anteriores"], prueba]
        for dia, ficha in enumerate(ediciones, 16):
            self.assertEqual({f["dias"] for f in ficha["contraste"]}, {42 - dia})
            self.assertEqual({f["primero"] for f in ficha["contraste"]}, {f"2026-12-{dia}"})
            self.assertEqual({f["ultimo"] for f in ficha["contraste"]}, {"2027-01-10"})
            self.assertEqual({f["oferta"]: f["viaje_c2"] for f in ficha["contraste"]}, C2)
        for n in C2:
            servicios = [t for t in self.trenes if t.number == n]
            self.assertEqual({t.label for t in servicios}, {"Intercity"})
            self.assertEqual(
                {t.sequence for t in servicios}, {VIA if n.endswith("03") else VIA[::-1]}
            )
            self.assertEqual(len({t.calls for t in servicios}), 1)
            dias = set().union(*(t.dates for t in servicios))
            self.assertEqual(
                (min(dias), max(dias), len(dias)), (date(2026, 12, 16), date(2027, 1, 10), 26)
            )
            self.assertEqual(commuter(n, servicios[0].sequence), "C2 de Málaga")
        self.assertIsNone(commuter("13903", VIA))
        self.assertIsNone(commuter("10303", ("51003", "54413")))

    def test_nueve_billetes_que_no_suman_tren(self):
        cuenta = Counter()
        trenes = contrastar(self.trenes, cuenta)
        self.assertFalse(set(PARCIALES) & {t.number for t in trenes})
        self.assertEqual(sum(v for k, v in cuenta.items() if k.startswith("billete")), 309)
        self.assertEqual(
            cuenta["oferta anterior al corte sin regional de respaldo en El Chorro"], 2
        )
        self.assertEqual(
            {n for n in PARCIALES.values() if any(t.number == n for t in trenes)},
            set(PARCIALES.values()),
        )
        self.assertEqual(
            len(
                {
                    t.number
                    for t in trenes
                    if t.number.startswith("139")
                    and "54400" in t.sequence
                    and "54413" in t.sequence
                }
            ),
            12,
        )

    def test_un_cambio_en_el_regional_se_investiga(self):
        billete = next(t for t in self.trenes if t.number == "38902")
        primero = billete.calls[0]
        falso = replace(
            billete, calls=(replace(primero, departure=primero.departure + 60), *billete.calls[1:])
        )
        for variante in (falso, replace(billete, dates=frozenset({date(2010, 1, 1)}))):
            with self.assertRaisesRegex(ValueError, "38902"):
                contrastar([*self.trenes, variante], Counter())
        c2 = next(t for t in self.trenes if t.number == "10303")
        with self.assertRaisesRegex(ValueError, "10303"):
            contrastar([replace(c2, calls=c2.calls[1:])], Counter())
