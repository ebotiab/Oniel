"""Solo se recorta la vía a Delicias si consta el paso por el cambiador."""

import unittest
from copy import deepcopy

from contraste_horario import enlaces_del_cim, reconcile, station_path
from programa import time_fingerprint
from test_contraste import read, source

ESTACIONES = ["utebo", "zaragoza-delicias", "bif-huesca"]
ACCESO = "zaragoza-castejon-logrono:zaragoza-delicias:aguja-cim-zaragoza"
ITINERARIO = [
    ("zaragoza-castejon-logrono:aguja-cim-zaragoza:utebo", False),
    ("enlace-cambiador-zaragoza:cambiador-zaragoza-delicias:aguja-cim-zaragoza", False),
    ("enlace-cambiador-zaragoza:bif-cambiador-zaragoza:cambiador-zaragoza-delicias", False),
    ("lav-madrid-barcelona:bif-cambiador-zaragoza:zaragoza-delicias", True),
    ("lav-madrid-barcelona:zaragoza-delicias:bif-huesca", True),
]
RUTA = {k for k, _ in ITINERARIO}
CELDAS = RUTA | {ACCESO}
PARTES = [
    ["022000250:0-1480", 1],
    ["022900010:0-300", 1],
    ["120600010:0-442", -1],
    ["120540020:0-1395", 1],
    ["120540030:0-4988", 1],
]


class CambiadorCIM(unittest.TestCase):
    def test_el_cambio_de_ancho_se_exige_en_los_dos_sentidos(self):
        for regreso in [False, True]:
            paradas = ESTACIONES[::-1] if regreso else ESTACIONES
            partes = [(k, -d) for k, d in reversed(PARTES)] if regreso else PARTES
            self.assertIsNone(station_path(CELDAS, paradas))
            self.assertEqual(enlaces_del_cim(CELDAS, paradas, partes), RUTA)
            self.assertIsNone(enlaces_del_cim(CELDAS, paradas[::-1], partes))

    def test_el_acceso_convencional_se_conserva(self):
        c = [PARTES[0], ["022000260:0-2335", 1], PARTES[-1]]
        directa = {ITINERARIO[0][0], ACCESO, ITINERARIO[-1][0]}
        self.assertEqual(enlaces_del_cim(directa, ESTACIONES, c), directa)
        self.assertEqual(enlaces_del_cim(CELDAS, ESTACIONES, c), CELDAS)
        self.assertEqual(enlaces_del_cim(CELDAS, ESTACIONES, PARTES + c), CELDAS)

    def test_via_ausente_traza_invertida_o_segundo_ciclo_no_se_admiten(self):
        for key in list(ITINERARIO)[:4]:
            self.assertIsNone(enlaces_del_cim(CELDAS - {key[0]}, ESTACIONES, PARTES))
        error = deepcopy(PARTES)
        error[2][1] = 1
        for cambios in [error, PARTES[1:], PARTES * 2]:
            self.assertIsNone(enlaces_del_cim(CELDAS, ESTACIONES, cambios))
        self.assertIsNone(enlaces_del_cim(CELDAS, ESTACIONES[::2], PARTES))
        self.assertIsNone(enlaces_del_cim(CELDAS | {"x:utebo:bif-huesca"}, ESTACIONES, PARTES))

    def test_el_retroceso_en_leon_y_el_cambiador_se_exigen_por_separado(self):
        ramal = {"x:origen:estadio", "x:estadio:leon", "x:estadio:utebo"}
        paradas = ["origen", "leon", *ESTACIONES]
        partes = [["acceso", 1], ["acceso", -1], *PARTES]
        for vuelta in (False, True):
            ps = paradas[::-1] if vuelta else paradas
            traza = [(s, -d) for s, d in reversed(partes)] if vuelta else partes
            conjunto = CELDAS | ramal
            self.assertEqual(enlaces_del_cim(conjunto, ps, traza), RUTA | ramal)
            sin_vuelta = [(k, d) for k, d in traza if k != "acceso"]
            self.assertIsNone(enlaces_del_cim(conjunto, ps, sin_vuelta))
            self.assertIsNone(enlaces_del_cim(conjunto, ps[::-1], traza))
            self.assertIsNone(enlaces_del_cim(conjunto | {"x:leon:utebo"}, ps, traza))

    def test_sigue_exigiendo_los_pasos_el_sentido_y_las_paradas_de_la_importacion(self):
        stops = [
            ["001", 0, 0, True, False],
            ["002", 60, 120, True, True],
            ["003", 240, 240, False, True],
        ]
        dias = "2026-12-18 2026-12-20"
        esperado = {
            "operador": "renfe",
            "ámbito": "AV",
            "paradas": ["001", "002", "003"],
            "calendario": {"12345": dias},
            "huellas": [["renfe", "12345", time_fingerprint(stops), dias]],
            "observaciones": [],
            "tramos": PARTES,
        }
        red = {"P": {"tramos_oniel": " ".join(sorted(CELDAS)), "estado": "pendiente de revisión"}}
        nodos = dict(zip(esperado["paradas"], ESTACIONES, strict=True))
        pasos = [[k, s, "publicado"] for k, s in ITINERARIO]

        def cotejar(vias, paradas):
            item = source() | {"paradas": paradas, "pasos": vias}
            real, _ = read([item])
            return reconcile({"P": esperado}, real, red, nodos, "2026-12-16")

        resultado, _, coinciden = cotejar(pasos, stops)
        self.assertEqual(resultado[0][2:4], (2, 2))
        self.assertEqual(len(coinciden), 1)
        inverso = deepcopy(pasos)
        inverso[2][1] = not inverso[2][1]
        directo = [pasos[0], [ACCESO, False, "publicado"], pasos[-1]]
        for vias, paradas in [(inverso, stops), (directo, stops), (pasos, stops[::2])]:
            fila, _, confirmados = cotejar(vias, paradas)
            self.assertFalse(confirmados)
            self.assertEqual(fila[0][4], "discrepancias")
