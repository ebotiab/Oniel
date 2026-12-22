"""Comprobación de las dos plataformas de ancho ibérico al norte de El Clot."""

from unittest import TestCase

from shapely import LineString
from shapely.affinity import translate
from shapely.ops import substring

import clot
from ejes import corridors, read_table
from red import Network


class PasoClot(TestCase):
    @classmethod
    def setUpClass(cls):
        claves = {k for v in read_table("ejes") for k in v["secuencia"].split()[::2]}
        red = Network.read(claves | {"37604"})
        cls.piezas = [
            s.part for s in corridors(red)["270"].steps if s.part.section.key in clot.SECCIONES
        ]

    def test_tres_secciones_de_la_270_sin_sumar_la_via_de_vuelta(self):
        self.assertEqual([p.section.key for p in self.piezas], list(clot.SECCIONES))
        total = 0
        for p in self.piezas:
            paso = p.section.clot
            tramos, ids, cota, prueba = clot.comparar(p, paso.ida, clot.SECCIONES[p.section.key][3])
            self.assertEqual(tramos, [(0, p.length)])
            self.assertEqual(ids, [clot.TRAMO])
            self.assertLess(cota, 1)
            self.assertGreaterEqual(prueba["separación_276_m"], 7)
            total += p.length
        self.assertEqual(total, 3000)
        for a, b in zip(self.piezas, self.piezas[1:], strict=False):
            self.assertEqual(a.section.clot.ida.coords[-1], b.section.clot.ida.coords[0])
            self.assertEqual(a.section.clot.vuelta.coords[-1], b.section.clot.vuelta.coords[0])

    def test_la_276_o_un_tramo_incompleto_no_acreditan_la_salida_hacia_girona(self):
        for p in self.piezas:
            paso = p.section.clot
            alternativa = clot.SECCIONES[p.section.key][3]
            otra = translate(paso.ida, xoff=4)
            for via in (
                otra,
                paso.mataro,
                paso.vuelta,
                substring(paso.ida, 8, paso.ida.length),
                paso.ida.reverse(),
                None,
            ):
                self.assertEqual(clot.comparar(p, via, alternativa), ([], [], None, None))
            with self.assertRaisesRegex(ValueError, "tramificación"):
                clot.comparar(p, paso.ida, "120500235")

    def test_no_basta_con_coincidir_en_los_extremos(self):
        p = self.piezas[-1]
        a = p.section.clot.ida
        atajo = LineString([a.coords[0], a.coords[-1]])
        self.assertEqual(clot.comparar(p, atajo, None), ([], [], None, None))
