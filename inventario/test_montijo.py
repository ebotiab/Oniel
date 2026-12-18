import unittest
from datetime import UTC, datetime

from shapely import LineString, Point

from montijo import asignar, intervalo, medir, posiciones


class Montijo(unittest.TestCase):
    def test_descarta_las_agujas(self):
        for x in (-6.459599, -6.472508, -6.576947, -6.581722, -6.625069, -6.629971, -6.826081):
            self.assertIsNone(intervalo(x, 38.915))
        self.assertEqual(intervalo(-6.690023, 38.921773), "Guadiana")

    def test_dos_ejes_y_no_dos_partes_de_la_misma_via(self):
        ejes = {
            "026": {"a": LineString([(0, 0), (0, 5)]), "b": LineString([(0, 5), (0, 10)])},
            "520": {"c": LineString([(12, 0), (12, 10)])},
        }
        self.assertEqual(asignar(Point(2, 5), ejes), ("026", "a", 2, 10))
        self.assertEqual(asignar(Point(10, 4), ejes)[0], "520")
        self.assertEqual(asignar(Point(3, 4), ejes)[0], "indeterminado")
        ejes["520"]["c"] = LineString([(7, 0), (7, 10)])
        self.assertEqual(asignar(Point(0, 4), ejes)[0], "indeterminado")

    def test_no_multiplicar_una_posicion_estatica(self):
        t = datetime(2026, 12, 18, 12, tzinfo=UTC)
        punto = (-6.69, 38.92)
        f = (t, "17806", "1780612026", "Guadiana", punto, "a", "x")
        ejes = {k: {k: Point(i, i)} for i, k in enumerate(("026", "520"))}
        self.assertEqual(
            len(
                list(
                    medir(
                        [
                            f,
                            (*f[:-2], "b", "y"),
                            (t, "17806", "1780622026", "Guadiana", punto, "a", "x"),
                        ],
                        ejes,
                    )
                )
            ),
            1,
        )

    def test_posee_un_viaje_y_un_instante_de_la_fuente(self):
        vehicle = {
            "position": {"longitude": -6.69, "latitude": 38.92},
            "trip": {"tripId": "1780612026"},
        }
        feed = {
            "header": {"timestamp": "1797506306"},
            "entity": [{"id": "VP_17806", "vehicle": vehicle}],
        }
        (row,) = posiciones(feed)
        self.assertEqual(row[0].timestamp(), 1797506306)
        self.assertEqual(row[1:4], ("17806", "1780612026", "Guadiana"))
        vehicle["trip"]["tripId"] = "1703112026"
        self.assertFalse(list(posiciones(feed)))
