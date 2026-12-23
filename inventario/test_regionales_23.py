"""Cruce del horario regional del 23 con el nacional y las ediciones previas."""

import json
from datetime import date
from runpy import run_path
from unittest import TestCase

from horarios import ROOT, read_trains
from r16 import por_fecha
from valls import ALIAS, fragmento


class RegionalesDiciembre(TestCase):
    def test_fuentes_del_23_y_ausencias_de_navidad(self):
        carpeta = ROOT / "registro/regionales-20261223"
        datos = run_path(str(carpeta / "comprobar.py"))["contrastar"]()
        esperado = json.loads((carpeta / "resultado.json").read_bytes())
        self.assertEqual(json.loads(json.dumps(datos)), esperado)
        bajas = datos["salidas de Nochebuena y Navidad"]
        self.assertEqual(
            {n for n, caso in bajas.items() if not caso["coinciden regional y cuadro"]}, {"15738"}
        )
        self.assertEqual(sum(datos["lanzaderas nuevas R13"].values()), 90)

    def test_los_siete_fragmentos_del_30505_coinciden_con_el_17505(self):
        fuentes = json.loads((ROOT / "fuentes.json").read_bytes())
        por_numero = []
        for fuente, numero in [("rodalies", "30505"), ("renfe", "17505")]:
            trenes, _, _ = read_trains(fuente, ROOT / fuentes[fuente]["archivo"])
            por_numero.append(por_fecha(t for t in trenes if t.number == numero))
        corto, largo = por_numero
        self.assertEqual(ALIAS["30505"], "17505")
        self.assertEqual(
            {d for d, _ in corto},
            {date(2026, 12, d) for d in (23, 24, 25, 29, 30, 31)} | {date(2027, 1, 21)},
        )
        for (d, n), t in corto.items():
            fragmento(largo[d, ALIAS[n]], t)
