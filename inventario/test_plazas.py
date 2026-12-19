"""Una coincidencia horaria es un candidato. La fuente del servicio decide si hay un solo tren."""

from dataclasses import replace
from datetime import timedelta
from unittest import TestCase

from horarios import Call, Train
from plazas import CORTE, DOCUMENTADAS, EXTREMADURA, informe, solapes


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


class BilletesComprobados(TestCase):
    def test_solo_las_ocho_parejas_previstas_sumadas_a_pajares(self):
        pares = {}
        dias = {}
        for (c, n), (a, b, d) in DOCUMENTADAS.items():
            fechas = {CORTE + timedelta(days=i) for i in range(d)}
            producto = "AVLO" if c in ("37121", "37190") else "Intercity"
            pares[c, "Regional", n, producto, a, b, 2] = fechas
            dias[c] = dias[n] = fechas
        pares["17999", "Regional", "00999", "Intercity", "35400", "37606", 2] = {CORTE}
        filas = list(informe(pares, dias))
        self.assertEqual(sum(f[8] for f in filas if f[9] == "plazas documentadas #604"), 188)
        self.assertEqual(sum(f[8] for f in filas if f[9] == "plazas documentadas #594"), 72)
        self.assertEqual([f[0] for f in filas if f[9] == "revisar"], ["17999"])
        self.assertEqual(len(EXTREMADURA), 8)
        dias["37392"] = dias["37392"] - {CORTE}
        with self.assertRaisesRegex(ValueError, "Faltan billetes"):
            list(informe(pares, dias))

    def test_no_basta_el_numero_si_cambia_el_producto_o_el_recorrido(self):
        for p, a, b in [
            ("AVLO", "35400", "37606"),
            ("Intercity", "37500", "37606"),
            ("Intercity", "37606", "35400"),
        ]:
            with self.assertRaisesRegex(ValueError, "Ha cambiado"):
                list(informe({("37392", "Regional", "00192", p, a, b, 3): {CORTE}}, {}))
