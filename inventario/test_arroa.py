"""La parada de Arroa sale del cuadro de la E1 y no se deduce."""

import json
import unittest
from collections import Counter
from dataclasses import replace
from datetime import date
from pathlib import Path

from arroa import ARROA, completar, estacion
from contraste_horario import avisos_e1
from horarios import read_trains
from recorte_e1 import NAVIDAD, comprobar

ROOT = Path(__file__).parent


class Arroa(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fuente = json.loads((ROOT / "fuentes.json").read_text())["euskotren"]
        cls.trenes, cls.paradas, cls.errores = read_trains(
            "euskotren", ROOT / cls.fuente["archivo"]
        )

    def test_la_edicion_del_24_cubre_todos_los_dias(self):
        self.assertFalse(self.errores)
        comprobar(self.trenes, self.paradas, NAVIDAD)
        dias = Counter(d for t in self.trenes for d in t.dates)
        self.assertEqual((len(dias), dias.total()), (39, 2072))
        self.assertEqual((dias[date(2027, 1, 5)], dias[date(2027, 1, 6)]), (66, 32))
        ficha = {"source_id": "euskotren-e1-gtfs", "sha256": self.fuente["sha256"]}
        self.assertEqual(avisos_e1({"datasets": [ficha | {"calendar_limits": []}]}), {})
        hueco = {"start": "2027-01-08", "end": "2027-01-08", "kind": "unavailable"}
        with self.assertRaisesRegex(ValueError, "Euskotren"):
            avisos_e1({"datasets": [ficha | {"calendar_limits": [hueco]}]})

    def test_solo_se_añade_la_parada_que_falta(self):
        nuevos = list(completar(self.trenes))
        cambios = [(a, b) for a, b in zip(self.trenes, nuevos, strict=True) if a != b]
        self.assertEqual(sum(len(a.dates) for a, _ in cambios), 587)
        for a, b in cambios:
            (extra,) = set(b.calls) - set(a.calls)
            self.assertEqual((extra.stop, extra.arrival % 3600), (ARROA, 33 * 60))
            self.assertEqual(tuple(c for c in b.calls if c != extra), a.calls)
            self.assertEqual(a.dates, b.dates)

    def test_se_detiene_si_el_tren_no_figura_en_el_cuadro(self):
        tren = next(a for a, b in zip(self.trenes, completar(self.trenes), strict=True) if a != b)
        i = [estacion(c.stop) for c in tren.calls].index("2604")
        tarde = [
            replace(c, arrival=c.arrival + 60, departure=c.departure + 60) if j == i else c
            for j, c in enumerate(tren.calls)
        ]
        with self.assertRaisesRegex(ValueError, "cuadro"):
            list(completar([replace(tren, calls=tuple(tarde))]))


if __name__ == "__main__":
    unittest.main()
