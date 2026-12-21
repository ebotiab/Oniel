"""Controles de las posiciones que se pueden atribuir a una vía concreta."""

import json
from types import SimpleNamespace
from unittest import TestCase

from shapely import LineString, Point, STRtree
from verificar import BASE, cerca, filas


def lineas(*cotas):
    datos = [
        SimpleNamespace(key=f"tramo-{i}", path=LineString([(0, y), (1000, y)]))
        for i, y in enumerate(cotas)
    ]
    return datos, STRtree([p.path for p in datos])


class Distancias(TestCase):
    def test_desempate_con_toda_la_red(self):
        punto = Point(200, 2)
        self.assertEqual(cerca(punto, *lineas(0, 90)), ("tramo-0", 200, 2))
        self.assertIsNone(cerca(punto, *lineas(0, 90, 7)))
        self.assertIsNone(cerca(punto, *lineas(0, 82)))

    def test_no_asigna_una_posicion_alejada(self):
        self.assertIsNone(cerca(Point(200, 11), *lineas(0)))
        self.assertIsNone(cerca(Point(200, 520), *lineas(0)))

    def test_los_accesos_comunes_de_villallana_no_cuentan(self):
        tramo = SimpleNamespace(key="061300170", path=LineString([(0, 0), (8000, 0)]))
        arbol = STRtree([tramo.path])
        self.assertIsNone(cerca(Point(3600, 1), [tramo], arbol))
        self.assertIsNotNone(cerca(Point(4200, 1), [tramo], arbol))
        self.assertIsNone(cerca(Point(6950, 1), [tramo], arbol))

    def test_filas_completas_y_coordenadas_distintas(self):
        resultado = json.loads((BASE / "contraste.json").read_bytes())
        muestras = list(filas(BASE))
        self.assertEqual(sum(resultado["filas"].values()), len(muestras))
        self.assertEqual(len(muestras), 5908)
        puntos = {(z, h.date(), n, x, y) for z, h, n, x, y in muestras}
        self.assertLessEqual(sum(resultado["posiciones"].values()), len(puntos))
        vistos = set()
        for v in resultado["circulaciones"]:
            clave = v["lugar"], v["fecha"], v["numero"]
            self.assertNotIn(clave, vistos)
            vistos.add(clave)
            if v["resultado"].startswith("132 hacia"):
                self.assertEqual({k for _, k, _, _ in v["puntos"]}, {"061320010", "061320020"})
