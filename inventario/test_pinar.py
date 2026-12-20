"""Solo se acredita la doble vía si hay paso y continuidad en ambos enlaces."""

import json
from unittest import TestCase

from pyproj import Transformer
from shapely import Point
from shapely.ops import substring

import pinar
import travesia_madrid as madrid
from cotejo import por_pitis
from red import ROOT, Part, Section, checked_path, features, project

LONLAT = Transformer.from_crs(25830, 4326, always_xy=True).transform


def manifest(*geometrias):
    salida = {}
    for clave, coordenadas in geometrias:
        nombre, a, b = clave.split(":")
        linea = salida.setdefault(
            f"lines/{nombre}.json",
            {
                "line": {"id": nombre, "gauge_mm": 1668},
                "segments": [],
                "segment_features": {"features": []},
            },
        )
        props = dict(seq=len(linea["segments"]) + 1, line_id=nombre, from_node_id=a, to_node_id=b)
        linea["segments"].append(dict(id=clave, tracks=2, **props))
        linea["segment_features"]["features"].append(
            {
                "properties": props,
                "geometry": {
                    "type": "LineString",
                    "coordinates": [LONLAT(*p) for p in coordenadas],
                },
            }
        )
    return salida


class TestPinar(TestCase):
    @classmethod
    def setUpClass(cls):
        fuentes = json.loads((ROOT / "fuentes.json").read_bytes())
        v = features(fuentes, "tramos", "CODTRAMO")

        def eje(k):
            return project(v[k])

        def archivo(k):
            return checked_path(fuentes, k)

        cls.escape = pinar.las_matas(archivo, eje)
        contraste = pinar.pinar(archivo, eje)

        def parte(k, a, b, metros, hasta=None):
            seccion = Section(
                "adif", k, "100", a, b, metros, "1668", eje(k), contraste_ign=contraste[k]
            )
            return Part(seccion, a, b, 0, hasta or metros)

        cls.cha = parte(pinar.CHA, "17000", "97201", 6208, 2446)
        cls.pitis = parte(pinar.PITIS, "97100", "B9701", 12992)
        cls.pinar = parte(pinar.PINAR, "B9701", "10100", 1971)

    def test_continuidad_de_la_aguja_de_pinar_a_las_matas(self):
        self.assertEqual(self.escape.coords[0], pinar.AGUJA.coords[0])
        self.assertAlmostEqual(self.escape.length, 3916.44, places=2)
        self.assertTrue(self.escape.is_simple)

    def test_salida_por_el_mismo_anden(self):
        via = self.cha.section.contraste_ign
        antes = (via.coords[1], via.coords[0])
        resto = substring(self.cha.geometry, 1078 / 2446, 1, normalized=True)
        salida = list(via.coords) + list(resto.coords)

        def datos(pre, post):
            return manifest((madrid.CHAMARTIN, pre), (pinar.SALIDA, post))

        ok = por_pitis(self.cha, datos(antes, salida))
        self.assertEqual(ok[0], [(0, 2446)])
        self.assertEqual(ok[3]["aguja"], 10560524312)
        self.assertIsNone(por_pitis(self.cha, datos(antes[::-1], salida)))
        self.assertIsNone(por_pitis(self.cha, datos(antes, salida[1:])))
        self.assertIsNone(por_pitis(self.cha, datos(antes, self.cha.geometry.coords)))
        d = datos(antes, salida)
        d[f"lines/{pinar.LINEA}.json"]["line"]["gauge_mm"] = 1435
        self.assertIsNone(por_pitis(self.cha, d))

    def test_pinar_no_une_la_entrada_de_una_via_con_la_salida_de_otra(self):
        llegada = list(substring(self.pitis.geometry, 0, 11650 / 12992, normalized=True).coords)
        antes = self.pitis.section.contraste_ign
        despues = self.pinar.section.contraste_ign
        self.assertEqual(antes.coords[-1], despues.coords[0])
        llegada += list(antes.coords) + list(despues.coords[1:])
        x, y = pinar.AGUJA.coords[0]
        inicio = Point(x, y)
        distancia = inicio.distance(Point(llegada[-1]))
        t = 303.85 / distancia
        parada = (x + t * (llegada[-1][0] - x), y + t * (llegada[-1][1] - y))
        llegada.append(parada)

        def datos(inicio, aguja):
            return manifest(
                (pinar.ENTRADA, llegada), (pinar.CONTINUA, [inicio, aguja, (x - 10, y + 65)])
            )

        for parte in [self.pitis, self.pinar]:
            ok = por_pitis(parte, datos(parada, (x, y)))
            self.assertEqual(ok[0], [(0, parte.length)])
            self.assertEqual(ok[3]["aguja"], 2131478198)
            self.assertIsNone(por_pitis(parte, datos((parada[0] + 12, parada[1]), (x, y))))
            self.assertIsNone(por_pitis(parte, datos(parada, (x + 4, y))))
            d = datos(parada, (x, y))
            d[f"lines/{pinar.LINEA}.json"]["segments"][1]["tracks"] = 1
            self.assertIsNone(por_pitis(parte, d))
