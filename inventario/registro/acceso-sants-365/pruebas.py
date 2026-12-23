"""Comprobaciones del desvío de Vilafranca y de los límites de la observación."""

from collections import Counter
from unittest import TestCase, main

from contrastar import auditar, clave, secuencias


class Acceso(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tabla = list(auditar())

    def test_sin_duplicar_horas_ni_identificadores(self):
        self.assertEqual(len({(v["número"], v["salida"]) for v in self.tabla}), 56)
        self.assertEqual(sum(v["filas"] for v in self.tabla), 21293)
        self.assertEqual(clave("18096", 1797894256), ("18096", "2026-12-21"))

    def test_los_27_casos_confirmados_tienen_una_serie(self):
        resueltos = [v for v in self.tabla if v["resultado"] == "276"]
        self.assertEqual(
            Counter(v["número"] for v in resueltos),
            {"17050": 7, "18096": 7, "15032": 5, "17056": 6, "18093": 2},
        )
        self.assertTrue(all(v["series"] == 1 for v in resueltos))
        self.assertEqual(sum(v["276 exclusivas"] for v in resueltos), 231)

    def test_distinguir_ausencias(self):
        vacios = [v for v in self.tabla if v["resultado"] == "sin filas"]
        fuera = [v for v in self.tabla if v["resultado"] == "fuera de la zona"]
        self.assertEqual(Counter(v["número"] for v in vacios), {"17505": 7, "17056": 1, "15035": 1})
        self.assertEqual(Counter(v["número"] for v in fuera), {"15032": 2, "15035": 6})
        self.assertEqual(sum(v["filas"] for v in fuera), 520)

    def test_un_punto_fijo_y_el_tronco_comun_no_deciden_el_acceso(self):
        grupo = [v for v in self.tabla if v["resultado"].startswith("sin posición")]
        self.assertEqual(Counter(v["número"] for v in grupo), {"17501": 7, "18093": 5})
        self.assertEqual(
            [
                sum(v[k] for v in grupo)
                for k in ["coordenada de Sants", "240", "de ellas en el empalme"]
            ],
            [65, 108, 4],
        )
        self.assertTrue(
            all(
                v["en la zona"] == v["coordenada de Sants"] + v["240"] and v["276 exclusivas"] == 0
                for v in grupo
            )
        )

    def test_no_se_unen_dos_viajes_ni_se_salva_un_hueco(self):
        p = (100, 90, 600, "a")
        q = (115, 105, 455, "a")
        self.assertEqual(secuencias([p, q], 1), [[p, q]])
        for r in [
            (145, 100, 510, "a"),
            (146, 105, 455, "a"),
            (115, 90, 455, "a"),
            (115, 105, 455, "b"),
            (115, 105, 600, "a"),
        ]:
            self.assertFalse(secuencias([p, r], 1))
        self.assertFalse(secuencias([p, q], -1))
        self.assertFalse(secuencias([p], 1))


if __name__ == "__main__":
    main()
