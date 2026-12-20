"""Cobertura y exclusión por patrón de Euskotren."""

import csv
import json
from collections import Counter
from datetime import date
from unittest import TestCase

import contraste_euskotren as eus


class Euskotren(TestCase):
    def test_sentidos_y_refuerzos(self):
        for par in eus.REGIONALES:
            for a, b in (par, par[::-1]):
                self.assertEqual(eus.clase("E1", a, b)[0], "regional")
        self.assertEqual(eus.clase("E1", "Pasaia", "Zumaia")[0], "excluido")
        self.assertEqual(eus.clase("E1", "Durango", "Elgoibar")[0], "revisar")
        self.assertEqual(eus.clase("E4", "Bermeo", eus.MATIKO)[0], "excluido")
        with self.assertRaises(ValueError):
            eus.clase("E1", "Bermeo", eus.MATIKO)
        with self.assertRaises(ValueError):
            eus.clase("FCC", "Bermeo", "Pasaia")

    def test_cabeceras_en_los_dos_sentidos(self):
        with (eus.CARPETA / "patrones.tsv").open() as f:
            tabla = list(csv.DictReader(f, delimiter="\t"))
        elegibles = [p for p in tabla if p["clasificación"] == "regional"]
        self.assertTrue(all(p["línea"] == "E1" for p in elegibles))
        self.assertEqual(
            {(p["origen"], p["destino"]) for p in elegibles},
            set(eus.REGIONALES) | {p[::-1] for p in eus.REGIONALES},
        )
        self.assertEqual(len({(p["línea"], p["estaciones_en_orden"]) for p in tabla}), len(tabla))

    def test_paradas_sin_duplicar_andenes(self):
        e = {
            "a": {"stop_name": "A"},
            "b": {"stop_name": "B"},
            "a1": {"parent_station": "a"},
            "b2": {"parent_station": "b"},
        }

        def punto(s, n):
            return dict(
                stop_id=s, stop_sequence=str(n), arrival_time="06:20:00", departure_time="06:20:00"
            )

        items = [punto("b2", 3), punto("a1", 1)]
        p = eus.paradas(items, e)
        self.assertEqual([x[1] for x in p], ["a", "b"])
        self.assertEqual(eus.saltos(p), [("A", "B", 2)])
        with self.assertRaises(ValueError):
            eus.paradas([*items, punto("a1", 1)], e)

    def test_salto_de_arroa(self):
        datos = ("2026-12-21", "Pasaia", eus.MATIKO, "05:35:00", "08:25:00", "06:29:00", "06:42:00")
        self.assertEqual(eus.comprobar_falta(datos), datos[0])
        with self.assertRaises(ValueError):
            eus.comprobar_falta((*datos[:-1], "06:47:00"))

    def test_contraste_detecta_el_dia_sin_oferta(self):
        dia = date(2026, 12, 25)
        a = dict(inicio=dia, fin=dia, ofertas={})
        b = dict(a, ofertas={dia: Counter(a=1)})
        self.assertIn("falta oferta", eus.contrastar(a, b)[0]["estado"])
        self.assertEqual(eus.contrastar(b, b), [])

    def test_dias_posteriores_y_festivos(self):
        a = json.loads((eus.CARPETA / "medicion.json").read_bytes())
        self.assertEqual(a["pan18"]["fechas_fuera_de_la_vigencia_e1"], 994)
        with (eus.CARPETA / "calendario-e1.tsv").open() as f:
            tabla = {r["fecha"]: r for r in csv.DictReader(f, delimiter="\t")}
        self.assertEqual(len(tabla), 36)
        self.assertEqual(tabla["2027-01-04"]["estado"], "horario no disponible")
        self.assertEqual(tabla["2027-01-09"]["estado"], "con oferta")
        self.assertLess(
            int(tabla["2026-12-25"]["regionales"]), int(tabla["2026-12-23"]["regionales"])
        )
        self.assertEqual(a["transitous19"]["indicadores_de_sentido_variables_e1"], 7)
