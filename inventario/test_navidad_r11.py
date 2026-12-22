import unittest
from collections import Counter
from dataclasses import replace
from datetime import date

from horarios import combine, inputs
from navidad_r11 import NAVIDAD, VIGILIA, locales_r11, navidad_r11
from r16 import por_fecha


class NavidadR11(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fuentes = dict(inputs())
        cls.nacionales = combine(fuentes["renfe"][0], Counter())
        cls.locales = fuentes["rodalies"][0]
        cls.c = Counter()
        cls.propuestos = list(navidad_r11(cls.nacionales, cls.locales, cls.c))
        cls.salida = por_fecha(
            t
            for t in cls.propuestos
            if t.number in {"15770", "15738", "15850", "15862", "15866", "15868"}
        )

    def test_solo_dos_bajas(self):
        for numero in ("15738", "15850"):
            self.assertNotIn((NAVIDAD, numero), self.salida)
            self.assertIn((VIGILIA, numero), self.salida)
            self.assertIn((date(2026, 12, 26), numero), self.salida)
        self.assertEqual(self.c["R11, retirado expresamente en Navidad"], 2)

    def test_contraste_antes_y_despues(self):
        self.assertEqual(self.c["R11, horario del cuadro y del GTFS regional"], 46)
        for dia, origen in [(21, "79309"), (22, "79300"), (24, "79309"), (28, "79300")]:
            t = self.salida[date(2026, 12, dia), "15770"]
            self.assertEqual(t.sequence[0], origen)
            self.assertFalse(t.calls[0].alighting)
        self.assertEqual(self.salida[date(2027, 1, 6), "15862"].calls[0].departure, 45300)
        self.assertEqual(self.salida[date(2027, 1, 7), "15862"].calls[0].departure, 43500)
        self.assertEqual(self.salida[NAVIDAD, "15868"].sequence[0], "79315")
        self.assertEqual(self.c["R11, Nochebuena con distinto horario impreso"], 4)

    def test_no_se_ignora_una_hora_discrepante(self):
        a = self.salida[date(2026, 12, 22), "15866"]
        replica = replace(
            a,
            source="rodalies",
            label="R11",
            calls=tuple(replace(x, boarding=True, alighting=True) for x in a.calls),
        )
        self.assertEqual(list(locales_r11([replica], [a], Counter())), [])
        distinta = replace(
            replica, calls=(replace(replica.calls[0], departure=52560), *replica.calls[1:])
        )
        self.assertEqual(list(locales_r11([distinta], [a], Counter())), [distinta])
        with self.assertRaisesRegex(ValueError, "permisos"):
            list(locales_r11([replace(replica, calls=a.calls)], [a], Counter()))

    def test_un_cambio_en_la_fuente_exige_revision(self):
        otros = []
        for t in self.locales:
            if t.number == "15850" and NAVIDAD in t.dates:
                t = replace(t, calls=(replace(t.calls[0], departure=24000), *t.calls[1:]))
            otros.append(t)
        with self.assertRaisesRegex(ValueError, "15850"):
            list(navidad_r11(self.nacionales, otros, Counter()))
