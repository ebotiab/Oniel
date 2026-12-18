"""Límites de la oferta compartida de las líneas asturianas de ancho métrico."""

import json
import unittest

from horarios import ROOT


class Asturianas(unittest.TestCase):
    def test_los_cuatro_recorridos_cortos_no_aportan_trenes_entre_ribadeo_y_oviedo(self):
        ruta = ROOT / "criterios"
        c7 = json.loads((ruta / "asturias-c7.json").read_bytes())
        c1 = json.loads((ruta / "ferrol-c1.json").read_bytes())
        self.assertEqual(c1["huella_regionales"], c7["huella_regionales"])
        self.assertEqual(c1["huella_c1"], c7["huella_c7"])
        self.assertEqual((c7["desde"], c7["hasta"]), ("2026-12-18", "2027-01-16"))
        self.assertEqual(c7["diferencias_de_hora"], {})
        self.assertEqual(
            c7["servicios_compartidos"],
            [{"numero": n, "paradas": 20, "dias": 28} for n in ("71811", "71830")],
        )
        self.assertEqual(
            c7["registros_locales_sin_paradas_con_regional_limitado_a_ribadeo"],
            [[n, d] for n in ("71811", "71830") for d in ("2026-12-25", "2027-01-01")],
        )
