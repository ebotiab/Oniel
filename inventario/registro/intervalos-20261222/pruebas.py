"""Pruebas con claves de sección ficticias y distancias en metros."""

from unittest import TestCase, main

from particion import particion


def fila(a=0, b=10, eje="A", seccion="X"):
    return ("zona", eje, [(seccion, a, b)])


class Particion(TestCase):
    def test_comun_con_dos_ejes_y_solo_uno_acreditado(self):
        a, b = fila(), fila(5, 15, "B")
        secciones = list(particion([a, b], [a, b], [b]))
        self.assertEqual(
            [(i, j, bool(datos[2])) for _, i, j, datos in secciones],
            [(0, 5, False), (5, 10, True), (10, 15, True)],
        )
        self.assertEqual(len(secciones[1][3][0]), 2)

    def test_sin_trazado_y_con_trazado_sin_revisar(self):
        segmentos = list(particion([fila()], [fila(3, 10)], [fila(4, 8)]))
        self.assertEqual(
            [(i, j, bool(d[1]), bool(d[2])) for _, i, j, d in segmentos],
            [(0, 3, False, False), (3, 4, True, False), (4, 8, True, True), (8, 10, True, False)],
        )

    def test_paralelas(self):
        refs = [fila(), fila(seccion="Y")]
        self.assertEqual(sum(j - i for _, i, j, _ in particion(refs, refs, refs)), 20)

    def test_zona_sin_referencia(self):
        self.assertEqual(sum(j - i for _, i, j, _ in particion([fila(), fila(12, 21)], [], [])), 19)
        with self.assertRaises(ValueError):
            list(particion([fila()], [fila(1, 11)], []))

    def test_no_puede_verificarse_sin_trazado(self):
        with self.assertRaises(ValueError):
            list(particion([fila()], [], [fila()]))

    def test_sentido_incorrecto(self):
        with self.assertRaises(ValueError):
            list(particion([fila(1, 0)], [], []))

    def test_cambio_de_eje_sin_prueba(self):
        with self.assertRaises(ValueError):
            list(particion([fila(), fila(eje="B")], [fila()], [fila(eje="B")]))


if __name__ == "__main__":
    main()
