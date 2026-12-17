"""Revisión independiente de los fragmentos de Rodalies en el sur de Cataluña."""

import unittest
from collections import Counter
from dataclasses import replace
from datetime import date

from horarios import Call, Train
from valls import fragmento, hora_ferroviaria, recorrido_en_tren, segundos, separar


def llamada(codigo, llegada, salida):
    return Call(codigo, segundos(llegada), segundos(salida), True, True)


def viaje():
    return Train(
        "renfe",
        "oferta",
        "15041",
        "Regional",
        "tren",
        (
            llamada("79400", "06:18", "06:18"),
            llamada("71600", "08:10", "08:15"),
            llamada("72101", "08:23", "08:23"),
            llamada("73100", "08:57", "09:00"),
            llamada("78400", "10:56", "10:56"),
        ),
        frozenset({date(2026, 12, 18)}),
    )


class Transbordos(unittest.TestCase):
    def test_se_descartan_las_dos_horas_del_autobus(self):
        t = viaje()
        huella = [(c.stop, c.arrival, c.departure, True, True) for c in t.calls[1:-1]]
        hora_ferroviaria(t, huella)
        self.assertEqual(huella[0], ("71600", 29760, 29760, True, False))
        self.assertEqual(huella[-1], ("73100", 32220, 32220, False, True))

    def test_un_minuto_en_otra_parada_no_vale(self):
        t = viaje()
        parte = (llamada("71600", "08:16", "08:16"), *t.calls[2:4])
        r = replace(t, source="rodalies", calls=parte)
        fragmento(t, r)
        for i in (0, 1):
            otros = list(parte)
            otros[i] = replace(otros[i], departure=otros[i].departure + 60)
            with self.assertRaises(ValueError):
                fragmento(t, replace(r, calls=tuple(otros)))
        with self.assertRaises(ValueError):
            fragmento(t, replace(r, calls=(parte[0], parte[2])))

    def test_pasado_el_plan_sant_vicenc_no_es_terminal(self):
        t = replace(viaje(), dates=frozenset({date(2026, 12, 22)}))
        huella = [(c.stop, c.arrival, c.departure, True, True) for c in t.calls[:-1]]
        hora_ferroviaria(t, huella)
        self.assertEqual(huella[1], ("71600", 29400, 29700, True, True))
        self.assertEqual(huella[-1], ("73100", 32220, 32220, False, True))

    def test_torredembarra_conserva_llegada_y_salida(self):
        t = replace(
            viaje(),
            number="35569",
            calls=(
                llamada("71600", "23:19", "23:19"),
                llamada("71503", "23:28", "23:28"),
                llamada("71502", "23:32", "23:32"),
            ),
        )
        huella = [(c.stop, c.arrival, c.departure, True, True) for c in t.calls]
        hora_ferroviaria(t, huella)
        self.assertEqual(huella[1], ("71503", 84480, 84540, True, True))
        with self.assertRaises(ValueError):
            hora_ferroviaria(t, huella)

    def test_el_tren_se_detiene_en_ambos_transbordos(self):
        t = viaje()
        c = t.calls
        t = replace(
            t,
            calls=(
                c[0],
                llamada("71802", "06:30", "06:30"),
                llamada("71801", "06:40", "06:40"),
                *c[1:4],
                llamada("73003", "09:59", "10:20"),
                c[-1],
            ),
        )
        registro = Counter()
        r = recorrido_en_tren(t, registro)
        self.assertEqual(r.sequence, ("71600", "72101", "73100"))
        self.assertEqual(r.calls[0], Call("71600", 29760, 29760, True, False))
        self.assertEqual(r.calls[-1], Call("73100", 32220, 32220, False, True))
        self.assertEqual(sum(registro.values()), 2)
        with self.assertRaises(ValueError):
            recorrido_en_tren(replace(t, calls=t.calls[:1] + t.calls[2:]), registro)

    def test_una_lanzadera_solo_se_cuenta_una_vez(self):
        t = viaje()
        r = replace(
            t,
            source="rodalies",
            number="33500",
            label="R13",
            calls=(llamada("73003", "10:20", "10:20"), t.calls[-1]),
        )
        self.assertEqual(separar([r], [t], Counter(), set()), [r])
        with self.assertRaises(ValueError):
            separar([r], [replace(r, source="renfe")], Counter(), set())
        with self.assertRaises(ValueError):
            separar([replace(r, label="R15")], [t], Counter(), set())

    def test_un_alias_exige_la_misma_hora_y_paradas(self):
        t = viaje()
        nacional = replace(t, number="15042", calls=(t.calls[2], t.calls[3]))
        alias = replace(nacional, source="rodalies", number="30542", label="R13")
        self.assertEqual(separar([alias], [nacional], Counter(), set()), [])
        with self.assertRaises(ValueError):
            separar([replace(alias, number="30543")], [nacional], Counter(), set())
