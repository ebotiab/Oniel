"""Calendario y hora civil en el trayecto transfronterizo de CP."""

import io
import unittest
from datetime import date
from zipfile import ZipFile

from contraste_horario import public_calls
from raiano import (
    BORDER,
    ELVAS,
    ENTRONCAMENTO,
    FROM_BORDER,
    TO_BORDER,
    expected,
    facts,
    madrid,
)
from recorte_cp import build


class RegionalRaiano(unittest.TestCase):
    def test_cambio_de_hora_y_fiestas(self):
        trains = expected(facts())
        self.assertEqual(set(trains), {"481", "482", "485", "486"})
        self.assertEqual(sum(len(days) for days, _ in trains.values()), 1454)
        self.assertEqual(
            {n for n, (d, _) in trains.items() if date(2026, 12, 25) in d}, {"485", "486"}
        )
        for day in (date(2026, 12, 24), date(2026, 12, 26), date(2027, 3, 28), date(2027, 10, 31)):
            self.assertTrue(all(day in d for d, _ in trains.values()))
            self.assertEqual(madrid(day, "13:24:30"), 14 * 3600 + 24 * 60 + 30)
        self.assertEqual(
            trains["482"][1][1],
            ("37610", 14 * 3600 + 24 * 60 + 30, 14 * 3600 + 25 * 60 + 30, True, True),
        )
        self.assertEqual(
            trains["485"][1][1], ("37606", 17 * 3600 + 31 * 60, 17 * 3600 + 31 * 60, False, True)
        )

    def test_no_oculta_paradas_de_otra_linea(self):
        stops = [("37606", 1, 1, True, False), ("94_57497", 2, 2, True, True)]
        self.assertEqual([s[0] for s in public_calls(stops)], ["37606", "37610"])
        with_terminal = [*stops, ("94_34009", 4, 4, True, True)]
        self.assertEqual(public_calls(with_terminal), public_calls(stops))
        self.assertEqual(public_calls(with_terminal[::-1]), public_calls(stops[::-1]))
        point = ("94_57604", 2, 2, False, False)
        self.assertEqual(public_calls([stops[0], point, *stops[1:]]), public_calls(stops))
        stops.append(("otra", 3, 3, False, True))
        self.assertEqual(public_calls(stops), stops)

    def test_se_retira_solo_el_punto_horario_en_la_edicion_del_22(self):
        before = facts(edition="20261219")
        current = facts()
        self.assertEqual(expected(before), expected(current))
        self.assertEqual({e["tren"] for e in before if e["paso_frontera_pt"]}, {"481", "482"})
        self.assertFalse(any(e["paso_frontera_pt"] for e in current))
        with self.assertRaises(ValueError):
            facts(edition="20261220")

    def test_falla_ante_uso_de_hora_portuguesa_en_badajoz(self):
        rows = facts()
        rows[0]["badajoz_es"] = "11:55:00"
        with self.assertRaisesRegex(ValueError, "Horas incompatibles"):
            expected(rows)

    def test_seleccion_con_hora_peninsular_sin_parada_en_la_frontera(self):
        archive = io.BytesIO()
        with ZipFile(archive, "w") as z:
            z.writestr(
                "stops.txt",
                f"stop_id,stop_lat,stop_lon\n{BORDER},38,-7\n{ELVAS},39,-7\n{ENTRONCAMENTO},39,-8\n",
            )
            z.writestr(
                "trips.txt",
                "trip_short_name,route_id,trip_id,service_id,trip_headsign\n"
                f"481,{TO_BORDER},ida,1,Badajoz\n"
                f"482,{FROM_BORDER},vuelta,2,Entroncamento\n"
                f"481,{TO_BORDER},ida2,3,Badajoz\n",
            )
            z.writestr(
                "calendar.txt",
                "service_id,start_date,end_date\n1,20261213,20261224\n2,20261213,20261224\n3,20261226,20271211\n",
            )
            z.writestr(
                "stop_times.txt",
                "trip_id,stop_id,arrival_time,departure_time,pickup_type,drop_off_type\n"
                f"ida,{ENTRONCAMENTO},09:06:00,09:06:00,0,0\n"
                f"vuelta,{ENTRONCAMENTO},15:55:00,15:55:00,0,0\n"
                f"ida,{BORDER},11:50:00,11:50:00,0,0\n"
                f"vuelta,{BORDER},13:14:00,13:14:00,0,0\n"
                f"ida2,{ENTRONCAMENTO},09:06:00,09:06:00,0,0\n"
                f"ida2,{ELVAS},11:39:00,11:40:00,0,0\n"
                f"ida2,{BORDER},11:50:00,11:50:00,0,0\n"
                f"ida,{ELVAS},11:39:00,11:40:00,0,0\n"
                f"vuelta,{ELVAS},13:24:30,13:25:30,0,0\n",
            )
        subset = build(
            archive, [f for f in facts(edition="20261219") if f["tren"] in {"481", "482"}]
        )
        self.assertEqual(
            [s[0] for s in subset["stops"][1:]], ["37606", ELVAS, ENTRONCAMENTO, BORDER]
        )
        self.assertEqual(
            [x[-2:] for x in subset["calendar"][1:]],
            [["20261213", "20261224"], ["20261226", "20271211"], ["20261213", "20261224"]],
        )
        self.assertEqual(
            [s[1:] for s in subset["stop_times"][1:5]], [s[1:] for s in subset["stop_times"][5:9]]
        )
        self.assertEqual(
            subset["stop_times"][1:5] + subset["stop_times"][9:],
            [
                ["ida", "10:06:00", "10:06:00", ENTRONCAMENTO, 1, "0", "0"],
                ["ida", "12:39:00", "12:40:00", ELVAS, 2, "0", "0"],
                ["ida", "12:50:00", "12:50:00", BORDER, 3, "1", "1"],
                ["ida", "12:55:00", "12:55:00", "37606", 4, "1", "0"],
                ["vuelta", "14:09:00", "14:09:00", "37606", 1, "0", "1"],
                ["vuelta", "14:14:00", "14:14:00", BORDER, 2, "1", "1"],
                ["vuelta", "14:24:30", "14:25:30", ELVAS, 3, "0", "0"],
                ["vuelta", "16:55:00", "16:55:00", ENTRONCAMENTO, 4, "0", "0"],
            ],
        )
