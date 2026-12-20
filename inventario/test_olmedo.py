"""Una aguja nunca acredita por sí sola el resto de la plataforma paralela."""

import unittest
from unittest.mock import patch

from shapely import LineString

import olmedo
from red import Part, Section


class UltimosMetros(unittest.TestCase):
    def setUp(self):
        self.via = LineString([(0, 0), (475, 0)])
        self.nombre = olmedo.ACCESOS[olmedo.AV]
        seccion = Section("tramos", olmedo.AV, "982", "30200", "B3019", 475, "U", self.via)
        self.parte = Part(seccion, "30200", "B3019", 0, 475)

    def probar(self, intervalos, publicada, *, completa=False):
        resultado = (intervalos, [self.nombre], 0.1, {"ancho_mm": 1435})
        cotejo = olmedo.acceso_a_zamora(resultado, self.parte, publicada)
        if completa:
            self.assertEqual(cotejo[0], [(0, 475)])
            self.assertEqual(cotejo[3]["continuidad_hasta_la_aguja"], [431, 475])
        else:
            self.assertIs(cotejo, resultado)

    def test_solo_vale_el_extremo_de_la_via_identificada(self):
        intervalo = [(0, 431)]
        self.probar(intervalo, {self.nombre: self.via}, completa=True)
        self.probar(intervalo, {olmedo.ACCESOS[olmedo.IBERICA]: self.via})
        self.probar(intervalo, {self.nombre: self.via.reverse()})
        self.probar(intervalo, {self.nombre: LineString([(0, 0), (431, 0), (460, 1), (475, 0)])})
        for cortes in ([], [(1, 431)], [(0, 210), (240, 431)], [(0, 424)]):
            self.probar(cortes, {self.nombre: self.via})

    def test_no_se_acepta_una_via_mixta_con_un_solo_ancho(self):
        via = {
            "type": "way",
            "id": 47096324,
            "tags": {"railway": "rail", "ref": "982", "gauge": "1435"},
        }
        with patch.object(olmedo, "leer", return_value={"elements": [via]}):
            with self.assertRaisesRegex(ValueError, "Revisar la vía"):
                olmedo.via(None, 47096324, "982", "1435;1668")
