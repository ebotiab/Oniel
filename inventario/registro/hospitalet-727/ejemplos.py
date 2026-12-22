import unittest

from comprobar import resumen


class Control(unittest.TestCase):
    def setUp(self):
        self.a = (200, 195, 425, 0.2, 32)
        self.b = (215, 210, 302, 0.1, 29)

    def test_sentido(self):
        self.assertEqual(resumen([self.a, self.b], 2)["desplazamiento_m"], 123)

    def test_muestra_aislada(self):
        with self.assertRaisesRegex(ValueError, "Faltan posiciones"):
            resumen([self.a], 2)

    def test_inverso(self):
        with self.assertRaisesRegex(ValueError, "No avanza"):
            resumen([self.a, (215, 210, 555, 0.5, 31)], 2)

    def test_salida(self):
        serie = [self.a, (215, 210, 555, 0.5, 31)]
        self.assertEqual(resumen(serie, 2, salida=True)["desplazamiento_m"], 130)

    def test_entrada_no_es_salida(self):
        with self.assertRaisesRegex(ValueError, "No avanza"):
            resumen([self.a, self.b], 2, salida=True)

    def test_salto(self):
        with self.assertRaisesRegex(ValueError, "discontinua"):
            resumen([self.a, (246, 245, 299, 0.2, 18)], 2)

    def test_repetida(self):
        with self.assertRaisesRegex(ValueError, "discontinua"):
            resumen([self.a, self.a], 2)

    def test_corto(self):
        with self.assertRaisesRegex(ValueError, "insuficiente"):
            resumen([self.a, (215, 210, 365, 0.5, 31)], 2)


if __name__ == "__main__":
    unittest.main()
