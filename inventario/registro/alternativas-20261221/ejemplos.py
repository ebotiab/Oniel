"""Casos de control al comparar la oferta de venta y la de Cercanías."""

from unittest import TestCase

from intervalos import intervalos
from verificar import segmento, similar


def paradas(*codigos):
    return tuple((codigo, i * 120, i * 120) for i, codigo in enumerate(codigos))


class Alternativas(TestCase):
    def test_respeta_el_sentido_sin_prolongar_el_enlace(self):
        ida = paradas("17000", "18000", "70100", "70101", "70200", "70302")
        self.assertEqual(segmento(ida), ida[1:-1])
        self.assertEqual(segmento(ida[::-1]), ida[1:-1][::-1])
        self.assertFalse(segmento(ida[:4]))
        self.assertFalse(segmento(ida[2:]))

    def test_la_secuencia_completa_distingue_las_variantes(self):
        ida = paradas("18000", "70100", "70101", "70200")
        self.assertIsNone(similar(ida, [("otro sentido", ida[::-1])]))
        self.assertIsNone(similar(ida, [("menos paradas", ida[:2] + ida[3:])]))
        self.assertIsNone(
            similar(ida, [("otra parada", paradas("18000", "70005", "70101", "70200"))])
        )
        self.assertIsNone(similar(ida, []))

    def test_no_se_ajusta_el_horario_en_guadalajara(self):
        ida = paradas("18000", "70100", "70101", "70200")
        enlace = (*ida[:-1], ("70200", 1080, 1080))
        desfasado = tuple((k, llegada + 600, salida + 600) for k, llegada, salida in ida)
        self.assertEqual(similar(enlace, [("1", desfasado), ("2", ida)]), (0, 0, 0, 720))
        self.assertEqual(similar(enlace, [("1", desfasado)]), (-600, -600, -600, 120))
        with self.assertRaisesRegex(ValueError, "Más de un candidato"):
            similar(enlace, [("1", ida), ("2", ida)])

    def test_los_extremos_sin_parada_intermedia_no_son_prueba(self):
        directo = paradas("18000", "70200")
        self.assertIsNone(similar(directo, [("1", directo)]))


class Suma(TestCase):
    def test_descuenta_el_solape_y_separa_la_parte_sin_verificar(self):
        primero = dict(
            eje="A",
            sección="tramo",
            desde=0,
            hasta=100,
            contrastado=["AV"],
            intervalos=[("tramo", 20, 90)],
        )
        segundo = dict(
            eje="B",
            sección="tramo",
            desde=30,
            hasta=110,
            contrastado=["MD"],
            intervalos=[("tramo", 30, 60)],
        )
        medidos = list(intervalos([primero, segundo]))
        self.assertEqual(sum(m for *_, m, e, t in medidos), 110)
        self.assertEqual(sum(m for *_, m, e, t in medidos if t), 70)
        self.assertIn(("tramo", 30, 60, 30, "A B", "A B"), medidos)
        self.assertIn(("tramo", 90, 100, 10, "A B", ""), medidos)

    def test_un_tramo_sale_sin_metros_si_no_se_acredita_el_servicio(self):
        fila = dict(
            eje="A",
            sección="ramal",
            desde=0,
            hasta=21,
            contrastado=[],
            intervalos=[("ramal", 0, 21)],
        )
        self.assertEqual(list(intervalos([fila])), [("ramal", 0, 21, 21, "A", "")])

    def test_no_se_permite_contar_un_intervalo_ajeno(self):
        fila = dict(
            eje="A",
            sección="verde",
            desde=0,
            hasta=30,
            contrastado=["AV"],
            intervalos=[("verde", 0, 31)],
        )
        with self.assertRaisesRegex(ValueError, "metros ajenos"):
            list(intervalos([fila]))
