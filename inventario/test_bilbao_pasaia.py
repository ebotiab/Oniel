"""Cruce independiente de los dos sentidos y del catálogo de estaciones de la E1."""

import json
from unittest import TestCase

from horarios import ROOT
from red import Network


class E1(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.modelo = Network()
        cls.modelo.load_ets(json.loads((ROOT / "fuentes.json").read_bytes()))
        cls.linea = cls.modelo.sections["ETS-E1"]

    def test_solo_una_plataforma_en_ambos_sentidos(self):
        self.assertEqual(self.linea.gauge, "ME")
        self.assertEqual(len(self.modelo.parts), 49)
        self.assertEqual(sum(p.length for p in self.modelo.parts.values()), 117904)
        self.assertEqual((self.linea.origin, self.linea.destination), ("ETS-2597", "ETS-2667"))
        self.assertEqual(self.modelo.names["ETS-2667"], "Pasaia")
        self.assertEqual(len(self.modelo.points), 50)
        self.assertEqual(self.linea.length, round(self.linea.path.length))

    def test_la_pasante_y_la_estacion_de_arroa_no_se_omiten(self):
        pasos = [p.a for p in self.modelo.parts.values()] + [self.linea.destination]
        self.assertEqual(pasos[31:34], ["ETS-2633", "ETS-2613", "ETS-2604"])
        self.assertEqual(pasos[40:45], ["ETS-2621", "ETS-2803", "ETS-2804", "ETS-2802", "ETS-2590"])
        km = [self.linea.path.project(self.modelo.points[k]) for k in pasos]
        self.assertEqual(km, sorted(set(km)))

    def test_una_huella_distinta_no_puede_acreditar_un_sentido(self):
        registros = json.loads((ROOT / "fuentes.json").read_bytes())
        registros["osm-e1-7353812"]["sha256"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "huella"):
            Network().load_ets(registros)
