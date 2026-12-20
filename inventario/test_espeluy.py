"""Extremos comunes y longitud única de las tres vías del triángulo de Espelúy."""

from unittest import TestCase

from shapely import LineString

import espeluy as e
from ejes import corridors, read_table
from red import Network


class Espeluy(TestCase):
    @classmethod
    def setUpClass(cls):
        claves = {k for v in read_table("ejes") for k in v["secuencia"].split()[::2]}
        cls.red = Network.read(claves)
        cls.ejes = corridors(cls.red)

    def test_tres_brazos_y_dos_sentidos(self):
        for eje, orig, dest, key in [
            ("400", "A5030", "A5031", e.BASE),
            ("402", "A5031", "A0300", e.ESTACION),
            ("404", "A5030", "A0300", e.DIRECTO),
        ]:
            for a, b in [(orig, dest), (dest, orig)]:
                (paso,) = self.ejes[eje].cut(a, b)
                self.assertEqual(paso.part.section.key, key)
                self.assertEqual((paso.origin, paso.destination), (a, b))
        self.assertEqual(self.ejes["404"].length, 937)

    def test_los_accesos_a_jaen_no_comparten_el_tramo_de_la_estacion(self):
        def ids(eje, origen, destino):
            return [x.part.section.key for x in self.ejes[eje].cut(origen, destino)]

        este = ids("400", "50300", "A5030") + ids("404", "A5030", "A0300")
        oeste = ids("400", "50400", "A5031") + ids("402", "A5031", "A0300")
        self.assertEqual(este, ["044000070", e.DIRECTO])
        self.assertEqual(oeste, ["044000090", e.ESTACION])
        self.assertFalse(set(este) & set(oeste))

    def test_rechazar_agujas_separadas_y_vueltas_atras(self):
        a, b, c = (0, 0), (1500, 0), (700, 800)
        caminos = {
            e.BASE: LineString([a, b]),
            e.ESTACION: LineString([b, c]),
            e.DIRECTO: LineString([a, c]),
        }
        e.verificar(caminos)
        for coords in [[(3, 0), c], [a, b, c], [a, (300, 0), a, c]]:
            with self.assertRaises(ValueError):
                e.verificar({**caminos, e.DIRECTO: LineString(coords)})
