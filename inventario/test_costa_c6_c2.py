"""Cruce de la C6 de Asturias y la C2 de Cantabria con los regionales de la 770."""

import json
import unittest

from horarios import ROOT


class CostaCantabrica(unittest.TestCase):
    def test_c6_y_c2_son_tramos_de_los_mismos_regionales(self):
        ruta = ROOT / "criterios"
        c = json.loads((ruta / "costa-c6-c2.json").read_bytes())
        c7 = json.loads((ruta / "asturias-c7.json").read_bytes())
        self.assertEqual(c["huella_regionales"], c7["huella_regionales"])
        self.assertEqual(c["huella_cercanias"], c7["huella_c7"])
        self.assertEqual((c["desde"], c["hasta"]), ("2026-12-18", "2027-01-16"))
        por_numero = {
            "71820": 28,
            "71821": 18,
            "71822": 18,
            "71823": 28,
            "71831": 28,
            "71833": 30,
            "71850": 28,
            "71852": 30,
        }
        self.assertEqual(c["regionales_por_numero_y_dia"], sum(por_numero.values()))
        self.assertEqual(c["registros_locales"], 324)
        self.assertEqual(
            c["servicios_compartidos"],
            [
                dict(numero=n, linea=r, paradas=p, dias=d)
                for n, d in por_numero.items()
                for r, p in ([("C6", 20)] if n < "71830" else [("C2", 10), ("C6", 12)])
            ],
        )
        diferencias = c["diferencias_de_hora"]
        self.assertEqual({x["parada"] for x in diferencias}, {"05643", "05644"})
        self.assertEqual(len(diferencias), 7)
        self.assertTrue(all(x["linea"] == "C2" for x in diferencias))
        self.assertEqual(
            {(x["tipo"], x["segundos_locales"] - x["segundos_regionales"]) for x in diferencias},
            {("llegada", 240), ("salida", -60)},
        )
