"""Una sola referencia entre Ourense, Conxo y el Eje Atlántico."""

from unittest import TestCase
from unittest.mock import patch

from shapely import LineString, Point

import santiago
from cotejo import geometria_de_rama
from eje_atlantico import OSEBE
from red import Network


class Santiago(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.red = Network.read({"31400"})
        cls.s = cls.red.sections

    def test_tres_brazos_tocan_cada_aguja(self):
        for nombre, a, b, ramal, indice in (
            ("B0862", santiago.GRANDEIRA, santiago.SANTIAGO, santiago.CONXO, 0),
            ("B0902", OSEBE, santiago.SAR, santiago.CONXO, -1),
        ):
            aguja = self.red.points[nombre].coords[0]
            self.assertEqual(self.s[a].path.coords[-1], aguja)
            self.assertEqual(self.s[b].path.coords[0], aguja)
            self.assertEqual(self.s[ramal].path.coords[indice], aguja)
            self.assertEqual(self.s[a].destination, nombre)
            self.assertEqual(self.s[b].origin, nombre)
        self.assertAlmostEqual(self.s[santiago.CONXO].path.length, 1016, delta=1)
        self.assertEqual(self.s[santiago.CONXO].length, 1054)

    def test_se_mantienen_las_longitudes_entre_dependencias(self):
        self.assertEqual(
            [
                self.s[k].length
                for k in (santiago.GRANDEIRA, santiago.SANTIAGO, OSEBE, santiago.SAR)
            ],
            [737, 2400, 12610, 2181],
        )
        self.assertEqual(self.s[santiago.SANTIAGO].destination, "31400")
        self.assertEqual(self.s[santiago.SAR].destination, "31400")
        interior, costa = (self.s[k].path for k in (santiago.SANTIAGO, santiago.SAR))
        self.assertAlmostEqual(interior.length, 2312, delta=1)
        self.assertLess(Point(interior.coords[-1]).distance(Point(costa.coords[-1])), 40)

    def test_un_tunel_de_otro_ancho_no_vale(self):
        with patch.object(
            santiago,
            "elemento",
            return_value=(
                {"tags": {"railway": "rail", "tunnel": "yes", "gauge": "1435", "ref": "082"}},
                None,
            ),
        ):
            with self.assertRaisesRegex(ValueError, "sin identificar"):
                santiago.via(None, 143062895, "082", tunel=True)

    def test_solo_valen_los_accesos_comunes_en_las_bifurcaciones(self):
        lav = "lav-ourense-santiago"
        vieja = "conv-ourense-santiago"
        sur = f"{lav}:ourense:bif-coto-da-torre"
        norte = f"{lav}:bif-a-grandeira:bif-conxo"
        directa = f"{lav}:bif-coto-da-torre:bif-a-grandeira"
        via = LineString([(0, 0), (1, 0)])
        muestras = {
            f"lines/{lav}.json": dict.fromkeys([sur, norte, directa], via),
            f"lines/{vieja}.json": {"convencional": via},
        }
        with patch("cotejo.segment_lines", side_effect=lambda doc: doc):
            for clave, tramo in (("068220081", sur), ("068220114", norte)):
                self.assertIsNone(geometria_de_rama(clave, [vieja], muestras, None))
                geo = geometria_de_rama(clave, [lav, vieja], muestras, None)
                self.assertEqual(list(geo.keys), [tramo])
            for clave in ("068220083", "068220111"):
                self.assertIsNone(geometria_de_rama(clave, [lav], muestras, None))
                geo = geometria_de_rama(clave, [lav, vieja], muestras, None)
                self.assertEqual(list(geo.keys), ["convencional"])
