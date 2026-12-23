"""Casos de control de las fuentes de Portbou en la jornada del 23 de diciembre."""

import gzip
import json
from copy import deepcopy
from datetime import datetime
from unittest import TestCase, main

from evolucion import BASE, estado, numero
from lio import coincide, directo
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

    def test_portbou_es_origen_del_86964(self):
        (tren,) = [t for t in self.datos["1001"]["SIRI"]["trenes"] if numero("SIRI", t) == "86964"]
        self.assertEqual(estado("SIRI", tren)[-4:], ("—", "—", "10:03", "—"))
        con_hora = deepcopy(tren)
        con_hora["paradas"][0]["ActualDepartureTime"] = "2026-12-23T10:03:12+01:00"
        self.assertEqual(estado("SIRI", con_hora)[-4:], ("—", "—", "10:03", "10:03:12"))
        self.assertIn("hora real de salida comunicada", estado("SIRI", con_hora))

    def test_comparacion_por_sentido_y_hora(self):
        hora = datetime.fromisoformat("2026-12-23T10:01:15+01:00")
        fila = {
            "fuente": "SIRI",
            "consulta": "1000",
            "respuesta": "09:59:28",
            "tren": "86964",
            "Portbou": "EstimatedCall sin hora real",
            "salida indicada": "10:03",
            "llegada indicada": "—",
        }

        def cotejar(sentido):
            return coincide([fila], {"1000", "1001"}, hora, "10:03", "SIRI", sentido)

        self.assertIn("86964", cotejar("salida"))
        self.assertNotIn("86964", cotejar("llegada"))
        fila["respuesta"] = "10:01:16"
        self.assertNotIn("86964", cotejar("salida"))

    def test_la_salida_registrada_no_tiene_hora_observada(self):
        (tren,) = [t for t in self.datos["1005"]["SIRI"]["trenes"] if numero("SIRI", t) == "86964"]
        self.assertEqual(tren["paradas"][0]["tipo"], "RecordedCall")
        self.assertEqual(estado("SIRI", tren)[-4:], ("—", "—", "10:03", "—"))
        self.assertIn("RecordedCall sin hora real", estado("SIRI", tren))

    def test_el_buscador_no_identifica_autocar_como_tren(self):
        self.assertEqual(
            directo(
                "Départ : 10:03 Train liO : TER Arrivée : 11:00 "
                "Départ : 10:03 Train liO : TER Autocar : 458864 Arrivée : 12:11"
            ),
            [("10:03", "11:00")],
        )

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
