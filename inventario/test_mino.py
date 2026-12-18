"""La revisión del transbordo solo acredita servicios ferroviarios hasta Guillarei."""

import unittest

from contraste_horario import checked_mino_train, expand


class Mino(unittest.TestCase):
    def setUp(self):
        self.train = {
            "observaciones": ["autobús Vigo–Guillarei, solo se cuenta el tren desde Guillarei"],
            "operador": "renfe",
            "ámbito": "MD",
            "servicios": ["Regional"],
            "paradas": ["22100", "22109", "22200"],
            "calendario": {"12623": "2026-12-15/2027-01-24"},
        }
        self.days = expand(self.train["calendario"]["12623"])
        self.segments = {
            "ourense-vigo-guixar:caldelas:guillarei",
            "ourense-vigo-guixar:ourense:barbantes",
        }

    def test_los_dos_sentidos_se_revisan_por_su_termino(self):
        self.assertTrue(checked_mino_train(self.train, self.days, self.segments))
        for n in ("12608", "12614"):
            reverse = self.train | {
                "paradas": ["22200", "22100", "20200"],
                "calendario": {n: "2026-12-18"},
            }
            self.assertTrue(checked_mino_train(reverse, {"2026-12-18"}, self.segments))
            self.assertFalse(
                checked_mino_train(
                    reverse,
                    {"2026-12-18"},
                    self.segments - {"ourense-vigo-guixar:caldelas:guillarei"},
                )
            )

    def test_exige_que_coincidan_tren_plan_y_calendario(self):
        for change in (
            {"observaciones": self.train["observaciones"] + ["nuevo aviso"]},
            {"paradas": ["22100", "22200", "22308"]},
            {"paradas": ["22100", "22201", "22200"]},
            {"calendario": {"12614": "2026-12-18"}},
            {"servicios": ["Celta"]},
        ):
            with self.subTest(change=change):
                self.assertFalse(checked_mino_train(self.train | change, self.days, self.segments))
        for day in ("2026-04-06", "2027-01-25"):
            self.assertFalse(checked_mino_train(self.train, self.days | {day}, self.segments))

    def test_excluye_la_curva_de_tui_y_la_via_de_vigo(self):
        for side in (
            "ourense-vigo-guixar:guillarei:aguja-guillarei-norte",
            "enlace-guillarei:aguja-guillarei-norte:aguja-guillarei-tui",
            "ourense-vigo-guixar:bif-chapela:vigo-guixar",
        ):
            self.assertFalse(checked_mino_train(self.train, self.days, self.segments | {side}))
