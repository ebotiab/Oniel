"""Cobertura de la previsión. Nunca perder una tarea al cerrar solo parte de un corredor."""

import unittest

from registro.prevision import read, revisiones


def eje(codigo, medido, revisado):
    return {
        "id": codigo,
        "referencia_m": "40000",
        "coincidencia_m": str(medido),
        "revisado_m": str(revisado),
    }


def grupo(codigos):
    return {"grupo": "Grupo " + codigos, "ejes": codigos, "comprobación": "Ambos sentidos"}


class PlanDeRevisiones(unittest.TestCase):
    def test_sin_duplicar_las_ampliaciones_ni_el_trabajo_de_un_grupo(self):
        lista = [
            eje("a", 0, 0),
            eje("b", 10000, 5000),
            eje("c", 10001, 5000),
            eje("d", 40000, 0),
            eje("e", 40000, 40000),
        ]
        pendientes, activos = revisiones(lista, [grupo("c d"), grupo("e")])
        self.assertEqual(pendientes, {"c", "d"})
        self.assertEqual(activos, {"Grupo c d"})

    def test_cerrar_un_eje_no_cierra_el_grupo(self):
        plan = [grupo("a b")]
        fin = eje("a", 40000, 40000)
        self.assertEqual(revisiones([fin, eje("b", 39999, 39000)], plan), ({"b"}, {"Grupo a b"}))
        self.assertEqual(revisiones([fin, eje("b", 40000, 40000)], plan), (set(), set()))

    def test_no_se_omiten_ejes_nuevos_ni_se_particionan_dos_veces(self):
        lista = [eje("a", 15000, 10000), eje("b", 16000, 15000)]
        for plan in [[grupo("a")], [grupo("a b"), grupo("a")], [grupo("a b c")], [grupo("a a b")]]:
            with self.assertRaises(ValueError):
                revisiones(lista, plan)

    def test_longitudes_y_codigos_incoherentes(self):
        for lista in ([eje("a", 100, 110)], [eje("a", 41000, 0)], [eje("a", 1000, 0)] * 2):
            with self.assertRaises(ValueError):
                revisiones(lista, [grupo("a")])

    def test_corte_del_20_de_diciembre(self):
        pendientes, activos = revisiones(read("pio-637/ejes.tsv"), read("plan_parciales.tsv"))
        self.assertEqual((len(pendientes), len(activos)), (34, 18))
        self.assertTrue({"132", "130-I", "276-sants"} <= pendientes)
        self.assertTrue({"052", "930", "712", "910"}.isdisjoint(pendientes))
