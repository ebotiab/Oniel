import unittest

from datos_prueba import horarios_de_prueba


class Aislamiento(unittest.TestCase):
    def test_cambiar_una_entrada_no_altera_la_prueba_siguiente(self):
        fuente, (trenes, paradas, avisos) = next(horarios_de_prueba())
        cantidad = len(trenes)
        estacion = next(iter(paradas))
        original = paradas[estacion].copy()
        trenes.clear()
        paradas[estacion].clear()
        avisos["solo en la primera lectura"] += 1
        nueva, (otros, copia, conteo) = next(horarios_de_prueba())
        self.assertEqual(fuente, nueva)
        self.assertGreater(cantidad, 0)
        self.assertEqual(len(otros), cantidad)
        self.assertEqual(copia[estacion], original)
        self.assertNotIn("solo en la primera lectura", conteo)
