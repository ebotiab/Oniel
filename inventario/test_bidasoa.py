"""La prolongación de la E1 en la edición de Moveuskadi del 22 y del 23 de diciembre."""

import json
from dataclasses import replace
from datetime import date
from pathlib import Path
from unittest import TestCase

from contraste_horario import avisos_e1, public_calls
from ejes import axis, read_table
from horarios import read_trains
from itinerarios import itinerary, read_rules
from recorte_e1 import DIA, DIRECTO, ENERO, NUEVA, PARADAS, codigo, comprobar
from red import Network
from verificar_servicio import verify_trip

ROOT = Path(__file__).parent


class Bidasoa(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fuentes = json.loads((ROOT / "fuentes.json").read_text())
        cls.viajes, cls.estaciones, errores = read_trains(
            "euskotren", ROOT / cls.fuentes["euskotren-20261222"]["archivo"]
        )
        if errores:
            raise ValueError(errores)
        (cls.directo,) = (t for t in cls.viajes if t.label == "FCC")

    def test_solo_el_directo_y_ninguna_otra_salida_en_su_lugar(self):
        comprobar(self.viajes, self.estaciones, NUEVA)
        self.assertEqual(len(self.viajes), 440)
        self.assertEqual(sum(len(t.dates) for t in self.viajes), 918)
        self.assertEqual(sum(len(t.calls) for t in self.viajes), 17848)
        self.assertEqual((self.directo.trip, self.directo.dates), (DIRECTO, {DIA}))
        self.assertEqual(
            [codigo(self.estaciones[k].get("parent_station") or k) for k in self.directo.sequence],
            PARADAS,
        )
        with self.assertRaisesRegex(ValueError, "simultáneas"):
            comprobar([*self.viajes, self.directo], self.estaciones, NUEVA)

    def test_otra_fecha_u_otro_permiso_no_prueban_el_paso(self):
        con_cambio = [*self.directo.calls]
        con_cambio[-2] = replace(con_cambio[-2], boarding=False)
        for t in (
            replace(self.directo, dates={date(2027, 1, 9)}),
            replace(self.directo, calls=tuple(con_cambio)),
        ):
            with self.assertRaisesRegex(ValueError, "Hendaia"):
                comprobar([t], self.estaciones, NUEVA)

    def test_el_eje_empalma_con_la_e1_sin_estaciones_duplicadas(self):
        red = Network()
        red.load_ets(self.fuentes)
        red.load_bidasoa(self.fuentes)
        ejes = {r["id"]: axis(red, r) for r in read_table("ejes") if r["id"] in {"E1", "BID"}}
        enlace = ejes["BID"]
        self.assertEqual(set(enlace.stations) & set(ejes["E1"].stations), {"ETS-2667"})
        self.assertEqual(enlace.stations, (*PARADAS[49:-1], "ETS-Bidasoa"))
        self.assertEqual(enlace.length, 13516)
        ida = enlace.cut("ETS-2667", "ETS-Bidasoa")
        vuelta = enlace.cut("ETS-Bidasoa", "ETS-2667")
        self.assertEqual(ida, tuple(e.reverse() for e in reversed(vuelta)))
        recorrido = (*PARADAS[:-1], "ETS-Bidasoa")
        tramos, estado = itinerary(ejes, read_rules(), "MD", recorrido, "euskotren")
        self.assertEqual(estado, "asignado")
        self.assertEqual((tramos[0].origin, *(e.destination for e in tramos)), recorrido)
        self.assertNotIn("ETS-2582", red.points)

    def test_la_hora_de_hendaia_se_contrasta_sin_crear_una_estacion(self):
        paradas = [("ETS-2649", 76920, 76920, True, True), ("ETS-2582", 77040, 77040, True, True)]
        self.assertEqual(
            public_calls(paradas), [paradas[0], ("ETS-Bidasoa", 77040, 77040, True, True)]
        )
        with self.assertRaisesRegex(ValueError, "Ficoba"):
            public_calls(paradas[1:])
        item = {
            "viaje": DIRECTO,
            "operador": "euskotren",
            "número": "FCC de las 17:52",
            "producto": "Regional",
            "resolución": "completa",
            "días": ["2027-01-02"],
            "paradas": paradas,
        }
        ficha = {
            "id": DIRECTO,
            "operator_id": "euskotren",
            "train_number": "FCC de las 17:52",
            "product": "Regional",
            "resolution": "completa",
            "valid_from": "2027-01-02",
            "valid_to": "2027-01-02",
            "stops": [
                {
                    "node_id": "irun-ficoba",
                    "stop_id": "ETS-2649",
                    "arrival": "21:22",
                    "departure": "21:22",
                },
                {"node_id": None, "stop_id": "ETS-2582", "arrival": "21:24", "departure": "21:24"},
            ],
        }
        self.assertEqual(verify_trip(ficha, item), "coincide")
        ficha["stops"][-1]["node_id"] = "frontera-bidasoa-ets"
        self.assertIn("extranjera", verify_trip(ficha, item))

    def test_cuatro_semanas_incompletas_sin_prolongar_el_horario(self):
        ficha = {
            "source_id": "euskotren-e1-gtfs",
            "sha256": self.fuentes["euskotren-20261222"]["sha256"],
            "calendar_limits": [
                {"start": f"2027-01-{i:02}", "end": f"2027-01-{i + 4:02}", "kind": "unavailable"}
                for i in (4, 11, 18, 25)
            ],
        }
        self.assertEqual(set(avisos_e1({"datasets": [ficha]})), {"euskotren"})
        ficha["calendar_limits"].pop()
        with self.assertRaisesRegex(ValueError, "Euskotren"):
            avisos_e1({"datasets": [ficha]})

    def test_la_excepcion_de_un_sentido_depende_del_servicio_completo(self):
        from oferta_bidasoa import PARTES, comprobar_oferta

        patron = {
            "asignación": "asignado",
            "ámbito": "MD",
            "operador": "euskotren",
            "servicios": ["FCC"],
            "calendario": {DIRECTO: DIA.isoformat()},
            "paradas": [*PARADAS[:-1], "ETS-Bidasoa"],
            "tramos": [[p, 1] for p in PARTES],
        }
        comprobar_oferta({"ida": patron})
        for variante in (
            {"tramos": patron["tramos"][:-1]},
            {"tramos": [[PARTES[0], -1], *patron["tramos"]]},
            {"calendario": {DIRECTO: "2027-01-03"}},
            {"paradas": patron["paradas"][1:]},
            {"operador": "renfe"},
        ):
            with self.assertRaisesRegex(ValueError, "directo"):
                comprobar_oferta({"ida": patron | variante})
        with self.assertRaisesRegex(ValueError, "número"):
            comprobar_oferta(
                {"ida": patron, "regreso": {"tramos": [[PARTES[0], -1]], "paradas": []}}
            )

    def test_enero_cuatro_fechas_mas_y_un_festivo_sin_confirmar(self):
        fuente = self.fuentes["euskotren-20261223"]
        viajes, paradas, errores = read_trains("euskotren", ROOT / fuente["archivo"])
        self.assertFalse(errores)
        comprobar(viajes, paradas, ENERO)
        self.assertEqual(len(viajes), 473)
        self.assertEqual(sum(len(t.calls) for t in viajes), 19330)
        self.assertEqual(sum(len(t.dates) for t in viajes), 1116)
        self.assertEqual(
            [sum(date(2027, 1, d) in t.dates for t in viajes) for d in range(4, 9)],
            [66, 66, 66, 66, 0],
        )
        self.assertEqual(
            [(t.trip, t.dates) for t in viajes if t.label == "FCC"], [(DIRECTO, {DIA})]
        )
        ficha = {
            "source_id": "euskotren-e1-gtfs",
            "sha256": fuente["sha256"],
            "calendar_limits": [
                {"start": f"2027-01-{a:02}", "end": f"2027-01-{b:02}", "kind": "unavailable"}
                for a, b in [(8, 8), (11, 15), (18, 22), (25, 29)]
            ],
        }
        aviso = avisos_e1({"datasets": [ficha]})["euskotren"]
        self.assertIn("16 días", aviso)
        self.assertIn("6 de enero", aviso)
        ficha["calendar_limits"][0]["start"] = "2027-01-04"
        with self.assertRaisesRegex(ValueError, "Euskotren"):
            avisos_e1({"datasets": [ficha]})
