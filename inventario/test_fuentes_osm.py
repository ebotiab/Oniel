"""Procedencia de las consultas cartográficas de OpenStreetMap."""

import gzip
import json
import unittest

from red import ROOT, checked_path


class FuentesOSM(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fuentes = json.loads((ROOT / "fuentes.json").read_bytes())

    def test_cada_huella_de_descarga_identifica_una_respuesta(self):
        origenes = {}
        for nombre, ficha in self.fuentes.items():
            if not nombre.startswith("osm-") or "sha256_descarga" not in ficha:
                continue
            with self.subTest(nombre):
                huella = ficha["sha256_descarga"]
                self.assertRegex(huella, "^[a-f0-9]{64}$")
                self.assertEqual(origenes.setdefault(huella, ficha["origen"]), ficha["origen"])

    def test_los_elementos_archivados_omiten_datos_de_cuenta(self):
        for nombre, ficha in self.fuentes.items():
            if not nombre.startswith("osm-") or not ficha["archivo"].endswith(".json.gz"):
                continue
            with self.subTest(nombre):
                archivo = checked_path(self.fuentes, nombre)
                contenido = json.loads(gzip.decompress(archivo.read_bytes()))
                if isinstance(contenido, dict):
                    for elemento in contenido.get("elements", ()):
                        self.assertTrue({"user", "uid"}.isdisjoint(elemento))

    def test_descargas_de_las_dos_cabeceras_de_alacant(self):
        # Cuerpos de las dos respuestas antes de retirar los datos de cuenta.
        for via, tramo, original in (
            (2, 249579877, "539ca9331b54a614cb09ee076eba5862510659d935c6b6b2ac64fb68a59b63c5"),
            (5, 1174628807, "d5f9f40e0ac4b0fb593a12c56714e30a138ff759f7b8345bf4e0f7469a672988"),
        ):
            with self.subTest(via):
                nombre = f"osm-alacant-via-{via}"
                ficha = self.fuentes[nombre]
                self.assertEqual(ficha["sha256_descarga"], original)
                self.assertEqual(
                    ficha["origen"], f"https://api.openstreetmap.org/api/0.6/way/{tramo}/full.json"
                )
                self.assertEqual(
                    ficha["ficha"], f"https://www.openstreetmap.org/way/{tramo}/history"
                )
                archivo = checked_path(self.fuentes, nombre)
                elementos = json.loads(gzip.decompress(archivo.read_bytes()))["elements"]
                self.assertEqual([x["id"] for x in elementos if x["type"] == "way"], [tramo])
