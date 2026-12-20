"""Cruce de la línea 700 con la 100 y salida junto a los andenes de viajeros."""

from unittest import TestCase

from shapely import Point
from shapely.ops import substring

import miranda as m
from ejes import corridors, read_table
from itinerarios import itinerary, read_rules
from red import Network


class Miranda(TestCase):
    @classmethod
    def setUpClass(cls):
        claves = {k for v in read_table("ejes") for k in v["secuencia"].split()[::2]}
        cls.red = Network.read(claves)
        cls.ejes = corridors(cls.red)

    def test_una_entrada_compartida_en_cada_sentido(self):
        tronco, ebro = self.ejes["100"], self.ejes["700"]
        self.assertEqual(self.red.sections[m.TRONCO].length, 2092)
        for a, b in [(m.AGUJA, "11200"), ("11200", m.AGUJA)]:
            (paso,) = ebro.cut(a, b)
            (otro,) = tronco.cut(a, b)
            self.assertIs(paso.part, otro.part)
            self.assertEqual(paso.part.length, 1364)
            self.assertEqual((paso.origin, paso.destination), (a, b))
        (directa, conjunta) = ebro.cut("B8100", "11200")
        self.assertEqual(directa.part.length, 535)
        self.assertEqual(directa.part.section.key, m.ENTRADA)
        self.assertEqual(conjunta.part.section.key, m.TRONCO)
        self.assertLess(directa.part.geometry.distance(conjunta.part.geometry), 3)

    def test_andenes_sin_un_enlace_inventado_hasta_el_otro_grupo(self):
        norte = self.red.sections["011000320"].path
        sur = self.red.sections[m.SALIDA]
        self.assertEqual(sur.length, 55_677 + 390)
        self.assertAlmostEqual(sur.path.length, 56485.31, delta=0.1)
        self.assertTrue(59 < Point(norte.coords[0]).distance(Point(sur.path.coords[0])) < 62)
        # Tras la estación, la vía a Bilbao no sigue las mercancías de la 100.
        self.assertGreater(norte.distance(sur.path.interpolate(900)), 130)
        self.assertTrue(sur.path.is_simple)
        self.assertEqual(self.ejes["700"].cut("11200", "13006")[0].part.section.key, m.SALIDA)

    def test_falta_de_continuidad_y_vuelta_atras(self):
        sur = self.red.sections[m.SALIDA].path
        a, b = substring(sur, 0, 500), substring(sur, 500, 700)
        self.assertAlmostEqual(m.coser([a, b]).length, 700)
        for otro in [substring(sur, 502, 700), substring(sur, 500, 0)]:
            with self.assertRaises(ValueError):
                m.coser([a, otro])

    def test_intercity_de_logrono_visita_dos_veces_el_tronco(self):
        paradas = ["17000", "08004", "10600", "11014", "11200", "81002", "81100"]
        reglas = read_rules()
        for seq in [paradas, paradas[::-1]]:
            viaje, motivo = itinerary(self.ejes, reglas, "IC", seq, "renfe")
            self.assertEqual(motivo, "asignado")
            con_parada = [
                (k, p) for k, p in enumerate(viaje) if "11200" in (p.origin, p.destination)
            ]
            (i, entrada), (j, salida) = con_parada
            self.assertEqual(j, i + 1)
            self.assertEqual((entrada.origin, entrada.destination), (m.AGUJA, "11200"))
            self.assertEqual(salida, entrada.reverse())
            self.assertIs(salida.part, entrada.part)
            self.assertEqual(entrada.part.section.key, m.TRONCO)
            self.assertEqual(entrada.part.length, 1364)
            self.assertNotEqual(viaje[i - 1].origin, viaje[j + 1].destination)
