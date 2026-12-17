"""Ningún aviso debe asignar un servicio al tramo más próximo por sí solo."""

import unittest
from datetime import datetime

from shapely import LineString

from barrido import MADRID, candidates, locate, samples, select
from red import TO_GRID


class Barrido(unittest.TestCase):
    def test_la_tabla_crece_y_la_hora_es_utc(self):
        data = {
            "o": ["00401", "00402"],
            "s": ["A", "B"],
            "r": [[0, 1], [1, 0]],
            "p": {"13-00": [[4000000, -300000, 0]], "23-05": [None, [4040000, -310000, 4]]},
        }
        a, b = list(samples(data, "2026-12-16"))
        self.assertEqual(
            a, ((datetime(2026, 12, 16, 14, tzinfo=MADRID), "00401", "A", "B"), (-3, 40))
        )
        self.assertEqual(
            b, ((datetime(2026, 12, 17, 0, 5, tzinfo=MADRID), "00402", "B", "A"), (-3.1, 40.4))
        )
        data["p"]["23-05"].append(None)
        with self.assertRaises(ValueError):
            list(samples(data, "2026-12-16"))

    def test_numero_compartido_no_une_servicios_y_la_madrugada_se_separa(self):
        base = {
            "operador": "renfe",
            "ámbito": "MD",
            "tramos": [["01234:0-100", 1]],
            "paradas": ["1", "2"],
            "calendario": {"11223": "2026-12-15/2026-12-17"},
        }
        patterns = {
            "a": base,
            "b": base | {"paradas": ["2", "1"]},
            "c": base | {"ámbito": "otra LD en estudio"},
        }
        day = datetime(2026, 12, 16, 10, tzinfo=MADRID)
        wanted = candidates(patterns, {"2026-12-16"})
        self.assertEqual(select(patterns, wanted, day, "11223", "1", "2"), ("a", None))
        self.assertEqual(select(patterns, wanted, day, "11223", "2", "1"), ("b", None))
        self.assertIsNone(select(patterns, wanted, day, "11223", "2", "3")[0])
        self.assertIsNone(select(patterns, wanted, day.replace(hour=1), "11223", "1", "2")[0])
        patterns["d"] = dict(base)
        self.assertIsNone(
            select(patterns, candidates(patterns, {"2026-12-16"}), day, "11223", "1", "2")[0]
        )

    def test_dos_ejes_dentro_del_margen_no_se_deciden_por_distancia(self):
        x, y = TO_GRID(-3, 40)
        line = LineString([(x - 100, y), (x + 100, y)])
        other = LineString([(x - 100, y + 8), (x + 100, y + 8)])
        point = [(-3, 40)]
        self.assertEqual(list(locate([line], point))[0][0][0], 0)
        self.assertEqual(
            list(locate([line, other], point)), [(None, "varios tramos a diez metros")]
        )
        self.assertEqual(list(locate([line], [(-3, 41)])), [(None, "fuera del margen")])
