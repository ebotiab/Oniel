"""Una ventana se verifica por su vía, con contacto a ambos lados."""

import unittest
from dataclasses import replace

from pyproj import Transformer
from shapely import LineString, Point
from shapely.ops import substring

from cotejo import chamartin_platform, verificar_levante
from levante import CHAMARTIN, TARANCON, TORREJON, TRAMOS, seguir
from red import Network, Part


def modelo(tramo, eje, ancho=1435):
    origen, a, b = tramo.split(":")
    prop = {"seq": 1, "id": tramo, "line_id": origen, "from_node_id": a, "to_node_id": b}
    geo = {"type": "LineString", "coordinates": list(eje.coords)}
    return {
        "line": {"id": origen, "gauge_mm": ancho},
        "segments": [prop],
        "segment_features": {"features": [{"properties": prop, "geometry": geo}]},
    }


class Levante(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.secciones = Network.read(set()).sections

    def pieza(self, k):
        s = self.secciones[k]
        part = Part(s, s.origin, s.destination, 0, s.length)
        tramo = TRAMOS[k]
        geo = Transformer.from_crs(25830, 4326, always_xy=True).transform
        eje = LineString(geo(*p) for p in s.contraste_ign.coords)
        return part, tramo, eje

    def test_solo_recupera_dentro_de_la_ventana_y_por_la_misma_via(self):
        for k, a, b in [(TORREJON, 26193, 27256), (TARANCON, 15556, 21759)]:
            p, tramo, eje = self.pieza(k)
            trozos = [(30, a), (b, p.length)]
            corregido, prueba = verificar_levante(p, modelo(tramo, eje), trozos, [tramo])
            self.assertEqual(corregido, [(30, p.length)])
            self.assertLess(prueba["desvío_ign_m"], 0.1)
            self.assertEqual(prueba["intervalos_adif"], trozos)
            self.assertEqual(prueba["tramo"], tramo)

    def test_no_infiere_un_enlace_entre_ejes_distintos(self):
        p, tramo, eje = self.pieza(TORREJON)
        partes = [(0, 26193), (27256, p.length)]
        for modelo_roto in [
            modelo(tramo, substring(eje, 0, 0.8, normalized=True)),
            modelo(TRAMOS[TARANCON], eje),
        ]:
            self.assertEqual(verificar_levante(p, modelo_roto, partes, [tramo]), (partes, None))
        with self.assertRaisesRegex(ValueError, "Ancho"):
            verificar_levante(p, modelo(tramo, eje, 1668), partes, [tramo])

    def test_no_cierra_un_extremo_o_una_referencia_incompleta(self):
        p, tramo, eje = self.pieza(TARANCON)
        datos = modelo(tramo, eje)
        partes = [(0, 15556), (21759, p.length)]
        for incompleta in [replace(p, start=1), replace(p, end=p.length - 1)]:
            self.assertEqual(verificar_levante(incompleta, datos, partes, [tramo]), (partes, None))
        for trozo in partes:
            self.assertEqual(verificar_levante(p, datos, [trozo], [tramo]), ([trozo], None))

    def test_el_anden_termina_donde_empieza_la_040(self):
        v = (-3.680956, 40.47354)
        sur = modelo(
            "lav-madrid-valencia:madrid-chamartin:paso-bajo-atocha",
            LineString([v, (-3.681, 40.469)]),
        )

        def norte(inicio):
            return modelo(
                "lav-madrid-valladolid:madrid-chamartin:soto-del-real",
                LineString([inicio, (-3.679569, 40.476875)]),
            )

        s = self.secciones[CHAMARTIN]
        extremo = Point(s.path.coords[0])
        nombre, anden = chamartin_platform(sur, norte(v), extremo)
        self.assertIn("soto-del-real", nombre)
        self.assertAlmostEqual(anden.length, 61.322, places=2)
        self.assertIsNone(chamartin_platform(sur, norte((-3.681, 40.474)), extremo))
        self.assertIsNone(chamartin_platform(sur, None, extremo))

    def test_se_rechazan_los_saltos_entre_troncales(self):
        a, b = LineString([(0, 0), (1, 0)]), LineString([(2, 0), (3, 0)])
        with self.assertRaisesRegex(ValueError, "continuidad"):
            seguir([a, b], a, 2, 20)
