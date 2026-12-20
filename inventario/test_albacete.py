"""Anchos oficiales y cabeceras de la 042 y de la 300."""

import gzip
import json
import unittest

from shapely import LineString, Point

from albacete import LINEAS, comprobar_ancho, referencia, via_cinco
from cotejo import LineGeometry, intervals
from red import ROOT, Network


class Plataformas(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.secciones = Network.read(set()).sections
        fuente = json.loads((ROOT / "fuentes.json").read_bytes())["ign-albacete-anchos"]
        cls.anchos = json.loads(gzip.decompress((ROOT / fuente["archivo"]).read_bytes()))

    def test_se_conserva_la_longitud_de_adif_y_se_contrasta_la_via_completa(self):
        for k in LINEAS:
            s = self.secciones[k]
            via = s.contraste_ign
            linea = LineGeometry([], comunes=[("solo", via)])
            tramos, ids, _ = intervals(via, s.length, linea)
            self.assertEqual(ids, ["solo"])
            self.assertEqual(tramos, [(0, s.length)])
        en_albacete = self.secciones["130420020"].contraste_ign.coords[-1]
        salida = self.secciones["130420030"].contraste_ign.coords[0]
        self.assertLess(Point(en_albacete).distance(Point(salida)), 0.1)

    def test_los_dos_sentidos_de_la_042_se_reunen_tras_el_paso_elevado(self):
        s = self.secciones["130420010"]
        este = s.contraste_ign
        oeste = s.path
        self.assertGreater(este.interpolate(1600).distance(oeste), 70)
        self.assertLess(este.interpolate(3500).distance(oeste), 0.1)
        self.assertAlmostEqual(este.length - oeste.length, 13, delta=2)
        self.assertEqual(len(self.anchos), 197)

    def test_no_se_acepta_el_enlace_vecino_de_otro_ancho(self):
        a, b = "FFCC_TR20000000039", "FFCC_TR20000000479"
        for k, mm in [(a, 1668), (b, 1435)]:
            comprobar_ancho(self.anchos[k], k, mm)
            with self.assertRaisesRegex(ValueError, "ancho"):
                comprobar_ancho(self.anchos[k], k, 1435 if mm == 1668 else 1668)
        with self.assertRaisesRegex(ValueError, "ancho"):
            comprobar_ancho(self.anchos[a], b, 1668)
        with self.assertRaisesRegex(ValueError, "respuesta"):
            comprobar_ancho(dict(self.anchos[b], gml=""), b, 1435)

    def test_no_se_confunden_las_dos_vias_entre_albacete_y_chinchilla(self):
        av = self.secciones["130420030"].contraste_ign
        conv = self.secciones["033000186"]
        # La geometría V68 de la 300 se acerca a la 042 en la parte central.
        centro = conv.path.interpolate(10000)
        self.assertLess(centro.distance(av), 10)
        self.assertGreater(centro.distance(conv.contraste_ign), 150)
        vecina = LineGeometry([], comunes=[("solo", av)])
        spans, _, _ = intervals(conv.contraste_ign, conv.length, vecina)
        self.assertFalse(any(a <= 10000 < b for a, b in spans))

    def test_rechaza_un_salto_o_una_cabecera_ajena(self):
        a = LineString([(0, 0), (100, 0)])
        b = LineString([(101, 0), (150, 0)])
        with self.assertRaisesRegex(ValueError, "salto"):
            referencia(a, [a, b], 100)
        with self.assertRaisesRegex(ValueError, "topera"):
            referencia(a, [a], 100, Point(100, 50))

    def test_el_tramo_comun_de_la_300_y_330_termina_en_la_via_cinco(self):
        seccion = self.secciones["033300055"]
        self.assertEqual(LINEAS[seccion.key], "valencia-xativa-alicante")
        self.assertEqual(seccion.length, 3667)
        via = seccion.contraste_ign
        self.assertAlmostEqual(via.length, 3787.669, delta=0.1)
        self.assertLess(Point(seccion.path.coords[0]).distance(Point(via.coords[0])), 0.1)
        self.assertGreater(Point(via.coords[-1]).distance(Point(seccion.path.coords[-1])), 112)
        via2 = self.secciones["130420110"].contraste_ign
        self.assertGreater(Point(via.coords[-1]).distance(Point(via2.coords[-1])), 10)

    def test_una_via_de_ancho_estandar_no_sustituye_a_la_de_regionales(self):
        fuentes = json.loads((ROOT / "fuentes.json").read_bytes())

        def otra_via(k):
            nombre = "osm-alacant-via-2" if k == "osm-alacant-via-5" else k
            return ROOT / fuentes[nombre]["archivo"]

        s = self.secciones["033300055"].path
        with self.assertRaisesRegex(ValueError, "topera"):
            via_cinco(otra_via, s)
        with self.assertRaisesRegex(ValueError, "entrada y el final"):
            via_cinco(lambda k: ROOT / fuentes[k]["archivo"], s.reverse())
