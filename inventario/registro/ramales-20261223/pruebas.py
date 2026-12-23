"""Reproduce el cruce del 22 y comprueba la identificación de los mensajes."""

import csv
import unittest
from datetime import date
from pathlib import Path

from cruce import cargar, contrastar, identificar, servicios

DIA = date(2026, 12, 22)
CONSULTA = "2026-12-23"
BASE = Path(__file__).parent


class Pasos(unittest.TestCase):
    def test_ocho_pasos_de_seis_trenes_el_martes(self):
        actual = contrastar(Path.cwd(), BASE, DIA, CONSULTA, "20261222", 8)
        with (BASE / "cruce.tsv").open(encoding="utf-8") as f:
            tabla = list(csv.reader(f, delimiter="\t"))
        self.assertEqual(tabla[0][-2:], ["identificador_del_22", "identificador_del_19"])
        self.assertEqual([list(map(str, fila)) for fila in actual], tabla[1:])
        self.assertEqual(len({t[1] for t in actual}), 6)
        self.assertEqual(sum(fila[5] for fila in actual), 44)
        self.assertEqual(
            [fila[1] for fila in actual if fila[2] == "variante-olloniego"],
            ["04060", "04110"],
        )
        self.assertEqual(
            [fila[1] for fila in actual if fila[2] == "villallana-ujo"],
            ["04060", "04080", "04110", "04140", "04170", "04190"],
        )

    def test_no_se_usan_viajes_del_19_como_identificadores_del_22(self):
        puntos = cargar(BASE, DIA, CONSULTA)
        antiguos = servicios(Path("originales/google_transit_av_ld_md_2026-12-19.zip"), DIA)
        (hora, numero), _ = next(
            (k, r) for k, r in puntos.items() if k[1] == "04060" and r[0]["stop_id"] == "15100"
        )
        with self.assertRaisesRegex(ValueError, "viaje"):
            identificar([(hora,)], puntos, antiguos[numero], numero, "15100")

    def test_una_fecha_distinta_no_acredita_el_paso(self):
        with self.assertRaisesRegex(ValueError, "consulta"):
            cargar(BASE, DIA, "2026-12-22")


if __name__ == "__main__":
    unittest.main()
