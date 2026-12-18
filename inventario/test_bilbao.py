"""Los horarios locales de Bizkaia, Cantabria y León se solapan."""

import json
import unittest
from datetime import date
from types import SimpleNamespace

from bilbao import tramo
from horarios import ROOT


class Bilbao(unittest.TestCase):
    def test_cuatro_ofertas_locales_y_dos_dias_con_servicios_cortos(self):
        ruta = ROOT / "criterios"
        c = json.loads((ruta / "bilbao.json").read_bytes())
        costa = json.loads((ruta / "costa-c6-c2.json").read_bytes())
        for k in ("fuente", "huella_cercanias", "huella_regionales", "desde", "hasta"):
            self.assertEqual(c[k], costa[k])
        self.assertEqual(c["regionales_por_numero_y_dia"], 236)
        self.assertEqual(c["registros_locales"], 472)
        self.assertEqual(
            c["sin_paradas"],
            [
                dict(numero=n, linea=k, dia="2026-12-" + d)
                for n, k in [("71855", "C5"), ("71874", "C3")]
                for d in ("24", "31")
            ],
        )
        esperados = {
            "71851": [("C3", 18, 28), ("C5", 13, 28)],
            "71853": [("C3", 19, 30), ("C5", 13, 30)],
            "71855": [("C3", 17, 2), ("C3", 19, 28), ("C5", 13, 28)],
            "71870": [("C3", 19, 28), ("C5", 13, 28)],
            "71872": [("C3", 19, 30), ("C5", 13, 30)],
            "71874": [("C3", 19, 28), ("C5", 13, 30)],
            "71876": [("C1", 17, 30), ("C4", 63, 30)],
            "71891": [("C1", 17, 30), ("C4", 54, 30)],
        }
        self.assertEqual(
            c["servicios_compartidos"],
            [
                dict(numero=n, linea=k, paradas=p, dias=d)
                for n, grupos in esperados.items()
                for k, p, d in grupos
            ],
        )
        diferencias = c["diferencias_de_hora"]
        self.assertEqual(len(diferencias), 59)
        self.assertEqual({x["numero"] for x in diferencias}, set(esperados))
        self.assertEqual(
            {x["desfase_s"] for x in diferencias},
            {-540, -480, -420, -360, -300, -180, -120, -60, 60, 240},
        )

    def test_marron_sin_tramo_vizcaino_solo_en_los_dos_recortes(self):
        t = SimpleNamespace(
            number="71855",
            calls=tuple(SimpleNamespace(stop=k) for k in ("14223", "05655", "05687")),
        )
        for dia in (24, 31):
            self.assertEqual(tramo(t, "C5", date(2026, 12, dia)), ())
            self.assertEqual(tramo(t, "C3", date(2026, 12, dia)), t.calls)
        with self.assertRaisesRegex(ValueError, "71855"):
            tramo(t, "C5", date(2026, 12, 23))
