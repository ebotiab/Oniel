"""Dos regionales en sentidos opuestos y una única parada en Pravia."""

import json
from unittest import TestCase

from shapely import Point
from shapely.affinity import translate

import pravia as p
from ejes import read_table
from orihuela import leer
from red import ROOT, Network, checked_path


class Pravia(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fuentes = json.loads((ROOT / "fuentes.json").read_text())

    def archivo(self, k):
        return checked_path(self.fuentes, k)

    def test_accesos_por_ambos_lados_del_mismo_punto_de_parada(self):
        claves = {k for v in read_table("ejes") for k in v["secuencia"].split()[::2]}
        red = Network.read(claves | {"37604"})
        a, b = [red.sections[k] for k in (p.FERROL, p.TRUBIA)]
        self.assertEqual((a.length, b.length), (13354, 27633))
        self.assertEqual(a.path.coords[-1], b.path.coords[-1])
        self.assertEqual(red.points["05325"], Point(b.path.coords[-1]))
        self.assertGreater(a.path.length, 13530)
        self.assertGreater(b.path.length, 27765)
        with self.assertRaisesRegex(ValueError, "V68"):
            p.empalmar(b.path, p.itinerario(self.archivo)[0], 452)

    def test_el_enlace_conserva_el_orden_y_la_parada_en_los_dos_sentidos(self):
        for rel, orden in ((2063423, p.VIAS), (5363066, p.VIAS[::-1])):
            datos = leer(self.archivo, f"osm-pravia-{rel}")["elements"]
            (r,) = datos
            p.recorrido(datos, rel, orden)
            with self.assertRaisesRegex(ValueError, "enlace"):
                p.recorrido(datos, rel, orden[::-1])
            for clave in (p.PARADA, 360407500, 360407490):
                sin_un_paso = [m for m in r["members"] if m["ref"] != clave]
                with self.assertRaises(ValueError):
                    p.recorrido([{**r, "members": sin_un_paso}], rel, orden)

    def test_un_desplazamiento_rompe_la_correspondencia_con_el_ign(self):
        a, b = p.itinerario(self.archivo)
        p.comprobar_ign(self.archivo, (a, b))
        with self.assertRaisesRegex(ValueError, "plataforma"):
            p.comprobar_ign(self.archivo, (translate(a, xoff=14), b))
