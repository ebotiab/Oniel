"""Casos de control de los recorridos con dos identificadores del mismo tren."""

import sys
import unittest
from pathlib import Path

from cruce import BASE, cargar, consecutivas, identificar, servicios


class Correspondencias(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.l = servicios(
            Path(sys.argv[1])
            / "registro/renfe-20261221-0203/originales/google_transit_av_ld_md_2026-12-21.zip"
        )
        cls.pos = cargar(BASE)

    def test_las_dos_partes_comparten_la_cola(self):
        self.assertEqual(
            consecutivas(self.l["04190"]),
            [
                "15410",
                "15211",
                "15203",
                "15122",
                "15100",
                "14100",
                "10600",
                "08004",
                "17000",
            ],
        )

    def test_rechaza_minutos_distintos(self):
        t = {k: list(r) for k, r in self.l["04190"].items()}
        ultimo = list(t)[-1]
        parada = t[ultimo][-1]
        t[ultimo][-1] = (*parada[:2], "22:26:00", *parada[3:])
        with self.assertRaises(ValueError):
            consecutivas(t)

    def test_una_rama_ausente_no_acredita_el_paso(self):
        (hora, n), filas = next(
            (k, r) for k, r in self.pos.items() if k[1] == "04190" and len(r) > 1
        )
        destino = next(r["stop_id"] for r in filas if r["stop_id"])
        self.assertEqual(identificar([(hora,)], self.pos, self.l[n], n, destino), 1)
        with self.assertRaises(ValueError):
            identificar([(hora,)], {(hora, n): filas[:1]}, self.l[n], n, destino)

    def test_dos_informes_iguales_no_son_dos_posiciones(self):
        (hora, n), filas = next(
            (k, r) for k, r in self.pos.items() if k[1] == "04080" and r[0]["stop_id"]
        )
        with self.assertRaises(ValueError):
            identificar([(hora,), (hora,)], self.pos, self.l[n], n, filas[0]["stop_id"])

    def test_un_destino_distinto_descarta_el_punto(self):
        (hora, n), _ = next((k, r) for k, r in self.pos.items() if k[1] == "04140")
        with self.assertRaises(ValueError):
            identificar([(hora,)], self.pos, self.l[n], n, "otra")


if __name__ == "__main__":
    unittest.main(argv=[sys.argv[0]])
