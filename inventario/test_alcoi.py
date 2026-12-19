"""El billete València–Alcoi no añade un tren al sur de València."""

import json
import unittest
from collections import Counter
from dataclasses import replace
from datetime import date

from alcoi import SOLO_C2, VENTAS, contrastar, diferencia, tramo, venta
from datos_prueba import horarios_de_prueba
from guadalquivir import contrastar as agrupar
from horarios import ROOT


class Alcoi(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        datos, _, incidencias = dict(horarios_de_prueba())["renfe"]
        cls.trenes = agrupar(datos, incidencias)

    def test_los_dos_tipos_de_autobus_y_los_dos_sentidos(self):
        contador = Counter()
        resto = contrastar(self.trenes, contador)
        plan = [t for t in self.trenes if "69011" in t.sequence]
        self.assertEqual([t for t in self.trenes if "69011" not in t.sequence], resto)
        self.assertEqual({t.number for t in plan}, VENTAS)
        self.assertEqual(sum(contador.values()), 631)
        self.assertEqual(len({(t.number, d) for t in plan for d in t.dates}), 631)
        self.assertEqual({t.sequence[0] for t in plan}, {"65000", "69011"})
        self.assertTrue(any("64100" in t.sequence and "60911" in t.sequence for t in resto))
        self.assertEqual({len(t.sequence) for t in plan}, {16, 23})

    def test_solo_silla_recibe_trenes_regionales_entre_valencia_y_xativa(self):
        self.assertEqual(
            SOLO_C2,
            set("64203 64202 64201 64107 64105 64104 64103 64102 64007".split()),
        )
        reales = contrastar(self.trenes, Counter())
        self.assertFalse(any(SOLO_C2.intersection(t.sequence) for t in reales))
        silla = [t for t in reales if "64200" in t.sequence]
        self.assertEqual({t.number for t in silla}, {"14405", "14406", "18027"})
        for codigo in SOLO_C2:
            tren = silla[0]
            modificado = replace(
                tren,
                calls=tuple(
                    replace(p, stop=codigo) if p.stop == "64200" else p for p in tren.calls
                ),
            )
            with self.assertRaisesRegex(ValueError, codigo):
                contrastar([modificado], Counter())

    def test_un_cambio_de_fecha_recorrido_o_transbordo_requiere_revision(self):
        t = next(t for t in self.trenes if t.number == "14411")
        paradas = tuple(
            replace(p, departure=p.arrival) if p.stop == "64100" else p for p in t.calls
        )
        for modificado in (
            replace(t, calls=paradas),
            replace(t, calls=t.calls[1:]),
            replace(t, number="14439"),
            replace(t, number="35411"),
            replace(t, dates={date(2027, 1, 25)}),
        ):
            with self.assertRaises(ValueError):
                venta(modificado)

    def test_solo_se_comparan_paradas_comunes_y_el_lado_de_tren(self):
        billete = tramo([("69011", 1, 1), ("64100", 10, 19), ("65000", 70, 70)])
        local = tramo([("64100", 18, 19), ("64210", 59, 59), ("65000", 70, 75)])
        self.assertEqual(diferencia(billete, local), (0, 0, 1))
        self.assertIsNone(diferencia(billete, local[::-1]))
        resumen = json.loads((ROOT / "criterios/alcoi.json").read_bytes())
        self.assertEqual(resumen["numeros"], sorted(VENTAS))
        self.assertEqual(resumen["dias_comerciales"], 600)
        self.assertEqual(resumen["calendario_c2"], ["2026-12-18", "2027-01-16"])
        self.assertEqual(
            resumen["variantes_por_dia"],
            {
                "fuera del calendario de la C2": 153,
                "hasta un minuto de diferencia": 178,
                "mismas horas en las paradas comunes": 270,
                "parada 64210 solo en la C2": 358,
            },
        )
