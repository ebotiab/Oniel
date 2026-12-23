import unittest
from types import SimpleNamespace

from pasos_sin_parada import ACCESO, CURVA, PASO_TUI, acceso_guillarei, pasos


class ControlPaso(unittest.TestCase):
    def setUp(self):
        self.adif = {"22401": {"properties": {"COD_ESTADO": "EX", "COD_TRAMO": "068140020"}}}
        self.s = {"22401": {"tui"}}
        self.red = {
            k: ("guillarei-tui", {})
            for k in (ACCESO, CURVA, PASO_TUI, "guillarei-tui:tui:frontera-tui")
        }
        self.revisados = set(self.red) - {ACCESO}

    def control(self, calls=(), suspendidas=()):
        return pasos(self.adif, {"068140020"}, self.s, self.red, self.revisados, calls, suspendidas)

    def test_tui_exige_los_dos_tramos_sin_llamadas_ni_transbordo_en_la_estacion(self):
        self.assertIn("22401", self.control())
        self.assertFalse(self.control(["22401"]))
        self.assertFalse(self.control(suspendidas=["22401"]))
        self.revisados.remove(PASO_TUI)
        self.assertFalse(self.control())

    def test_con_dependencia_distinta_o_una_tercera_rama_se_vuelve_a_revisar(self):
        self.s["22401"].add("otro-tui")
        self.assertFalse(self.control())
        self.s["22401"].remove("otro-tui")
        self.adif["22401"]["properties"]["COD_ESTADO"] = "BA"
        self.assertFalse(self.control())
        self.adif["22401"]["properties"]["COD_ESTADO"] = "EX"
        self.red["rama:tui:otro"] = ("rama", {})
        self.revisados.add("rama:tui:otro")
        self.assertFalse(self.control())

    def test_guillarei_exige_el_enlace_conocido_sin_pasajeros_por_la_estacion(self):
        ejes = {
            "814": SimpleNamespace(stations=("A2240", "22401", "22403")),
            "816": SimpleNamespace(stations=("A2220", "A2240")),
        }
        secciones = {
            "068140010": SimpleNamespace(origin="22200", destination="A2240", length=858),
            "068160010": SimpleNamespace(origin="A2220", destination="A2240", length=988),
        }

        def resultado(*viajes):
            return acceso_guillarei(secciones, ejes, self.red, self.revisados, viajes)

        self.assertTrue(resultado("068160010:0-988"))
        self.assertFalse(resultado("068140010:0-858"))
        self.red[ACCESO][1]["cp"] = 1
        self.assertFalse(resultado())
        self.red[ACCESO][1].clear()
        self.revisados.remove(CURVA)
        self.assertFalse(resultado())
        self.revisados.add(CURVA)
        secciones["068140010"].length = 857
        self.assertFalse(resultado())
