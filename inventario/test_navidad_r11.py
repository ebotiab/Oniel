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
        self.assertEqual(self.c["R11, horario del cuadro y del GTFS regional"], 50)
        for dia, origen in [(21, "79309"), (22, "79300"), (24, "79300"), (28, "79300")]:
            t = self.salida[date(2026, 12, dia), "15770"]
            self.assertEqual(t.sequence[0], origen)
            self.assertFalse(t.calls[0].alighting)
        self.assertEqual(self.salida[date(2027, 1, 6), "15862"].calls[0].departure, 45300)
        self.assertEqual(self.salida[date(2027, 1, 7), "15862"].calls[0].departure, 45300)
        self.assertEqual(self.salida[NAVIDAD, "15868"].sequence[0], "79315")
        self.assertEqual(
            self.c["R11, el 15738 falta el 24 en el regional y el 25 en el cuadro de Navidad"], 1
        )
        horarios = {"15770": 22440, "15862": 45300, "15866": 52500, "15868": 56760}
        for n, hora in horarios.items():
            self.assertEqual(self.salida[VIGILIA, n].calls[0].departure, hora)
            regional = next(t for t in self.locales if t.number == n and VIGILIA in t.dates)
            self.assertEqual(regional.calls[0].departure, hora)

    def test_15862_actualizado_no_circula_dos_veces_el_24(self):
        for dia in (VIGILIA, date(2027, 1, 24)):
            t = self.salida[dia, "15862"]
            self.assertEqual((t.calls[0].departure, t.calls[-1].arrival), (45300, 54600))
            self.assertEqual(len(t.calls), 27)
        self.assertEqual(self.salida[date(2026, 12, 21), "15862"].calls[0].departure, 43500)
        c = Counter()
        regionales = [t for t in self.locales if t.number == "15862" and t.label == "R11"]
        resto = list(locales_r11(regionales, self.propuestos, c))
        self.assertTrue(all(VIGILIA not in t.dates for t in resto))
        self.assertEqual(
            c["R11, oferta simultánea con permisos expresos en el nacional"],
            sum(len(t.dates) for t in regionales) - sum(len(t.dates) for t in resto),
        )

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
            if t.number == "15850" and VIGILIA in t.dates:
                t = replace(t, calls=(replace(t.calls[0], departure=24000), *t.calls[1:]))
            otros.append(t)
        with self.assertRaisesRegex(ValueError, "15850"):
            list(navidad_r11(self.nacionales, otros, Counter()))

        ejemplar = next(t for t in self.locales if t.number == "15850" and VIGILIA in t.dates)
        con_alta = [*self.locales, replace(ejemplar, dates={NAVIDAD})]
        with self.assertRaisesRegex(ValueError, "15850"):
            list(navidad_r11(self.nacionales, con_alta, Counter()))
