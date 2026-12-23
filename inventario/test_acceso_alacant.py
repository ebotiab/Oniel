"""Una única vía de entrada y salida entre la aguja y la topera de Alacant."""

from types import SimpleNamespace
from unittest import TestCase

import shapely
from pyproj import Transformer
from shapely import Point
from shapely.geometry import mapping

import acceso_alacant as al
from albacete import ALACANT
from cotejo import contrast, matches
from ejes import corridors, read_table
from itinerarios import itinerary, read_rules
from red import Network


class ViaCinco(TestCase):
    @classmethod
    def setUpClass(cls):
        claves = {k for v in read_table("ejes") for k in v["secuencia"].split()[::2]}
        cls.red = Network.read(claves)
        cls.ejes = corridors(cls.red)

    def test_un_solo_acceso_para_los_tres_ejes_en_los_dos_sentidos(self):
        for a, b in [(al.AGUJA, "60911"), ("60911", al.AGUJA)]:
            (paso,) = self.ejes["336"].cut(a, b)
            self.assertEqual(paso.part.length, 563)
            self.assertEqual((paso.origin, paso.destination), (a, b))
            for eje in ("330", "300-sur"):
                (otro,) = self.ejes[eje].cut(a, b)
                self.assertIs(paso.part, otro.part)
            self.assertEqual(paso.part.section.key, ALACANT)
        rama, comun = self.ejes["336"].cut("B6405", "60911")
        self.assertEqual(rama.part.length, 1995)
        self.assertEqual(rama.part.section.key, al.ENTRADA)
        self.assertEqual(self.red.sections[ALACANT].length, 3667)
        self.assertLess(
            Point(rama.part.geometry.coords[-1]).distance(Point(comun.part.geometry.coords[0])), 0.5
        )

        # La geometría es la de entrada, aunque la 336 la recorre de salida.
        (salida,) = self.ejes["336"].cut("60911", al.AGUJA)
        a_lonlat = Transformer.from_crs(25830, 4326, always_xy=True).transform
        geometria = shapely.transform(salida.part.geometry, a_lonlat, interleaved=False)
        ident = "valencia-xativa-alicante:aguja-alicante-iberica:alicante-terminal"
        tramo = dict(
            id=ident,
            seq=1,
            line_id="valencia-xativa-alicante",
            from_node_id=al.AGUJA,
            to_node_id="alicante-terminal",
        )
        ficha = {
            "line": {"id": "alicante-elx-murcia", "gauge_mm": 1668},
            "segments": [tramo],
            "segment_features": {
                "features": [{"properties": tramo, "geometry": mapping(geometria)}]
            },
        }

        def medir():
            (registro,) = contrast(
                {"336": SimpleNamespace(steps=[salida])},
                {"lines/alicante-elx-murcia.json": ficha},
                {"336": matches()["336"]},
            )
            return registro

        registro = medir()
        self.assertEqual(registro["referencias"], [ident])
        self.assertEqual(registro["intervalos"], [(ALACANT, 3104, 3667)])
        tramo["id"] = "alicante-elx-murcia:alicante-terminal:bif-alacant"
        self.assertEqual(medir()["medidos"], 0)

    def test_el_tren_entre_valencia_y_murcia_entra_y_sale_de_la_terminal(self):
        reglas = read_rules()
        for clase, sec in [
            ("MD", ["61200", "60911", "65000"]),
            ("IC", ["61307", "61200", "60911", "65000"]),
        ]:
            for paradas in [sec, sec[::-1]]:
                viaje, motivo = itinerary(self.ejes, reglas, clase, paradas, "renfe")
                self.assertEqual(motivo, "asignado")
                (i, llegada), (j, salida) = [
                    (i, p) for i, p in enumerate(viaje) if "60911" in (p.origin, p.destination)
                ]
                self.assertEqual(j, i + 1)
                self.assertEqual((llegada.origin, llegada.destination), (al.AGUJA, "60911"))
                self.assertEqual((salida.origin, salida.destination), ("60911", al.AGUJA))
                self.assertIs(llegada.part, salida.part)
                self.assertEqual(sum(p.part is llegada.part for p in viaje), 2)
