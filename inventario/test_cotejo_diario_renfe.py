"""Una descarga retrospectiva no cambia la oferta vigente por sí sola."""

from datetime import date
from unittest import TestCase

from cotejo_diario_renfe import bloques
from horarios import Call, Train


class Composicion(TestCase):
    def test_importan_los_trenes_de_cada_bloque_y_su_fecha(self):
        dia = date(2026, 12, 20)
        ayer = date(2026, 12, 19)

        def tren(n, bloque, d=dia):
            return Train(
                "renfe",
                f"viaje-{n}",
                n,
                "Regional",
                "r",
                (Call("a", 0, 10, True, False), Call("b", 60, 65, False, True)),
                frozenset({d}),
                bloque,
            )

        grupo = [tren("1", "a"), tren("2", "a"), tren("3", "")]
        self.assertEqual(
            bloques(grupo, dia),
            bloques(
                [tren("1", "b"), tren("2", "b"), tren("3", ""), tren("4", "", ayer)],
                dia,
            ),
        )
        self.assertNotEqual(
            bloques(grupo, dia),
            bloques([tren("1", "a"), tren("2", "b"), tren("3", "")], dia),
        )
        self.assertNotEqual(
            bloques(grupo, dia),
            bloques([tren("1", "a", ayer), tren("2", "a"), tren("3", "")], dia),
        )
        self.assertNotEqual(bloques(grupo, dia), bloques([*grupo, tren("3", "")], dia))
