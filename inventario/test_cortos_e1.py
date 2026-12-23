"""Comprueba los cortes del calendario y la equivalencia del servicio de Eibar."""

import json
from dataclasses import replace
from pathlib import Path
from unittest import TestCase

from cortos_e1 import DURANGO, EIBAR, ELGOIBAR, ESTACIONES, SERVICIOS, diciembre, identificar
from ejes import axis, read_table
from horarios import read_trains
from itinerarios import itinerary, read_rules
from recorte_e1 import codigo, comprobar
from red import Network

ROOT = Path(__file__).parent


class CortosE1(TestCase):
    @classmethod
    def setUpClass(cls):
        fuentes = json.loads((ROOT / "fuentes.json").read_text())
        cls.viajes, cls.estaciones, errores = read_trains(
            "euskotren", ROOT / fuentes["euskotren-20261221"]["archivo"]
        )
        if errores:
            raise ValueError(errores)
        cls.corto = next(
            t
            for t in cls.viajes
            if t.dates == diciembre(24, 31)
            and len(t.calls) == 11
            and t.calls[0].departure == 20 * 3600 + 41 * 60
        )

    def test_tres_patrones_y_16_dias_tren(self):
        comprobar(self.viajes, self.estaciones)
        self.assertEqual(len(self.viajes), 506)
        self.assertEqual(sum(len(t.dates) for t in self.viajes), 987)
        self.assertEqual(len({t.sequence for t in self.viajes}), 19)
        # En un patrón de Eibar a Matiko varía el andén, no la relación comercial.
        estaciones = {
            tuple(self.estaciones[k].get("parent_station") or k for k in t.sequence)
            for t in self.viajes
        }
        self.assertEqual(len(estaciones), 18)
        self.assertEqual(sum(len(dias) for _, _, dias in SERVICIOS.values()), 16)

    def test_no_se_generaliza_a_la_lanzadera_ni_al_sentido_inverso(self):
        for par in [(DURANGO, EIBAR), ("Ermua", EIBAR), (EIBAR, "Ermua")]:
            with self.assertRaisesRegex(ValueError, "Sentido"):
                identificar(par, ["20:41"], diciembre(24))
        nombres, minutos, dias = SERVICIOS[DURANGO, ELGOIBAR]
        self.assertEqual(nombres, ESTACIONES)
        with self.assertRaisesRegex(ValueError, "fechas"):
            identificar(nombres, minutos.split(), dias | diciembre(25))
        with self.assertRaisesRegex(ValueError, "cuadro"):
            identificar(nombres, minutos.replace("06:41", "06:42").split(), dias)

    def test_falta_una_fecha_o_se_repite(self):
        resto = [t for t in self.viajes if t != self.corto]
        with self.assertRaisesRegex(ValueError, "Faltan"):
            comprobar(
                [*resto, replace(self.corto, dates=frozenset(diciembre(31)))], self.estaciones
            )
        with self.assertRaisesRegex(ValueError, "simultáneas"):
            comprobar([*self.viajes, self.corto], self.estaciones)

    def test_una_diferencia_en_la_llegada_no_pasa_por_la_misma_circulacion(self):
        t = self.corto
        llamadas = list(t.calls)
        llamadas[1] = replace(llamadas[1], arrival=llamadas[1].arrival + 1)
        with self.assertRaisesRegex(ValueError, "tramo"):
            comprobar(
                [replace(v, calls=tuple(llamadas)) if v == t else v for v in self.viajes],
                self.estaciones,
            )

    def test_todos_los_recorridos_tienen_continuidad_en_su_sentido(self):
        red = Network()
        red.load_ets(json.loads((ROOT / "fuentes.json").read_bytes()))
        eje = axis(red, next(r for r in read_table("ejes") if r["id"] == "E1"))
        reglas = read_rules()
        patrones = {
            tuple(codigo(self.estaciones[k].get("parent_station") or k) for k in t.sequence)
            for t in self.viajes
        }
        self.assertEqual(len(patrones), 18)
        cortos = {}
        for paradas in sorted(patrones):
            with self.subTest(paradas=paradas):
                tramos, estado = itinerary({"E1": eje}, reglas, "MD", paradas, "euskotren")
                self.assertEqual(estado, "asignado")
                self.assertEqual(
                    (tramos[0].origin, tramos[-1].destination), (paradas[0], paradas[-1])
                )
                if {paradas[0], paradas[-1]} <= {"ETS-2618", "ETS-2619", "ETS-2622"}:
                    self.assertEqual(paradas, (tramos[0].origin, *(x.destination for x in tramos)))
                    cortos[paradas[0], paradas[-1]] = len(tramos)
        self.assertEqual(
            cortos,
            {
                ("ETS-2618", "ETS-2622"): 12,
                ("ETS-2622", "ETS-2618"): 12,
                ("ETS-2619", "ETS-2618"): 10,
            },
        )
