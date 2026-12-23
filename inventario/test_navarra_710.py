"""Pasos por Pamplona y por los andenes de Altsasu."""

import json
from unittest import TestCase

from shapely import LineString, Point
from shapely.affinity import translate

import navarra_710 as na
from ejes import read_table
from red import ROOT, Network, checked_path


class EstacionesNavarra(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fuentes = json.loads((ROOT / "fuentes.json").read_text())

    def archivo(self, k):
        return checked_path(self.fuentes, k)

    def test_fuentes_del_paso_por_los_andenes_y_el_enlace_norte(self):
        claves = {k for a in read_table("ejes") for k in a["secuencia"].split()[::2]}
        red = Network.read(claves | {"37604"})
        secciones = {
            k: red.sections[k].path for k in ("017100010", "017100030", "017100040", "011000380")
        }
        puntos = na.referencia(self.archivo, secciones)
        self.assertAlmostEqual(puntos[na.UNION].distance(puntos[na.ALTSASU]), 352.01, places=2)
        with self.assertRaisesRegex(ValueError, "Adif"):
            na.referencia(self.archivo, secciones | {"017100030": secciones["017100010"]})

    def test_la_710_ha_de_enlazar_con_la_100_en_orden(self):
        ruta, _ = na.elementos(self.archivo, 6843273, "relation")
        for sec in ((699773058, 23487835), (23487835, 91904019)):
            with self.assertRaisesRegex(ValueError, "710"):
                na.comprobar_relacion(ruta["members"], na.ALTSASU, sec)

    def test_pamplona_no_admite_saltos_y_altsasu_tiene_andenes_distintos(self):
        vias = {
            na.ENTRADA: LineString([(-5, 0), (0, 0)]),
            na.SALIDA: LineString([(0, 0), (4, 0)]),
            na.NORTE: LineString([(5, 0), (10, 0)]),
            na.VITORIA: LineString([(5, 28), (10, 28)]),
            na.DONOSTIA: LineString([(10, 28), (12, 28)]),
        }
        p = {
            na.PAMPLONA: Point(0, 0),
            na.ALTSASU: Point(10, 0),
            254354338: Point(9, 28),
            1697807801: Point(10, 31),
        }
        self.assertTrue(na.contraste(p, vias)["coincide"])
        for k, m in ((na.ENTRADA, 2.77), (na.NORTE, 28), (na.VITORIA, 1)):
            self.assertFalse(na.contraste(p, vias | {k: translate(vias[k], yoff=m)})["coincide"])
