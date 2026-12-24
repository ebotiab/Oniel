"""Calendario esperado a partir del extracto y las actualizaciones de SNCF."""

import json
from datetime import date
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

from contraste_horario import aviso_portbou
from horarios import SNCF_22, inputs, read_trains, suprimir_ter

ROOT = Path(__file__).parent
DIA = date(2026, 12, 23)


class Supresion(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.aviso = json.loads((ROOT / "registro/sncf-20261223/supresion.json").read_bytes())
        cls.trenes, _, errores = read_trains(
            "sncf", ROOT / "registro/sncf-20261222-noche/recorte.zip"
        )
        if errores:
            raise ValueError(errores)

    def test_solo_cambia_una_relacion_en_una_fecha(self):
        def dias(trenes):
            return {(dia, t.number): t.calls for t in trenes for dia in t.dates}

        esperado = dias(self.trenes)
        self.assertEqual(len(esperado), 2828)
        esperado.pop((DIA, "86983"))
        self.assertEqual(dias(suprimir_ter(self.trenes, self.aviso)), esperado)
        with patch("horarios.SOURCES", ("sncf",)):
            trenes, _, errores = dict(inputs())["sncf"]
        self.assertFalse(errores)
        real = dias(trenes)
        self.assertEqual({k: v for k, v in real.items() if k[0] >= date(2026, 12, 22)}, esperado)
        self.assertIn((date(2026, 12, 21), "86983"), real)
        self.assertEqual(sorted(n for d, n in real if d == DIA), ["9704", "9708", "9711", "9715"])

    def test_no_se_reutiliza_el_aviso_para_otro_dia_u_otro_tren(self):
        for datos in [
            {"fecha": "2026-12-24"},
            {"tren": "86967"},
            {"avisos_coincidentes": []},
            {"hora_prevista": "13:47"},
        ]:
            with self.subTest(datos=datos), self.assertRaises(ValueError):
                suprimir_ter(self.trenes, self.aviso | datos)

    def test_el_aviso_solo_afecta_a_la_edicion_revisada_en_portbou(self):
        ficha = {"source_id": "sncf-horarios-abiertos", "sha256": SNCF_22}
        self.assertEqual(set(aviso_portbou({"datasets": [ficha]})), {"sncf:portbou"})
        self.assertEqual(set(aviso_portbou({"datasets": [ficha]}, "2026-12-23")), {"sncf:portbou"})
        self.assertEqual(aviso_portbou({"datasets": [ficha]}, "2026-12-24"), {})
        self.assertEqual(aviso_portbou({"datasets": [ficha | {"sha256": "0" * 64}]}), {})
