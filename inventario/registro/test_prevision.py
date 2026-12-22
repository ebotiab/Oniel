"""Cobertura de la previsión. Nunca perder una tarea al cerrar solo parte de un corredor."""

import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from registro.prevision import (
    fin_comprobado,
    hasta_verificar,
    pendientes,
    proyectar,
    read,
    revisiones,
)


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


class Plazos(unittest.TestCase):
    def setUp(self):
        self.temporal = TemporaryDirectory()
        self.addCleanup(self.temporal.cleanup)
        self.raiz = Path(self.temporal.name)
        self.entrega = {"versión": "b" * 40, "verificación_madrid": "2026-12-20T23:59:30+01:00"}
        self.carpeta = self.raiz / self.entrega["versión"][:7]
        self.carpeta.mkdir()

    def control(self, nombre, **datos):
        (self.carpeta / f"{nombre}.json").write_text(json.dumps(datos))

    def test_las_consultas_de_billetes_pueden_terminar_despues_del_cotejo_general(self):
        self.control("servicios", fin="2026-12-21T00:02:00+01:00")
        self.control(
            "billetes", commit=self.entrega["versión"], consultado="2026-12-20T23:05:13.270Z"
        )
        self.control("otros", fin="2026-12-22T13:00:00+01:00")
        self.assertEqual(
            fin_comprobado(self.entrega, self.raiz).isoformat(), "2026-12-21T00:05:13+01:00"
        )

    def test_la_consulta_especifica_necesita_la_version_y_la_zona_horaria(self):
        self.control("billetes", commit="a" * 40, consultado="2026-12-21T00:12:52+01:00")
        with self.assertRaisesRegex(ValueError, "otra versión"):
            fin_comprobado(self.entrega, self.raiz)
        self.control("billetes", commit=self.entrega["versión"], consultado="2026-12-21T00:12:52")
        with self.assertRaisesRegex(ValueError, "zona horaria"):
            fin_comprobado(self.entrega, self.raiz)

    def test_sin_archivo_se_conserva_el_registro(self):
        self.assertEqual(
            fin_comprobado(self.entrega, self.raiz).isoformat(), self.entrega["verificación_madrid"]
        )

    def test_fin_de_todos_los_controles_en_hora_de_madrid(self):
        self.control(
            "visor",
            movil={"fin": "2026-12-20T23:00:41Z"},
            escritorio={"fin": "2026-12-21T00:00:39+01:00"},
        )
        self.assertEqual(
            fin_comprobado(self.entrega, self.raiz).isoformat(), "2026-12-21T00:00:41+01:00"
        )
        self.control(
            "mapa",
            equipos=[
                {"comprobado": "2026-12-20T23:01:07Z"},
                {"comprobado": "2026-12-20T22:52:15Z"},
            ],
        )
        self.assertEqual(
            fin_comprobado(self.entrega, self.raiz).isoformat(), "2026-12-21T00:01:07+01:00"
        )
        self.control("servicios", commit=self.entrega["versión"], fin="2026-12-21T00:03:48+01:00")
        fin = fin_comprobado(self.entrega, self.raiz)
        ciclos = [{"PR": "5", "apertura_madrid": "2026-12-20T23:58:48+01:00"}]
        self.assertEqual(hasta_verificar(ciclos, {"5": fin}), [300])
        with self.assertRaisesRegex(ValueError, "precede"):
            hasta_verificar(
                [dict(ciclos[0], apertura_madrid="2026-12-21T00:04:00+01:00")], {"5": fin}
            )

    def test_rechaza_otros_datos_y_horas_ambiguas(self):
        self.control("servicios", commit="c" * 40, fin="2026-12-21T00:03:48+01:00")
        with self.assertRaisesRegex(ValueError, "otra versión"):
            fin_comprobado(self.entrega, self.raiz)
        self.control("servicios", fin="2026-12-21T00:03:48")
        with self.assertRaisesRegex(ValueError, "zona horaria"):
            fin_comprobado(self.entrega, self.raiz)


class EntregasPendientes(unittest.TestCase):
    def setUp(self):
        self.plan = [
            dict(incidencia="1", rama="codex/norte", trabajo="A", grupo_cubierto_por_completo="a"),
            dict(incidencia="2", rama="codex/sur", trabajo="B", grupo_cubierto_por_completo=""),
        ]

    def test_solo_se_descuenta_al_verificar(self):
        fin = dict(incidencia="1", pr="11", verificación_madrid="2026-12-21T02:00:00+01:00")
        self.assertEqual(pendientes(self.plan, [fin], [grupo("a")], set()), (["2"], set()))
        for incompleta in [dict(fin, pr=""), dict(fin, verificación_madrid="")]:
            self.assertEqual(
                pendientes(self.plan, [incompleta], [grupo("a")], {"a"}), (["1", "2"], {"Grupo a"})
            )

    def test_rechaza_dobles_y_zonas_incompletas(self):
        for campo in ("incidencia", "rama", "grupo_cubierto_por_completo"):
            copia = self.plan.copy()
            copia[1] = dict(copia[1], **{campo: copia[0][campo]})
            with self.assertRaises(ValueError):
                pendientes(copia, [], [grupo("a")], {"a"})
        with self.assertRaises(ValueError):
            pendientes(self.plan, [], [grupo("a b")], {"a", "b"})

    def test_cola_auditoria_y_descuento(self):
        self.assertEqual(
            proyectar([999] + [40] * 20, 4, 1, 100, 480, 73, 132), (233, 508, (160, 160))
        )
        self.assertEqual(proyectar([40] * 20, 0, 0, 100, 480, 73, 132), (100, 480, (0, 0)))
        self.assertEqual(proyectar([40] * 20, 1, 0, 200, 480, 73, 132), (200, 520, (40, 40)))
        for muestra in ([40] * 19, [40] * 19 + [0]):
            with self.assertRaises(ValueError):
                proyectar(muestra, 2, 1, 100, 480, 73, 132)
