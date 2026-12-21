import unittest

from auditar import auditar, localizar, ordenar


def paso(clave, sentido=True):
    return "a:" + clave.replace("-", ":"), sentido


class Orden(unittest.TestCase):
    def test_localiza_saltos_sin_unir_sus_extremos(self):
        a, b = ("x:z:bif-conxo", True), ("b:bif-rio-sar:w", True)
        self.assertEqual(localizar([a, b])[1], "#660")
        self.assertEqual(localizar([a, (b[0], False)])[1], "sin asignar")
        self.assertEqual(ordenar((a, b))[0], "extremos incompatibles")

    def test_sin_orden_de_entrada(self):
        a, b = paso("x-y"), paso("y-z")
        self.assertEqual(ordenar((b, a)), ("único", (a, b)))
        u, v = paso("x-y", False), paso("y-z", False)
        self.assertEqual(ordenar((u, v)), ("único", (v, u)))

    def test_una_inversion_con_dos_tramos(self):
        a, b, c, d, e, f = (
            paso("x-y"),
            paso("y-z"),
            paso("z-t"),
            paso("z-t", False),
            paso("y-z", False),
            paso("y-w"),
        )
        # No se puede salir a w dejando pendiente el acceso al término t.
        self.assertEqual(ordenar((f, a, b, e, d, c)), ("único", (a, b, c, d, e, f)))

    def test_dos_inversiones_en_el_mismo_nodo_admiten_dos_ordenes(self):
        v = (
            paso("x-y"),
            paso("y-z"),
            paso("y-z", False),
            paso("y-t"),
            paso("y-t", False),
            paso("y-w"),
        )
        self.assertEqual(ordenar(v), ("más de un orden", ()))

    def test_no_admite_saltos_ni_circuitos_aislados(self):
        a = paso("x-y")
        self.assertEqual(ordenar((a, paso("z-t")))[0], "extremos incompatibles")
        self.assertEqual(ordenar((a, paso("z-t"), paso("z-t", False)))[0], "desconectado")
        self.assertEqual(ordenar((a, paso("x-y", False)))[0], "circuito sin origen único")

    def test_distingue_repetir_un_tramo_de_volver_por_el(self):
        a = paso("x-y")
        self.assertEqual(ordenar((a, a))[0], "paso repetido en el mismo sentido")

    def test_cruce_solo_por_un_servicio_y_en_su_sentido(self):
        a, b = "a:x:y", "b:y:z"
        tramos = {
            a: ("1668", {"x": [0, 41], "y": [0, 42]}),
            b: ("1668", {"y": [0.001, 42], "z": [0, 43]}),
        }

        def lista(*items):
            return [{"pasos": [(s, k, "estimado") for s, k in items]}]

        v = {("uno", "01", "d"): lista((a, True)), ("uno", "02", "d"): lista((b, True))}
        self.assertEqual(auditar(tramos, v)[1], [])
        v["dos", "03", "d"] = lista((b, True), (a, True))
        v["dos", "04", "d"] = lista((a, False), (b, False))
        v["dos", "05", "d"] = lista((b, None), (a, True))
        v["dos", "06", "d"] = lista()
        resumen, filas, pendientes = auditar(tramos, v)
        self.assertEqual(len(filas), 1)
        self.assertEqual(filas[0][-2:], (1, 1))
        self.assertAlmostEqual(filas[0][5], 83, delta=2)
        self.assertEqual(resumen["pendientes_de_ordenar"], 2)
        self.assertEqual(pendientes["dos", "05", "sin sentido inequívoco", "", "sin asignar"], 1)
        self.assertEqual(pendientes["dos", "06", "sin pasos", "", "sin asignar"], 1)
        with self.assertRaises(ValueError):
            auditar({a: tramos[a]}, v)


if __name__ == "__main__":
    unittest.main()
