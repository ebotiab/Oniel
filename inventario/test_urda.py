"""Contrastar el paso de viajeros al norte y al sur de Urda tras el corte de la 010."""

import gzip
import json
import unittest
from datetime import date, datetime

from shapely import Point

from ejes import read_table
from horarios import ROOT
from posiciones import positions
from red import TO_GRID, Network, checked_path


def posiciones_de_urda(red, filas, numero):
    """Conservar la hora recibida y la de consulta. Excluir las paralelas ambiguas."""
    seccion = red.sections["140100060"]
    curva = seccion.path
    if seccion.origin != "37113" or seccion.destination != "C3715":
        raise ValueError("Revisar los extremos de la 010")
    # La dependencia del PAET figura a 36,6 m del eje. Su proyección sobre la
    # sección a partir de La Sagra da el PK 119,7. No es una posición de tren.
    referencia = curva.project(red.points["37107"])
    if (
        round(curva.distance(red.points["37107"]), 1) != 36.6
        or round((53728 + referencia) / 1000, 1) != 119.7
    ):
        raise ValueError("Ha cambiado la referencia de Urda en V68")
    fuentes = json.loads((ROOT / "fuentes.json").read_text())
    for consulta, cabecera, clave, viaje, estado, tramo, distancia, otros in sorted(filas):
        if viaje[:5] != numero or estado != "posición" or tramo != seccion.key or otros:
            continue
        if distancia > 1 or datetime.fromisoformat(consulta).date() != date(2026, 12, 17):
            continue
        with gzip.open(checked_path(fuentes, clave)) as f:
            muestra = json.load(f)
        (pos,) = (
            e["vehicle"]["position"]
            for e in muestra["entity"]
            if e.get("vehicle", {}).get("trip", {}).get("tripId") == viaje
        )
        punto = Point(*TO_GRID(pos["longitude"], pos["latitude"]))
        yield consulta, cabecera, viaje, round(curva.project(punto) - referencia)


class VueltaDeLosAvant(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        codigos = {s for rec in read_table("ejes") for s in rec["secuencia"].split()[::2]}
        cls.red = Network.read(
            codigos | {"37200", "37700", "04040", "78400", "71801", "60000", "92102", "B4043"}
        )
        cls.filas = tuple(positions(cls.red))

    def test_dos_sentidos_por_la_seccion_de_urda(self):
        for numero, sentido in [("08061", -1), ("08260", 1)]:
            with self.subTest(numero=numero):
                registros = list(posiciones_de_urda(self.red, self.filas, numero))
                self.assertGreaterEqual(len(registros), 2)
                self.assertEqual(len({i[2] for i in registros}), 1)
                self.assertLess(sentido * registros[0][-1], -500)
                self.assertGreater(sentido * registros[-1][-1], 500)
                self.assertLess(registros[0][1], registros[-1][1])

    def _tramos(self, numero, esperados):
        muestras = sorted(
            (consulta, cabecera, viaje, tramo)
            for consulta, cabecera, _, viaje, estado, tramo, distancia, otros in self.filas
            if consulta.startswith("2026-12-17T")
            and estado == "posición"
            and viaje[:5] == numero
            and distancia <= 1
            and not otros
            and tramo in esperados
        )
        self.assertEqual(len({viaje for _, _, viaje, _ in muestras}), 1)
        tramos = []
        horas = []
        for _, hora, _, tramo in muestras:
            if not tramos or tramos[-1] != tramo:
                tramos.append(tramo)
                horas.append(hora)
            if len(tramos) == len(esperados):
                break
        self.assertEqual(tramos, esperados)
        self.assertEqual(horas, sorted(set(horas)))

    def test_los_dos_sentidos_entre_la_sagra_y_ciudad_real(self):
        ids = ["140100050", "140100060", "140100070", "140100080"]
        self._tramos("08260", ids)
        self._tramos("08061", ids[::-1])

    def test_el_tren_de_sevilla_continua_al_norte_de_cordoba(self):
        # La zona de andenes de Córdoba reúne varias líneas. No identifica
        # por sí sola ni la línea de llegada ni la de salida.
        self._tramos("02061", ["140100160", "140100150", "140100140", "140100130", "140100120"])

    def test_entrada_desde_levante_a_la_010(self):
        # La bifurcación y las vías coincidentes a su altura no bastan.
        self._tramos("08072", ["130400070", "130400053", "140100035"])

    def test_ambos_sentidos_entre_alcolea_y_cordoba(self):
        # No inferir el paso en ancho ibérico a partir de las vías próximas
        # a los andenes de Córdoba. La 440 queda separada en Rabanales.
        ids = ["044000130", "044000140", "044000170"]
        self._tramos("13202", ids)
        self._tramos("13203", ids[::-1])
