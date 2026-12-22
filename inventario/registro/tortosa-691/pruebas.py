"""Controles de la correspondencia por sentido y de las visitas a L'Aldea."""

import unittest

from visor import A, T, U, V, dictamen, salidas


def estacion(codigo, hora):
    return {"p": codigo, "hs": hora}


class Cruce(unittest.TestCase):
    def test_dos_visitas_al_mismo_punto(self):
        primero = [estacion(A, "12:01"), estacion(T, "12:13")]
        segundo = [
            estacion(T, "12:20"),
            estacion(A, "12:42"),
            estacion(U, "12:55"),
            estacion(V, "13:04"),
        ]
        a = dict(salidas("18093", primero))
        b = dict(salidas("18093", segundo))
        self.assertEqual(a, {("18093", A, "primera"): "12:01"})
        self.assertEqual(b["18093", A, "segunda"], "12:42")
        self.assertNotIn(("18093", V, "única"), b)
        self.assertFalse(a.keys() & b.keys())

    def test_el_regreso_cruza_primero_la_frontera_autonomica(self):
        tramo = [
            estacion(V, "19:54"),
            estacion(U, "20:12"),
            estacion(A, "20:43"),
            estacion(T, "20:55"),
        ]
        filas = dict(salidas("18096", tramo))
        self.assertEqual(filas["18096", V, "única"], "19:54")
        self.assertEqual(filas["18096", A, "primera"], "20:43")
        self.assertNotIn(("18096", A, "segunda"), filas)

    def test_falta_la_estacion_de_inversion_o_aparece_dos_veces(self):
        self.assertEqual(list(salidas("18096", [estacion(A, "20:43"), estacion(U, "20:12")])), [])
        self.assertEqual(
            list(
                salidas(
                    "18096",
                    [estacion(T, "20:55"), estacion(A, "20:43"), estacion(T, "20:55")],
                )
            ),
            [],
        )

    def test_no_se_equipara_un_numero_comercial_por_la_hora(self):
        tramo = [estacion(T, "13:35"), estacion(A, "13:50"), estacion(V, "14:13")]
        self.assertEqual(dict(salidas("14022", tramo)), {("14022", A, "única"): "13:50"})

    def test_no_se_elige_una_hora_a_conveniencia(self):
        for datos, esperado in [
            ([], "sin contraste"),
            (["19:52", "19:54"], "varias horas en el visor"),
            (["19:54"], "coincide con el cuadro"),
            (["19:52"], "coincide con el GTFS"),
            (["19:59"], "hora distinta de ambos"),
        ]:
            with self.subTest(datos=datos):
                self.assertEqual(dictamen("19:54", "19:52", datos), esperado)
        self.assertEqual(dictamen("16:34", "16:34", ["16:34"]), "tres horas iguales")


if __name__ == "__main__":
    unittest.main()
