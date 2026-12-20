"""Las dos vías proceden de andenes distintos y se unen al norte de Príncipe Pío."""

import json
from unittest import TestCase

from pyproj import Transformer
from shapely import Point
from shapely.ops import substring

import travesia_madrid as madrid
from cotejo import pasillo_verde, via_de_paso
from principe_pio import CLAVE, SALIDA, comprobar_vias, representada
from red import ROOT, Network, Part, checked_path


class PrincipePio(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.secciones = Network.read(set()).sections
        d = cls.secciones[CLAVE]
        cls.parte = Part(d, "10000", "10001", 0, 6755)
        cls.eje = d.contraste_ign
        fuentes = json.loads((ROOT / "fuentes.json").read_bytes())
        cls.uno, cls.dos = comprobar_vias(lambda k: checked_path(fuentes, k, ROOT))

    def test_salida_desde_la_via_uno(self):
        fin = Point(self.eje.coords[-1])
        adif = self.parte.section.path
        self.assertAlmostEqual(self.eje.length, 773.83, places=2)
        self.assertEqual(round(adif.project(fin) / adif.length * self.parte.section.length), 784)
        self.assertGreater(Point(adif.coords[0]).distance(self.eje), 41)
        self.assertLess(adif.distance(fin), 0.2)
        estacion = self.uno.project(Point(438980.93956, 4474792.78933))
        via = substring(self.uno, estacion, self.uno.length)
        self.assertTrue(representada(via, self.eje))
        for otra in [
            None,
            via.reverse(),
            self.dos,
            substring(via, 110, via.length),
            substring(via, 0, 500),
        ]:
            self.assertFalse(representada(otra, self.eje))

    def test_falta_de_tramo_o_ancho_incorrecto(self):
        self.assertIsNone(via_de_paso(self.parte, {"segments": []}))
        for ancho, vias in [(1435, 2), (1668, 1)]:
            entrada = {"line": {"gauge_mm": ancho}, "segments": [{"id": SALIDA, "tracks": vias}]}
            with self.assertRaisesRegex(ValueError, "ancho"):
                via_de_paso(self.parte, entrada)

    def test_el_anden_compartido_llega_hasta_el_limite_del_gestor(self):
        seccion = self.secciones[madrid.PIO]
        parte = Part(seccion, "18005", "10000", 0, seccion.length)
        eje = seccion.contraste_ign
        limite = Point(eje.coords[0])
        parada = self.uno.project(Point(438980.93956, 4474792.78933))
        salida = substring(self.uno, parada, self.uno.length)
        sur = substring(eje, eje.project(Point(salida.coords[0])), eje.length)
        self.assertAlmostEqual(salida.project(limite), 107.4, delta=0.1)
        puntos = [salida.coords[0], *sur.coords[1:]]
        manifest = dict(modelo(madrid.PIRAMIDES, puntos))
        self.assertIsNone(pasillo_verde(parte, manifest))
        manifest.update(modelo(SALIDA, salida.coords))
        spans, ids, _, fuente = pasillo_verde(parte, manifest)
        self.assertEqual(spans, [(0, 2500)])
        self.assertEqual(set(ids), {madrid.PIRAMIDES, SALIDA})
        self.assertEqual(fuente["andén"], SALIDA)
        manifest.update(modelo(SALIDA, self.dos.coords))
        self.assertIsNone(pasillo_verde(parte, manifest))

    def test_atocha_exige_la_via_de_llegada_y_el_mismo_punto_de_paso(self):
        seccion = self.secciones[madrid.ATOCHA]
        parte = Part(seccion, "18000", "B1803", 0, seccion.length)
        llegada = seccion.contraste_ign
        tunel = self.secciones[madrid.RECOLETOS].contraste_ign
        self.assertGreater(llegada.hausdorff_distance(seccion.path), 99)
        manifest = dict(modelo(madrid.LLEGADA, llegada.coords))
        manifest.update(modelo(madrid.SALIDA, tunel.coords))
        self.assertIsNone(pasillo_verde(parte, manifest))
        manifest.update(modelo(madrid.SALIDA, [llegada.coords[-1], *tunel.coords[1:]]))
        spans, ids, _, _ = pasillo_verde(parte, manifest)
        self.assertEqual(spans, [(0, 2700)])
        self.assertEqual(ids, [madrid.LLEGADA])
        for via in [llegada.reverse(), seccion.path.reverse()]:
            manifest.update(modelo(madrid.LLEGADA, via.coords))
            self.assertIsNone(pasillo_verde(parte, manifest))


def modelo(tramo, coords):
    lonlat = Transformer.from_crs(25830, 4326, always_xy=True).transform
    linea, ini, fin = tramo.split(":")
    campos = dict(seq=1, line_id=linea, from_node_id=ini, to_node_id=fin)
    g = dict(type="LineString", coordinates=[lonlat(*p) for p in coords])
    return {
        f"lines/{linea}.json": {
            "line": {"id": linea, "gauge_mm": 1668},
            "segments": [dict(id=tramo, tracks=2, **campos)],
            "segment_features": {"features": [dict(properties=campos, geometry=g)]},
        }
    }
