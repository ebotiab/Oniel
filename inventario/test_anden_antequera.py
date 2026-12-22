"""Una misma estación con límites de recorrido distintos según el ancho."""

import json
from unittest import TestCase

from shapely import LineString, Point
from shapely.affinity import translate

import anden_antequera as a
from eje_atlantico import punto
from ejes import read_table
from red import ROOT, Network, checked_path


class Anden(TestCase):
    @classmethod
    def setUpClass(cls):
        claves = {k for v in read_table("ejes") for k in v["secuencia"].split()[::2]}
        cls.seccion = Network.read(claves | {"37604"}).sections[a.SECCION]
        cls.fuentes = json.loads((ROOT / "fuentes.json").read_text())

    def archivo(self, k):
        return checked_path(self.fuentes, k)

    def test_punto_de_parada_de_la_468_sin_cambiar_el_kilometraje_de_adif(self):
        seccion = self.seccion
        self.assertEqual(
            (seccion.origin, seccion.destination, seccion.length), ("B0104", "02030", 2300)
        )
        anden = a.contrastar(self.archivo, seccion.path)
        self.assertEqual(anden, seccion.extremo_468)
        self.assertLess(anden.distance(punto({"lon": -4.5604194, "lat": 37.0292640})), 0.01)
        with self.assertRaisesRegex(ValueError, "Adif V68"):
            a.contrastar(self.archivo, translate(seccion.path, yoff=80))

    def test_el_centro_y_la_topera_no_son_el_fin_del_recorrido(self):
        parada = self.seccion.extremo_468
        inicio = Point(self.seccion.path.coords[0])
        a.comprobar_extremo(parada, {a.ACCESO: LineString([inicio, parada])})
        for x, y in ((-4.5613719, 37.029483), (-4.5597221, 37.0292581)):
            with self.assertRaisesRegex(ValueError, "ancho ibérico"):
                a.comprobar_extremo(
                    parada, {a.ACCESO: LineString([inicio, punto({"lon": x, "lat": y})])}
                )
