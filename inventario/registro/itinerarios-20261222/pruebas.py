"""Casos de control de las coincidencias direccionales."""

import unittest
from datetime import datetime

from comprobar import ACCESOS, MADRID, cruzar, sentidos


class Recorridos(unittest.TestCase):
    def test_sentido_sin_saltos(self):
        for patron in ACCESOS.values():
            with self.subTest(patron=patron):
                self.assertEqual(list(sentidos(patron, patron)), ["ida"])
                self.assertEqual(list(sentidos(patron[::-1], patron)), ["vuelta"])
                rota = (patron[0], None, *patron[1:])
                self.assertEqual(list(sentidos(rota, patron)), [])

    def test_una_misma_respuesta_no_se_cuenta_dos_veces(self):
        fecha = datetime(2026, 12, 22, 15, 12, tzinfo=MADRID)
        tren = {"idTren": "17031", "secuencia": [{"c": s} for s in ACCESOS["Montijo"]]}
        lectura = (fecha, fecha.isoformat(), "misma", [tren, tren])
        fuentes, filas = cruzar([lectura, lectura])
        self.assertEqual(len(fuentes), 2)
        self.assertEqual(
            filas,
            [
                ("Montijo", "ida", "17031", fecha.date(), 1),
                ("consta el número", "-", "17031", fecha.date(), 1),
            ],
        )

    def test_pasar_por_huesca_no_fija_la_directa(self):
        seq = ("B7800", "B7801", "74200", "B7801", "A7400")
        self.assertEqual(list(sentidos(seq, ACCESOS["Directa de Hoya de Huesca"])), [])
        self.assertEqual(list(sentidos(seq, ACCESOS["Hoya de Huesca desde Huesca"])), ["ida"])

    def test_no_deducir_san_jeronimo_por_los_naranjos(self):
        seq = ("37805", "B5101", "B5073")
        self.assertEqual(list(sentidos(seq, ACCESOS["San Jerónimo sin Los Naranjos"])), [])
        self.assertEqual(list(sentidos(seq, ACCESOS["Los Naranjos"])), ["ida"])


if __name__ == "__main__":
    unittest.main()
