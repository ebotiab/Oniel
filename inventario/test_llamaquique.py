"""Una parada en el túnel y dos haces distintos en Sanz Crespo."""

import json
from dataclasses import replace
from unittest import TestCase

from pyproj import Transformer
from shapely import Point
from shapely.ops import substring

import llamaquique as ast
from cotejo import por_llamaquique
from red import ROOT, Part, Section, checked_path, features, project

LONLAT = Transformer.from_crs(25830, 4326, always_xy=True).transform


def manifest(*geometrias):
    linea = {
        "line": {"id": ast.LINEA, "gauge_mm": 1668},
        "segments": [],
        "segment_features": {"features": []},
    }
    for i, (tramo, puntos) in enumerate(geometrias, 1):
        nombre, a, b = tramo.split(":")
        props = dict(seq=i, line_id=nombre, from_node_id=a, to_node_id=b)
        linea["segments"].append(dict(id=tramo, tracks=2, status="disponible", **props))
        linea["segment_features"]["features"].append(
            {
                "properties": props,
                "geometry": {"type": "LineString", "coordinates": [LONLAT(*p) for p in puntos]},
            }
        )
    return {f"lines/{ast.LINEA}.json": linea}


class TestAsturias(TestCase):
    @classmethod
    def setUpClass(cls):
        fuentes = json.loads((ROOT / "fuentes.json").read_bytes())
        secciones = features(fuentes, "tramos", "CODTRAMO")
        estaciones = features(fuentes, "dependencias", "COD_DEPEND")

        def archivo(k):
            return checked_path(fuentes, k)

        def eje(k):
            return project(secciones[k])

        dep = {k: project(estaciones[k]) for k in ("15218", "15410")}
        refs = ast.estaciones(archivo, eje, dep)
        cls.partes = {}
        for k, (a, b, desde, hasta, _) in ast.SECCIONES.items():
            s = Section("adif", k, "130", a, b, hasta, "1668", eje(k), contraste_ign=refs[k])
            cls.partes[k] = Part(s, a, b, desde, hasta)
        sur = eje(ast.SUR)
        t = refs[ast.SUR]
        cls.entrada = substring(sur, 0, sur.project(Point(t.coords[0]))).coords[:] + t.coords[:]
        cls.salida = refs[ast.NORTE].coords[:]
        fin = refs[ast.GIJON]
        llegada = eje(ast.GIJON)
        anterior = llegada.project(Point(fin.coords[0])) - 52
        cls.final = [
            llegada.interpolate(anterior).coords[0],
            *fin.coords[:-1],
            ast.PARADA_GIJON.coords[0],
        ]

    def test_anden_y_continuidad_en_ambos_extremos(self):
        datos = manifest((ast.PADRUN, self.entrada), (ast.OVIEDO, self.salida))
        for k in (ast.SUR, ast.NORTE):
            parte = self.partes[k]
            self.assertEqual(por_llamaquique(parte, datos)[0], [(0, parte.length)])
        discontinuo = manifest((ast.PADRUN, self.entrada[:-1]), (ast.OVIEDO, self.salida))
        for k in (ast.SUR, ast.NORTE):
            self.assertIsNone(por_llamaquique(self.partes[k], discontinuo))

    def test_un_hueco_anterior_al_tunel_no_queda_cubierto_por_el_anden(self):
        datos = manifest((ast.PADRUN, self.entrada[-5:]), (ast.OVIEDO, self.salida))
        self.assertIsNone(por_llamaquique(self.partes[ast.SUR], datos))

    def test_la_calzada_y_la_parada_de_gijon(self):
        parte = self.partes[ast.GIJON]
        datos = manifest((ast.CALZADA, self.final))
        self.assertEqual(por_llamaquique(parte, datos)[0], [(0, 1951)])
        anterior = replace(parte, a="15400", b="15401", start=0, end=2440)
        self.assertIsNone(por_llamaquique(anterior, datos))
        for fin in (self.final[:-1], self.final[::-1], self.final[1:]):
            self.assertIsNone(por_llamaquique(parte, manifest((ast.CALZADA, fin))))

    def test_descarta_via_estrecha_y_tramo_sin_servicio(self):
        parte = self.partes[ast.GIJON]
        datos = manifest((ast.CALZADA, self.final))
        linea = datos[f"lines/{ast.LINEA}.json"]
        linea["line"]["gauge_mm"] = 1000
        self.assertIsNone(por_llamaquique(parte, datos))
        linea["line"]["gauge_mm"] = 1668
        linea["segments"][0]["status"] = "cerrado"
        self.assertIsNone(por_llamaquique(parte, datos))
