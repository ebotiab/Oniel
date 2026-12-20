"""Los recorridos por estación y las directas se unen en la misma aguja."""

import unittest
from pathlib import Path

from shapely import LineString, Point
from shapely.affinity import translate

from agujas import (
    COMUNES,
    TO_GRID,
    VENTANAS,
    cabecera_comun,
    comunes_publicados,
    contrastar_rama,
    sin_repetir,
)
from cotejo import total
from red import Network


class Variantes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sections = Network.read(set()).sections

    def test_solo_las_cabeceras_comunes_se_miden_una_vez(self):
        for directa, rama, fin, _, _, largo, desvio, m, n in COMUNES:
            with self.subTest(rama=rama):
                self.assertEqual(self.sections[directa].length, largo)
                self.assertEqual(self.sections[rama].length, desvio)
                unidas = [(directa, 0, largo), (rama, 0, desvio)]
                # El otro extremo puede usar la escala de la otra rama.
                inicio = largo - m if fin else 0
                propia = desvio - n if fin else 0
                compartido = [(directa, inicio, inicio + m), (rama, propia, propia + n)]
                self.assertEqual(total(sin_repetir(compartido)), n)
                self.assertEqual(total(sin_repetir([*unidas, *unidas])), total(sin_repetir(unidas)))
                k = desvio - n - 10 if fin else n
                extra = (rama, k, k + 10)
                self.assertEqual(total(sin_repetir([*compartido, extra])), n + 10)

        secciones = {k for fila in COMUNES for k in fila[:2]}
        completas = [(k, 0, self.sections[k].length) for k in secciones]
        self.assertEqual(total(completas) - total(sin_repetir(completas)), 271)
        with self.assertRaises(ValueError):
            list(sin_repetir([("120500150", 0, 14315)]))

    def test_un_metro_no_desordena_los_extremos_en_sanui(self):
        trozos = [("120500150", i, i + 1) for i in range(70)]
        self.assertEqual(total(sin_repetir(trozos)), 67)

    def test_el_enlace_del_ign_es_el_de_su_plataforma(self):
        clave, provincia, enlaces, metros, margen = VENTANAS[1][1:]
        path = Path(__file__).parent / "originales/ign-050-canal-imperial_2026-12-19.gml.gz"
        via = self.sections[clave].path
        self.assertEqual(len(contrastar_rama(path, via, provincia, enlaces, metros, margen)), 5)
        with self.assertRaisesRegex(ValueError, "trazado"):
            contrastar_rama(
                path, self.sections["120500100"].path, provincia, enlaces, metros, margen
            )

    def test_para_prolongar_el_baipas_son_necesarias_las_tres_ramas(self):
        e = LineString([(-240, 0), (0, 0)])
        r = LineString([(0, 0), (220, 40)])
        d = LineString([(0, 0), (220, 0)])
        a = Point(-70, 0)
        p = Point(0, 0)
        self.assertEqual(cabecera_comun(e, r, d, a, p).length, 70)
        for pieza in (None, translate(r, yoff=5)):
            self.assertIsNone(cabecera_comun(e, pieza, d, a, p))
        self.assertIsNone(cabecera_comun(e, r, translate(d, xoff=3), a, p))
        self.assertIsNone(cabecera_comun(e, r, d, Point(-103, 0), p))

    def test_moncasi_antes_y_despues_de_separar_el_cambiador(self):
        x, y = TO_GRID(-1.0270992, 41.6346471)
        p = (x, y)
        directa = {"baipas-zaragoza:bif-moncasi:bif-canal-imperial": LineString([p, (x + 200, y)])}
        eje = LineString([(x - 39, y), (x + 200, y)])
        for extremo in ("bif-plasencia-de-jalon", "cambiador-plasencia-de-jalon"):
            k = f"lav-madrid-barcelona:{extremo}:bif-moncasi"
            ramales = {
                k: LineString([(x - 150, y), p]),
                "lav-madrid-barcelona:bif-moncasi:bif-cambiador-zaragoza": LineString(
                    [p, (x + 80, y + 50)]
                ),
            }
            [(nombre, cabecera)] = comunes_publicados("120500100", eje, directa, ramales)
            self.assertEqual(nombre, k)
            self.assertEqual(cabecera.length, 39)
            del ramales[k]
            self.assertEqual(comunes_publicados("120500100", eje, directa, ramales), [])
