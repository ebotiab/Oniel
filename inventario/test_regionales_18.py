"""Aportaciones del sábado 16 de enero y solape entre las ediciones de diciembre."""

import json
from collections import Counter
from datetime import date
from unittest import TestCase

from ediciones_renfe import compare, expand
from horarios import ROOT, read_trains, relevo


class RegionalesEnero(TestCase):
    def test_el_ultimo_sabado_es_la_unica_ampliacion(self):
        sources = json.loads((ROOT / "fuentes.json").read_text())
        old, new = (
            read_trains("rodalies", ROOT / sources[key]["archivo"])
            for key in ("rodalies-20261217", "rodalies-20261218")
        )
        start, end = date(2026, 12, 18), date(2027, 1, 16)
        self.assertEqual(old[2], new[2])
        self.assertEqual(
            new[2], {"rodalies 18059 R16 con 0 paradas": 30, "rodalies 18050 R16 con 1 paradas": 30}
        )
        difference = compare(expand(old[0]), expand(new[0]), start)
        self.assertEqual(difference["por_fecha"], {"2027-01-16": {"alta": 117}})
        self.assertEqual(difference["anteriores_al_corte"], {"baja": 147})
        trains = relevo(old[0], new[0], start)
        self.assertEqual(max(d for t in trains for d in t.dates), end)
        self.assertEqual(
            Counter(t.label for t in trains if end in t.dates),
            {"R11": 32, "R13": 18, "R14": 4, "R15": 33, "R16": 24, "R17": 6},
        )
        for n in range(33500, 33510):
            dates = [d for t in trains if t.number == str(n) for d in t.dates]
            self.assertCountEqual(
                dates,
                [date(2026, 12, i) for i in range(17, 32) if i != 24] + [date(2027, 1, 15), end],
            )
