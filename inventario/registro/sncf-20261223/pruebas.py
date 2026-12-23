"""Casos de control de las fuentes de Portbou en la jornada del 23 de diciembre."""

import gzip
import json
from copy import deepcopy
from unittest import TestCase, main

from evolucion import BASE, estado, numero
from lio import directo
from supresion import comprobar


class Contraste(TestCase):
    @classmethod
    def setUpClass(cls):
        with gzip.open(BASE / "dia.json.gz") as f:
            cls.datos = json.load(f)

    def test_sin_ambas_fuentes_no_se_acredita_la_supresion(self):
        for h in ["0800", "0835"]:
            with self.subTest(h=h), self.assertRaises(ValueError):
                comprobar({h: self.datos[h]})
        actual = comprobar(self.datos)
        self.assertIn("0837", actual["avisos_coincidentes"])
        self.assertEqual(actual["otras_fechas_86983"], 109)

    def test_otra_fecha_u_otro_destino_no_bastan(self):
        for k, v in [("fecha", "20261224"), ("referencia", "OCESN86983F"), ("estado", "SCHEDULED")]:
            copia = deepcopy(self.datos["0837"])
            self.assertEqual(len(copia["trenes"]["trenes"]), 1)
            copia["trenes"]["trenes"][0][k] = v
            with self.subTest(k=k), self.assertRaises(AssertionError):
                comprobar({"0837": copia})

    def test_una_parada_registrada_no_da_hora_real(self):
        (tren,) = [t for t in self.datos["0842"]["SIRI"]["trenes"] if numero("SIRI", t) == "86967"]
        self.assertEqual(tren["paradas"][-2]["tipo"], "RecordedCall")
        self.assertNotIn("ActualArrivalTime", tren["paradas"][-2])
        self.assertIn("EstimatedCall sin hora real", estado("SIRI", tren))

    def test_no_se_convierte_la_ultima_llamada_en_llegada_observada(self):
        for consulta, tipo in [("0845", "EstimatedCall"), ("0846", "RecordedCall")]:
            (tren,) = [
                v for v in self.datos[consulta]["SIRI"]["trenes"] if numero("SIRI", v) == "86967"
            ]
            escala = tren["paradas"][-1]
            self.assertEqual(escala["punto"][-8:], "87785956")
            self.assertNotIn("ActualArrivalTime", escala)
            self.assertIn(tipo + " sin hora real", estado("SIRI", tren))

    def test_registrar_la_parada_no_revoca_su_anulacion(self):
        for consulta, tipo in [("0945", "EstimatedCall"), ("0946", "RecordedCall")]:
            (tren,) = [
                v for v in self.datos[consulta]["SIRI"]["trenes"] if numero("SIRI", v) == "86969"
            ]
            self.assertEqual(len(tren["paradas"]), 22)
            self.assertEqual(
                [p["anulada"] == "true" for p in tren["paradas"]], [False] * 10 + [True] * 12
            )
            portbou = tren["paradas"][-1]
            self.assertEqual(portbou["punto"], "87785956")
            self.assertEqual(portbou["tipo"], tipo)
            self.assertNotIn("ActualArrivalTime", portbou)
            self.assertIn("parada anulada", estado("SIRI", tren))

    def test_solo_se_recoge_la_parte_ferroviaria_identificada(self):
        self.assertEqual(
            directo("Départ : 08:00 Autocar : 458867 Train liO : TER Arrivée : 11:44"), []
        )
        self.assertEqual(
            directo(
                "Départ : 08:27 Arrivée : 09:18 Départ : 08:40 Train liO : TER Arrivée : 08:44"
            ),
            [("08:40", "08:44")],
        )


if __name__ == "__main__":
    main()
