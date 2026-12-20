"""La fecha, el tren y la continuidad por la 842 se cotejan por separado."""

import unittest
from collections import Counter
from datetime import date, datetime, timedelta

from conxo import ENLACE, ZONA, elegir, pasos


class Conxo(unittest.TestCase):
    def test_sentido_ramas_hora_y_margen(self):
        hora = datetime(2026, 12, 11, 14, 23, tzinfo=ZONA)
        viaje = "0451512026-12-10"

        def punto(minuto, tramo, viaje=viaje, distancia=1, margen=90):
            return hora + timedelta(minutes=minuto), tramo, distancia, margen, 600, viaje

        principio = punto(-3, "068220114")
        centro = punto(0, ENLACE)
        fin = punto(2, "068240044")
        datos = [principio, centro, fin]
        self.assertEqual(elegir(datos, "04515")[2], hora)
        self.assertIsNone(elegir(datos, "04384"))
        for filas in (
            datos[1:],
            datos[:-1],
            [principio, fin],
            [principio, punto(0, ENLACE, margen=50), fin],
            [principio, punto(0, ENLACE, distancia=6), fin],
            [principio, centro, punto(2, "068240044", "0451512026-12-09")],
            [principio, centro, punto(10, "068240044")],
            [*datos, punto(0, "068240053")],
            [*datos, punto(0, "068220116")],
        ):
            self.assertIsNone(elegir(filas, "04515"))

    def test_posiciones_de_noviembre_y_diciembre(self):
        hallados = pasos()
        self.assertEqual(Counter(n for _, n in hallados), {"04515": 23, "04384": 29})
        for n in ("04515", "04384"):
            for dia in (11, 15, 16, 17, 18, 19):
                viaje, antes, durante, despues, d, margen = hallados[date(2026, 12, dia), n]
                self.assertTrue(viaje.startswith(n))
                self.assertLess(antes, durante)
                self.assertLess(durante, despues)
                self.assertLessEqual(d, 5)
                self.assertGreater(margen, 50)
            self.assertIn((date(2026, 11, 17), n), hallados)
            self.assertNotIn((date(2026, 12, 10), n), hallados)
            self.assertNotIn((date(2026, 12, 21), n), hallados)
