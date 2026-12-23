"""Extremo de la línea 100 en Irún y límites de la comprobación por posiciones."""

import unittest
from datetime import datetime, timedelta

from contraste_horario import checked_irun_train, expand
from irun import TRAMOS, recorrido, verificar


def muestra():
    return [
        (datetime(2026, 12, 16, 20, 30) + timedelta(minutes=i * 5), k, x)
        for i, (k, x) in enumerate(
            [(k, 100) for k in TRAMOS] + [(TRAMOS[-1], 4300), (TRAMOS[-1], 9200)]
        )
    ]


class Irun(unittest.TestCase):
    def test_solo_las_emisiones_con_cinco_secciones_en_orden(self):
        recibidas = {(dia.day, num) for dia, num in verificar()}
        self.assertEqual(
            recibidas,
            {
                (16, "00530"),
                (17, "00530"),
                (16, "00533"),
                (18, "00533"),
                (19, "00533"),
                (20, "00533"),
            },
        )

    def test_una_parada_aislada_y_el_retroceso_no_bastan(self):
        puntos = muestra()
        self.assertTrue(recorrido(puntos, "00530"))
        self.assertFalse(recorrido(puntos, "00533"))
        self.assertFalse(recorrido(puntos[:-1], "00530"))
        self.assertFalse(recorrido(puntos[1:], "00530"))
        self.assertFalse(recorrido(puntos + [(puntos[-1][0], TRAMOS[1], 520)], "00530"))

    def test_no_extender_la_comprobacion_a_otra_oferta_o_vigencia(self):
        patron = {
            "observaciones": ["contrastar el extremo de Irún con el aviso de septiembre"],
            "operador": "renfe",
            "ámbito": "AV",
            "servicios": ["Intercity"],
            "calendario": {"00533": "2026-12-16/2027-01-24"},
            "paradas": ["11511", "71801"],
        }
        fechas = expand("2026-12-16/2027-01-24")
        self.assertFalse(
            checked_irun_train(patron, fechas, {"vitoria-irun:san-sebastian-donostia:pasaia"})
        )
        self.assertFalse(
            checked_irun_train(patron, fechas | {"2026-12-15"}, {"vitoria-irun:lezo-renteria:irun"})
        )
        self.assertFalse(
            checked_irun_train(
                patron | {"calendario": {"00534": "2026-12-16/2027-01-24"}},
                fechas,
                {"vitoria-irun:lezo-renteria:irun"},
            )
        )
