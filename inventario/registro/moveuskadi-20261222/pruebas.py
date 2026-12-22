"""Comprobaciones del registro de Moveuskadi."""

import json
import unittest

from moveuskadi import BASE, contrastar


class Fuentes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d = json.loads(json.dumps(contrastar()))

    def test_informe(self):
        self.assertEqual(self.d, json.loads((BASE / "resultado.json").read_bytes()))

    def test_calendarios_y_viajes_enteros(self):
        tabla = self.d["comparación_euskotren"]
        for k, n in [("trips", 9446), ("calendar", 32), ("calendar_dates", 26)]:
            self.assertEqual(tabla[k], {"filas": n, "diferencias_en_campos_comunes": {}})
        self.assertEqual(
            tabla["stop_times"],
            {"filas": 152677, "diferencias_en_campos_comunes": {"shape_dist_traveled": 27991}},
        )
        self.assertEqual(self.d["permisos_de_subida_y_bajada"], [["0", "0", 152677]])

    def test_excepcion(self):
        a = self.d["viaje_de_interés"]
        self.assertEqual(a["ruta"], "FCC")
        self.assertEqual(a["fechas"], ["2027-01-02"])
        self.assertEqual(a["paradas"], 60)
        self.assertEqual(a["origen"][0], "Matiko-Bilbao")
        self.assertEqual(a["origen"][-1], "17:52:00")
        self.assertEqual(a["destino"][:2], ["Hendaia", "21:24:00"])
        self.assertEqual(a["parada_en_altzola"], [["Altzola-Elgoibar", "19:26:00", "19:26:00"]])
        p = a["desde_pasaia_con_subida_y_bajada"]
        self.assertEqual(len(p), 11)
        self.assertEqual(p[0][1:], ["Pasaia", "20:55:00", "20:58:00"])
        self.assertEqual(p[-2][1:3], ["Ficoba-Irun", "21:22:00"])

    def test_renfe(self):
        self.assertEqual(len(self.d["tablas_iguales_a_las_de_renfe"]), 7)
        self.assertEqual(sum(self.d["viajes_de_renfe_por_marca_en_el_original"].values()), 5220)
