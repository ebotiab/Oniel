"""Extremos comunes a la 712 y a las entradas de la estación de Altsasu."""

import gzip
import json
from unittest import TestCase

from shapely import LineString, Point
from shapely.ops import substring

from agujas import sin_repetir
from altsasu import CLAVE, COMUNES, ENLACE, ESTE, OESTE, extremos, operativa
from cotejo import total
from red import ROOT, Network, checked_path


class Altsasu(TestCase):
    @classmethod
    def setUpClass(cls):
        s = Network.read(set()).sections
        cls.rama = s[CLAVE].via_712
        cls.eje = s[CLAVE].path
        oeste = s["011000370"].path
        este = s["017100010"].path
        cls.tramos = {
            ENLACE: cls.rama,
            OESTE: substring(oeste, 0, oeste.project(Point(cls.rama.coords[-1]))),
            ESTE: substring(este, este.length, este.project(Point(cls.rama.coords[0]))),
        }

    def test_solo_las_dos_cabeceras_hasta_su_aguja(self):
        self.assertAlmostEqual(self.rama.length, 1891.47, places=1)
        arcos = extremos(self.tramos, self.rama, self.eje)
        self.assertEqual([(k, round(x.length)) for k, x in arcos], [(OESTE, 78), (ESTE, 27)])
        sin_oeste = {k: x for k, x in self.tramos.items() if k != OESTE}
        self.assertEqual([k for k, _ in extremos(sin_oeste, self.rama, self.eje)], [ESTE])
        mal = {**self.tramos, OESTE: self.tramos[OESTE].reverse()}
        self.assertEqual([k for k, _ in extremos(mal, self.rama, self.eje)], [ESTE])

    def test_no_basta_un_tramo_proximo_o_discontinuo(self):
        otro = LineString([self.rama.coords[0], self.rama.coords[-1]])
        for linea in [otro, self.rama.reverse(), substring(self.rama, 20, self.rama.length)]:
            falso = {**self.tramos, ENLACE: linea}
            self.assertEqual(extremos(falso, self.rama, self.eje), [])
        self.assertEqual(extremos({}, self.rama, self.eje), [])

    def test_los_dos_extremos_se_cuentan_una_vez(self):
        tramos = [("011000370", 0, 1499), ("017100010", 0, 1446), (CLAVE, 0, 1940)]
        self.assertEqual(total(tramos) - total(sin_repetir(tramos)), 102)
        for directa, rama, fin, largo, desvio, m, n in COMUNES:
            comun = (directa, largo - m, largo) if fin else (directa, 0, m)
            otro = (rama, desvio - n, desvio) if fin else (rama, 0, n)
            self.assertEqual(total(sin_repetir([comun, otro])), n)
            partes = [(directa, i, i + 1) for i in range(comun[1], comun[2])]
            self.assertEqual(total(sin_repetir(partes)), n)
            self.assertEqual(total(sin_repetir(partes + [otro, otro])), n)
            with self.assertRaises(ValueError):
                list(sin_repetir([(directa, 0, largo + 1)]))

    def test_el_estado_tiene_que_pertenecer_al_mismo_enlace(self):
        fuentes = json.loads((ROOT / "fuentes.json").read_bytes())
        d = json.loads(gzip.decompress(checked_path(fuentes, "ign-712-estados", ROOT).read_bytes()))
        k = "FFCC_TR310000000435"
        operativa(d[k], k)
        with self.assertRaises(ValueError):
            operativa(d[k], "FFCC_TR310000000054")
        with self.assertRaises(ValueError):
            operativa({**d[k], "sha256": "0" * 64}, k)
