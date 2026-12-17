"""Separación de plataformas en el acceso provisional a València."""

import json
import unittest

from shapely import LineString, Point

from horarios import ROOT
from red import checked_path, features, project
from valencia import cross, diversions, junction, split_at


class Valencia(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        records = json.loads((ROOT / "fuentes.json").read_bytes())
        deps = features(records, "dependencias", "COD_DEPEND")
        sections = features(records, "tramos", "CODTRAMO")
        cls.original = {
            k: project(sections[k]) for k in ("130440010", "130400115", "033000285", "036000009")
        }
        cls.points = {k: project(deps[k]) for k in ("A0320", "A6420", "A6422", "B0323")}
        cls.vias = diversions(
            lambda key: checked_path(records, key), cls.original.__getitem__, cls.points
        )

    def test_sentido_de_las_agujas(self):
        b = self.vias["130440010"]
        self.assertEqual(b.coords[0], self.vias["036000007"].coords[-1])
        self.assertEqual(b.coords[0], self.vias["036000009"].coords[0])
        self.assertEqual(b.coords[-1], self.vias["130400115"].coords[-1])
        self.assertEqual(b.coords[-1], self.vias["130400117"].coords[0])
        self.assertEqual(self.points["A6422"], Point(b.coords[0]))
        self.assertEqual(self.points["B0323"], Point(b.coords[-1]))
        junction(b.reverse())
        for branch in (b, self.original["130440010"].reverse()):
            with self.assertRaises(ValueError):
                junction(branch)

    def test_por_el_canal(self):
        self.assertEqual(self.vias["033000285"].coords[-1], self.vias["033000295"].coords[0])
        self.assertEqual(self.vias["036000005"].coords[-1], self.vias["036000007"].coords[0])
        self.assertEqual(self.vias["130400117"].coords[-1], self.vias["130400130"].coords[0])
        cross(self.vias["033000285"], 4370180, 725188, 725196)
        for key in ("130400117", "036000007"):
            with self.assertRaises(ValueError):
                cross(self.vias[key], 4370180, 725188, 725196)

    def test_limites_ambiguos(self):
        with self.assertRaises(ValueError):
            split_at(self.vias["036000005"], self.points["B0323"])
        with self.assertRaises(ValueError):
            cross(LineString([(725000, 4370180), (725010, 4370180)]), 4370180, 725000, 725010)
