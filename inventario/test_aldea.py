"""La R16, el Regional 50 y las paradas de L’Aldea."""

import json
from unittest import TestCase

from shapely import LineString, Point
from shapely.affinity import translate

import aldea
from ejes import read_table
from red import ROOT, Network, checked_path


class Aldea(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fuentes = json.loads((ROOT / "fuentes.json").read_text())

    def archivo(self, k):
        return checked_path(self.fuentes, k)

    def test_andenes_de_tres_vias_y_dos_sentidos_de_la_linea_50(self):
        for numero, (parada, pasos) in aldea.RUTAS.items():
            ficha, _ = aldea.original(self.archivo, numero, "relation")
            aldea.recorrido(numero, ficha)
            via = aldea.PARADAS[parada][1]
            ficha["members"].remove(
                next(x for x in ficha["members"] if x["type"] == "way" and x["ref"] == via)
            )
            with self.assertRaisesRegex(ValueError, "L’Aldea"):
                aldea.recorrido(numero, ficha)
            self.assertEqual(pasos, 2 if numero in (16945412, 16945629) else 1)

    def test_comprueba_las_tres_secciones_de_adif_y_los_cuatro_arcos_del_ign(self):
        claves = {k for a in read_table("ejes") for k in a["secuencia"].split()[::2]}
        red = Network.read(claves | {"37604"})
        vias = [red.sections[k].path for k in ["036000140", "036000145", "036200010"]]
        centro = aldea.referencia(self.archivo, vias)
        self.assertLess(centro.distance(Point(vias[1].coords[0])), 16)
        with self.assertRaisesRegex(ValueError, "600 y la 620"):
            aldea.referencia(self.archivo, [*vias[:2], translate(vias[2], xoff=50)])

    def test_detector_del_salto_no_confunde_coincidencia_con_punto_correcto(self):
        centro = Point(1, 2)
        acceso = LineString([(0, 2), (1, 2)])
        x = {aldea.RAMAL: acceso, aldea.LLEGADA: acceso, aldea.SALIDA: LineString([(1, 2), (3, 3)])}
        self.assertTrue(aldea.contraste(centro, x)["continuo"])
        y = aldea.contraste(centro, x | {aldea.RAMAL: translate(acceso, xoff=23)})
        self.assertEqual(y["salto_m"], 23)
        self.assertFalse(y["continuo"])
        self.assertFalse(aldea.contraste(Point(4, 4), x)["continuo"])
