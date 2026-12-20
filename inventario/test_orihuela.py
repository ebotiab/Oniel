"""Contrastes independientes de ambas plataformas y de los extremos de la 046."""

import json
from unittest import TestCase
from unittest.mock import patch

from shapely import LineString, Point
from shapely.affinity import translate
from shapely.ops import substring

import orihuela as o
from cotejo import LineGeometry, parallel_intervals
from pertus import TO_GRID
from red import ROOT, Network, checked_path


class Itinerarios(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.secciones = Network.read(set()).sections
        cls.archivos = json.loads((ROOT / "fuentes.json").read_bytes())
        cls.av = cls.secciones[o.ESTANDAR].contraste_ign
        cls.md = cls.secciones[o.IBERICO].contraste_ign
        cls.norte = cls.secciones[o.MONFORTE].contraste_ign

    def archivo(self, nombre):
        return checked_path(self.archivos, nombre)

    def test_vias_separadas_de_distinto_ancho(self):
        for linea, clave, eje, otra in (
            (o.LAV, o.ESTANDAR, self.av, self.md),
            (o.COSTA, o.IBERICO, self.md, self.av),
        ):
            n = self.secciones[clave].length
            self.assertGreater(eje.distance(otra), 3.2)

            def cotejo(publicada, linea=linea, eje=eje, n=n, otra=otra):
                capa = LineGeometry([], continuation=(linea + ":orihuela:beniel", publicada))
                return parallel_intervals(eje, n, capa, otra, tolerance=3, fine=True)

            salida = cotejo(eje)
            self.assertEqual(salida[0], [(0, n)])
            self.assertGreaterEqual(salida[3]["ventaja_mínima_sobre_la_alternativa_m"], 3)
            self.assertEqual(cotejo(otra)[0], [])
            self.assertNotEqual(cotejo(substring(eje, 1600, eje.length))[0], [(0, n)])

    def test_el_orden_y_la_separacion_son_obligatorios(self):
        for otra in (self.av, self.md, translate(self.md.reverse(), xoff=30)):
            with self.assertRaises(ValueError):
                o.distintas(self.av, otra)
        o.distintas(self.av, self.md.reverse())

    def test_monforte_solo_acepta_la_via_comprobada_entre_los_dos_extremos(self):
        p = self.secciones[o.MONFORTE]

        def prueba(tramo, intervalos):
            return o.bifurcacion(intervalos, tramo, self.norte, p)

        spans = [(0, 505), (791, p.length)]
        # El punto de unión de las vías no basta para justificar el desvío.
        self.assertIsNone(prueba(p.path, spans))
        self.assertIsNone(prueba(self.norte, spans))
        ruta = LineString([*self.norte.coords, *substring(p.path, 1360, p.path.length).coords])
        self.assertEqual(prueba(ruta, spans)["hasta_m"], 791)
        for entrada in (None, ruta.reverse(), translate(ruta, 0, 9)):
            self.assertIsNone(prueba(entrada, spans))
        for huecos in ([(0, 505)], [(0, 200), (2100, p.length)], [(50, 505), (791, p.length)]):
            self.assertIsNone(prueba(ruta, huecos))

    def test_callosa_entre_las_dos_bocas(self):
        eje = self.secciones[o.CALLOSA].contraste_ign
        self.assertEqual(len(eje.coords), 26)
        self.assertTrue(2043 < eje.length < 2045)
        for numero in (168558960, 448188691):
            via = o.via(self.archivo, numero, "046", 1435)
            self.assertGreater(via.hausdorff_distance(eje), 35)
            for i in [0, -1]:
                self.assertLess(Point(eje.coords[i]).distance(Point(via.coords[i])), 7)
        with self.assertRaises(ValueError):
            o.via(self.archivo, 168558960, "046", 1668)

    def test_carmen_solo_hasta_el_limite_del_anden(self):
        linea = self.secciones[o.CARMEN].path
        llegada = self.secciones["033200070"].path
        entrada = LineString([linea.coords[0], TO_GRID(-1.130582, 37.974629)])
        pieza = LineString([*llegada.coords[:-1], TO_GRID(-1.130589, 37.974506)])
        k, g = o.anden(entrada, pieza, linea)
        self.assertEqual(k, o.CHINCHILLA)
        self.assertTrue(87 < g.length < 89)
        for q in (None, llegada, translate(pieza, xoff=4), pieza.reverse()):
            self.assertIsNone(o.anden(entrada, q, linea))

    def test_una_via_en_obras_o_con_otro_ancho_no_se_admite(self):
        red = self.secciones

        def cotejo():
            o.contraste(self.archivo, lambda k: red[k].path, {})

        with (
            patch.object(o, "operativa", side_effect=ValueError("en obras")),
            self.assertRaisesRegex(ValueError, "en obras"),
        ):
            cotejo()
        with (
            patch.object(o, "comprobar_ancho", side_effect=ValueError("ancho")),
            self.assertRaisesRegex(ValueError, "ancho"),
        ):
            cotejo()
        with self.assertRaisesRegex(ValueError, "Discontinuidad"):
            o.unir([self.av, self.md])
