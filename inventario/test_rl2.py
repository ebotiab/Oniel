"""Las dos descargas del día conservan los días anteriores y las salidas de verano."""

import json
import tempfile
import unittest
from dataclasses import replace
from datetime import date
from pathlib import Path

from horarios import ROOT, Call, earlier_runs, read_trains
from rl2 import compare, read_days, report, time_tables, union_issued, verify_pdf


class RelevoRL2(unittest.TestCase):
    def test_conciliacion_independiente_por_viaje(self):
        feeds = json.loads((ROOT / "fuentes.json").read_text())
        a, b = (read_trains("fgc", ROOT / feeds[k]["archivo"])[0] for k in ("fgc-1041", "fgc"))
        self.assertEqual(sum(len(t.dates) for t in earlier_runs(a, b)), 3280)
        altered = [replace(a[0], calls=a[0].calls[1:]), *a[1:]]
        with self.assertRaisesRegex(ValueError, "itinerario"):
            earlier_runs(altered, b)
        self.assertRaises(ValueError, earlier_runs, a[1:], b)

    def test_se_conservan_solo_los_cinco_dias_anteriores_sin_duplicar(self):
        feeds = json.loads((ROOT / "fuentes.json").read_text())
        old, latest = [ROOT / feeds[k]["archivo"] for k in ("fgc-1041", "fgc")]
        with tempfile.TemporaryDirectory() as folder:
            dest = Path(folder) / "dos.zip"
            current = union_issued(old, latest, dest)
            self.assertEqual(current["trenes_día"], 3280)
            self.assertEqual(current["días"], 387)
            with self.assertRaisesRegex(ValueError, "Cambio|orden"):
                union_issued(latest, old, dest)

    def test_los_diecisiete_dias_comunes_coinciden(self):
        actual = report()
        self.assertEqual(
            actual["solapamiento"],
            {
                "desde": "2026-12-15",
                "hasta": "2026-12-31",
                "iguales": 148,
                "retirados": 0,
                "añadidos": 0,
            },
        )
        optional = set(actual["paradas_facultativas_cuadro_2026"])
        self.assertEqual(len(optional), 12)
        self.assertEqual(optional & {"LE", "VB", "RM", "BG", "TP", "PS"}, set())
        self.assertEqual(actual["anterior"]["trenes_día"], 188)
        current = actual["vigente"]
        self.assertEqual(current["hasta"], "2027-12-31")
        self.assertEqual(current["días_por_número_de_trenes"], {4: 50, 6: 70, 10: 262})
        self.assertEqual(current["trenes_día"], 3240)
        self.assertFalse(current["sin_servicio"])

    def test_no_desaparecen_los_sabados_de_verano(self):
        source = json.loads((ROOT / "fuentes.json").read_text())["fgc"]
        days = read_days(ROOT / source["archivo"])
        matches = [
            day
            for day, entries in days.items()
            if any(
                c[0].departure == 17 * 3600 + 14 * 60 and c[0].stop.startswith("LE")
                for c in entries
            )
        ]
        self.assertEqual(len(matches), 7)
        self.assertTrue(all(d.weekday() == 5 for d in matches))
        self.assertEqual((min(matches), max(matches)), (date(2027, 7, 3), date(2027, 8, 14)))
        self.assertTrue(all(len(days[d]) == 4 for d in matches))

    def test_distingue_las_repeticiones_y_los_permisos(self):
        day = date(2027, 1, 1)
        a = (Call("LE1", 1, 1, True, False),)
        b = (Call("LE1", 1, 1, True, True),)
        report = compare({day: [a, a]}, {day: [a, b]})["solapamiento"]
        self.assertEqual((report["iguales"], report["añadidos"], report["retirados"]), (1, 1, 1))
        with self.assertRaisesRegex(ValueError, "Sin días comunes"):
            compare({day: [a]}, {date(2026, 1, 1): [b]})

    def test_minutos_de_salida_y_maquetacion(self):
        with self.assertRaisesRegex(ValueError, "Número"):
            time_tables("Dissabtes\n" + "10:00 " * 7)
        with self.assertRaisesRegex(ValueError, "maquetación"):
            time_tables("Dissabtes\n" + "10:00 " * 17)
        calls = (Call("PS1", 51, 65, True, False), Call("LE1", 120, 120, False, True))
        report = verify_pdf({date(2027, 1, 1): [calls]}, {"cuadro": ((1, (1, 2)),)})
        self.assertEqual(report["días_por_cuadro"], {"cuadro": 1})
        self.assertFalse(report["salidas_fuera_del_cuadro"])
