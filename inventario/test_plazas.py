"""Una coincidencia horaria es un candidato. La fuente del servicio decide si hay un solo tren."""

from dataclasses import replace
from datetime import timedelta
from unittest import TestCase

from horarios import Call, Train
from plazas import CORTE, solapes


class Coincidencias(TestCase):
    def setUp(self):
        calls = tuple(Call(s, i * 100, i * 100 + 10, True, True) for i, s in enumerate("ABCDE"))
        self.tren = Train(
            "renfe",
            "x",
            "04",
            "Intercity",
            "ruta",
            calls,
            frozenset({CORTE, CORTE + timedelta(days=1)}),
        )
        self.otro = Train(
            "renfe",
            "y",
            "37",
            "Regional",
            "tramo",
            (
                replace(calls[1], arrival=calls[1].departure),
                replace(calls[2], alighting=False),
                replace(calls[3], departure=calls[3].arrival),
            ),
            frozenset({CORTE}),
        )

    def test_horas_utiles_segun_cada_oferta(self):
        for par in ([self.tren, self.otro], [self.otro, self.tren]):
            self.assertEqual(
                solapes(par, CORTE), {("37", "Regional", "04", "Intercity", "B", "D", 3): {CORTE}}
            )
            self.assertFalse(solapes(par, CORTE + timedelta(days=1)))

    def test_no_basta_coincidir_entre_las_cabeceras(self):
        a, b, c = self.otro.calls
        for calls in [
            (a, c),
            (c, b, a),
            (a, replace(b, arrival=201), c),
            (a, replace(b, departure=211), c),
        ]:
            self.assertFalse(solapes([self.tren, replace(self.otro, calls=calls)], CORTE))
        self.assertFalse(solapes([self.tren, replace(self.otro, number="04")], CORTE))
        self.assertFalse(
            solapes(
                [self.tren, replace(self.otro, dates=frozenset({CORTE + timedelta(days=2)}))], CORTE
            )
        )
