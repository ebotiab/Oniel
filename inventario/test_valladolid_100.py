"""Una parada común en la 100, sin absorber los andenes de la 080."""

import json
from unittest import TestCase

from shapely import LineString
from shapely.affinity import translate

import valladolid_100 as v
from ejes import read_table
from orihuela import leer
from red import ROOT, Network, checked_path


class CampoGrande(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fuentes = json.loads((ROOT / "fuentes.json").read_text())

    def archivo(self, k):
        return checked_path(self.fuentes, k)

    def test_tres_regionales_comparten_las_dos_vias_y_el_punto_de_parada(self):
        for numero in v.REGIONALES:
            datos = leer(self.archivo, f"osm-100-valladolid-{numero}")["elements"]
            v.enlace(datos, numero)
            (ficha,) = [e for e in datos if e["type"] == "relation" and e["id"] == numero]
            (via,) = [e for e in ficha["members"] if e["type"] == "way" and e["ref"] == v.VIAS[0]]
            ficha["members"].remove(via)
            with self.assertRaisesRegex(ValueError, "Campo Grande"):
                v.enlace(datos, numero)

    def test_referencia_de_adif_y_arcos_independientes_del_ign(self):
        claves = {k for a in read_table("ejes") for k in a["secuencia"].split()[::2]}
        red = Network.read(claves | {"37604"})
        via, tope = v.comprobar(self.archivo, red.sections["011000165"].path)
        self.assertAlmostEqual(via.length, 371.277, places=2)
        self.assertLess(tope, 1.2)
        with self.assertRaisesRegex(ValueError, "011000165"):
            v.comprobar(self.archivo, red.sections["110800080"].path)

    def test_comprueba_llegada_salida_y_trazado(self):
        via = v.original(self.archivo)
        llegada = LineString(tuple(via.coords)[::-1])
        self.assertTrue(v.comparar(via, llegada, via)["continuo"])
        separado = v.comparar(via, translate(llegada, xoff=29), via)
        self.assertFalse(separado["continuo"])
        self.assertEqual(separado["salto_m"], 29)
        desplazada = translate(via, xoff=29)
        self.assertFalse(v.comparar(via, translate(llegada, xoff=29), desplazada)["continuo"])
        coords = list(via.coords)
        x, y = coords[2]
        coords[2] = (x + 8, y)
        self.assertFalse(v.comparar(via, llegada, LineString(coords))["continuo"])
