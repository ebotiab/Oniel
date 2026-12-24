"""El cuadro ordinario elige entre las dos ofertas de la R11 y nunca aporta horas propias."""

import unittest
from collections import Counter
from datetime import date

import cuadro_r11
from horarios import Call, Train, seconds


def tren(numero, fuente, paradas, dias):
    """Paradas como «código llegada salida». Las del nacional limitan los extremos."""
    calls = []
    for i, texto in enumerate(paradas):
        stop, *horas = texto.split()
        llegada, salida = (seconds(f"{h}:00") for h in (horas[0], horas[-1]))
        nacional = fuente == "renfe"
        calls.append(
            Call(
                stop,
                llegada,
                salida,
                not nacional or i < len(paradas) - 1,
                not nacional or i > 0,
            )
        )
    return Train(fuente, numero, numero, "R11", "", tuple(calls), frozenset(dias))


LUNES = date(2026, 12, 28)
FIGUERES = ("79309 15:46", "79300 16:28 16:29", "71801 18:05")


class Cuadro(unittest.TestCase):
    def setUp(self):
        original = cuadro_r11.cuadro
        self.addCleanup(setattr, cuadro_r11, "cuadro", original)
        self.filas = {("laborables", "15868"): ("15:46", "16:29", "18:05")}
        cuadro_r11.cuadro = lambda: self.filas

    def aplicar(self, nacional, regional):
        issues = Counter()
        salida, decididos = cuadro_r11.aplicar(nacional, regional, issues)
        return salida, decididos

    def test_toma_las_horas_del_regional_y_los_permisos_del_nacional(self):
        otro = date(2026, 12, 29)
        nacional = tren(
            "15868",
            "renfe",
            ("79309 15:15", "79300 15:58", "71801 17:35"),
            {LUNES, otro},
        )
        # El regional solo alcanza el lunes. El martes lo respalda el mismo cuadro.
        regional = tren("15868", "rodalies", FIGUERES, {LUNES})
        (t,), decididos = self.aplicar([nacional], [regional])
        self.assertEqual(decididos, {(LUNES, "15868"), (otro, "15868")})
        self.assertEqual(t.dates, {LUNES, otro})
        self.assertEqual([c.departure for c in t.calls], [c.departure for c in regional.calls])
        self.assertEqual(
            [(c.boarding, c.alighting) for c in t.calls],
            [(True, False), (True, True), (False, True)],
        )

    def test_sin_acuerdo_con_el_cuadro_no_decide(self):
        self.filas["laborables", "15868"] = ("15:47", "16:29", "18:05")
        nacional = tren("15868", "renfe", ("79309 15:15", "79300 15:58", "71801 17:35"), {LUNES})
        regional = tren("15868", "rodalies", FIGUERES, {LUNES})
        salida, decididos = self.aplicar([nacional], [regional])
        self.assertEqual(salida, [nacional])
        self.assertFalse(decididos)

    def test_no_decide_si_el_regional_termina_en_portbou(self):
        self.filas = {("laborables", "15918"): ("17:47", "17:52", "18:04")}
        nacional = tren(
            "15918", "renfe", ("79314 17:47", "79315 17:51 17:52", "79316 18:04"), {LUNES}
        )
        corto = tren("15918", "rodalies", ("79314 17:47", "79315 17:52"), {LUNES})
        _, decididos = self.aplicar([nacional], [corto])
        self.assertFalse(decididos)

    def test_a_cerbere_llega_antes_de_la_salida_de_vuelta(self):
        self.filas = {("laborables", "15918"): ("17:47", "17:52", "18:04")}
        nacional = tren(
            "15918", "renfe", ("79314 17:47", "79315 17:51 17:52", "79316 18:04"), {LUNES}
        )
        entero = tren(
            "15918",
            "rodalies",
            ("79314 17:47", "79315 17:51 17:52", "79316 17:56 18:04", "79315 18:08"),
            {LUNES},
        )
        (t,), decididos = self.aplicar([nacional], [entero])
        self.assertTrue(decididos)
        self.assertEqual((t.calls[-1].stop, t.calls[-1].arrival), ("79316", seconds("17:56:00")))


if __name__ == "__main__":
    unittest.main()
