"""Relevo regional del 17 y límites de las equivalencias del plan por Vilafranca."""

import json
from collections import Counter
from dataclasses import replace
from datetime import date
from unittest import TestCase

from ediciones_renfe import compare, expand
from horarios import ROOT, Call, Train, read_trains, relevo
from programa import regional_sections
from r16 import comprobar_desvio


class RegionalesDiciembre(TestCase):
    def test_fragmentos_y_lanzaderas_del_dia_nuevo(self):
        feeds = json.loads((ROOT / "fuentes.json").read_text())
        old, new = (
            read_trains("rodalies", ROOT / feeds[key]["archivo"])
            for key in ("rodalies-20261216", "rodalies-20261217")
        )
        self.assertEqual(old[2], new[2])
        self.assertEqual(
            new[2], {"rodalies 18059 R16 con 0 paradas": 30, "rodalies 18050 R16 con 1 paradas": 30}
        )
        corte = date(2026, 12, 17)
        changes = compare(expand(old[0]), expand(new[0]), corte)
        self.assertEqual(changes["diferencias"], {"alta": 172, "cambio": 5})
        self.assertEqual(changes["por_fecha"]["2027-01-15"], {"alta": 140})
        viajes = relevo(old[0], new[0], corte)
        ultimo = date(2027, 1, 15)
        self.assertEqual(max(d for t in viajes for d in t.dates), ultimo)
        self.assertEqual(
            Counter(t.label for t in viajes if ultimo in t.dates),
            {"R11": 48, "R15": 38, "R16": 24, "R13": 18, "R14": 6, "R17": 6},
        )
        esperadas = {date(2026, 12, n) for n in range(16, 32) if n != 24} | {ultimo}
        for n in range(33500, 33510):
            dias = [d for t in viajes if t.number == str(n) for d in t.dates]
            self.assertCountEqual(dias, esperadas)

    def test_30555_solo_se_descuenta_con_un_15655_el_mismo_dia(self):
        def parada(id, minuto):
            return Call(id, minuto * 60, minuto * 60, True, True)

        a, b = parada("78200", 677), parada("78005", 698)
        dia = date(2026, 12, 19)
        corto = Train("rodalies", "a", "30555", "R15", "r", (a, b), frozenset({dia}))
        largo = replace(corto, source="renfe", number="15655", calls=(a, b, parada("z", 720)))
        self.assertEqual(list(regional_sections([corto], [largo], Counter())), [])
        for opciones in (
            [],
            [largo, largo],
            [replace(largo, dates=frozenset({date(2026, 12, 20)}))],
            [replace(largo, calls=(a, replace(b, arrival=b.arrival + 1), largo.calls[-1]))],
        ):
            with self.assertRaises(ValueError):
                list(regional_sections([corto], opciones, Counter()))

    def test_no_se_heredan_las_dos_paradas_en_disputa_ni_las_horas_de_otro_dia(self):
        def p(id, a, b):
            return Call(id, a * 60, b * 60, True, True)

        dia = date(2026, 12, 17)
        origen = p("79400", 555, 555)
        passeig = p("71802", 564, 565)
        sants = p("71801", 569, 571)
        vilanova = Call("71700", 0, 0, False, False)
        fin = p("65400", 769, 769)
        local = Train(
            "rodalies",
            "a",
            "33573",
            "R16",
            "r",
            (origen, passeig, sants, p("65403", 747, 748), p("65401", 761, 762), fin),
            frozenset({dia}),
        )
        nacional = (p("79400", 553, 553), p("71802", 563, 564), sants, vilanova, fin)
        comprobar_desvio(nacional, local, dia, {})
        for variante in (
            replace(local, calls=local.calls[:3] + local.calls[4:]),
            replace(local, calls=(p("79400", 556, 556), *local.calls[1:])),
        ):
            with self.assertRaises(ValueError):
                comprobar_desvio(nacional, variante, dia, {})
        with self.assertRaises(ValueError):
            comprobar_desvio(nacional, local, date(2026, 12, 22), {})
