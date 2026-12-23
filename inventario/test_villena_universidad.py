"""El 15 de diciembre se conserva la oferta de Villena que circuló."""

from collections import Counter
from datetime import date
from unittest import TestCase

from horarios import Call, Train, combine


def oferta(viaje, salida, alicante, dia):
    paradas = (("60902", salida), (alicante, salida + 2500), ("60911", salida + 3000))
    llamadas = tuple(Call(p, t, t, True, True) for p, t in paradas)
    return Train("renfe", viaje, "14123", "Regional", "r", llamadas, frozenset({dia}))


class Villena(TestCase):
    def test_solo_se_retira_la_oferta_que_no_circulo_ese_dia(self):
        for dia, esperadas in (
            (date(2026, 12, 15), {"60914"}),
            (date(2026, 12, 16), {"60913", "60914"}),
        ):
            trenes = combine(
                [oferta("a", 30120, "60914", dia), oferta("b", 28740, "60913", dia)], Counter()
            )
            self.assertEqual({t.sequence[1] for t in trenes}, esperadas)
