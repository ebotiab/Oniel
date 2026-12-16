"""El orden de trabajo no decide las circulaciones ni altera la medición."""

import sys
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from ejes import Axis
from expedientes import boundaries
from horarios import ROOT
from preparacion import classify, geometry, groups, summary
from red import Network


class PreparationTests(unittest.TestCase):
    def test_inversiones_salidas_y_trenes_sin_parada(self):
        part = SimpleNamespace(key="a-b", a="a", b="b")
        axis = SimpleNamespace(stations=("b", "a"), steps=[SimpleNamespace(part=part)])
        expected = {
            "ida": {"paradas": ["ext", "b", "ext"], "tramos": [("a-b", 1), ("a-b", -1)]},
            "vuelta": {"paradas": ["b", "a", "b"], "tramos": [("a-b", -1), ("a-b", 1)]},
            "paso": {"paradas": ["x", "y"], "tramos": [("a-b", -1)]},
            "otro": {"paradas": ["a", "b"], "tramos": [("a-b", 1), ("fuera", 1), ("a-b", -1)]},
        }
        calls, exits, turns, without = boundaries(axis, expected, expected)
        self.assertEqual(calls["b"], {"ida", "vuelta", "otro"})
        self.assertEqual(exits, {("b", "ext"): {"ida"}})
        self.assertEqual(turns, {"b": {"ida"}, "a": {"vuelta"}})
        self.assertEqual(without, {"paso"})

    def test_control_sobre_los_pendientes_y_los_nuevos(self):
        planned = [{"familia": "litoral", "ejes": "620 630", "control": "R16 y R17"}]
        axes = {"620", "630", "031"}
        result = list(groups(planned, axes, {"620", "031"}))
        self.assertEqual(result[0], ("litoral", ["620"], "R16 y R17"))
        self.assertEqual(result[1][1], ["031"])
        for bad in ["620 620", "621"]:
            with self.assertRaisesRegex(ValueError, "desconocido o repetido"):
                list(groups([{**planned[0], "ejes": bad}], axes, set()))
        with self.assertRaisesRegex(ValueError, "repetida"):
            list(groups(planned * 2, axes, axes))

    def test_tramo_y_circulacion_de_ida_y_vuelta_se_cuentan_una_vez(self):
        data = {"recorridos_por_sentido": {"x": (1, 1)}, "tramos_con_iguales_extremos": []}
        tested = {k: (data, {"x"}, {"a"}) for k in ("620", "compartido")}
        (row,) = summary(
            [("Tortosa", list(tested), "R16")],
            tested,
            SimpleNamespace(parts={"x": SimpleNamespace(length=123)}),
        )
        self.assertEqual(row[2:5], (1, 123, 1))

    def test_lectura_inversa_y_parada_de_campredo(self):
        g = Network.read({"65400", "65401", "65402", "65411", "71500"})
        from ejes import axis, read_table

        axes = {r["id"]: axis(g, r) for r in read_table("ejes") if r["id"] in {"620", "630", "206"}}
        file = ROOT / "originales/tramos_2026-12-16.geojson.gz"
        a, b = (leg.part.key for leg in axes["620"].steps)
        self.assertEqual(a.split(":")[0], b.split(":")[0])
        services = {"tren": {"tramos": [[a, 1], [a, -1], [b, -1]]}}
        with patch.object(sys, "path", [str(ROOT.parent / "backend/src"), *sys.path]):
            results = {k: (r, p, t) for k, r, p, t in classify(axes, services, {}, file)}
            data, parts, trains = results["620"]
            self.assertEqual((len(parts), trains), (2, {"tren"}))
            self.assertEqual(data["recorridos_por_sentido"], {a: (1, 1), b: (0, 1)})
            self.assertEqual(data["lector"]["secciones"], ["036200010"])
            self.assertEqual(len(results["630"][0]["lector"]["secciones"]), 3)
            self.assertIn("otro gestor", results["206"][0]["revisar"])
            r = geometry(
                Axis(
                    "inverso",
                    "MD",
                    "sentido inverso",
                    tuple(x.reverse() for x in axes["630"].steps[::-1]),
                    "renfe",
                ),
                file,
            )
            self.assertEqual(
                r["longitud_en_planta_m"], results["630"][0]["lector"]["longitud_en_planta_m"]
            )
