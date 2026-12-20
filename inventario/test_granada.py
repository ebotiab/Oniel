"""Condiciones mínimas para distinguir el camino de Granada de la obra y la 464."""

import gzip
import json
import unittest
from dataclasses import replace
from hashlib import sha256

from shapely import LineString, Point
from shapely.affinity import translate
from shapely.ops import substring

from granada import (
    CHANA,
    ENTRADA,
    LINEA,
    QUEJIGARES,
    SALIDA,
    SANTA,
    TOCON,
    aguja_chana,
    comprobar_estado,
    empalmar,
    salida_santa_ana,
    unir,
    verificar_confluencia,
    via,
)
from pertus import TO_GRID
from red import ROOT, Network, checked_path


class Granada(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fuentes = json.loads((ROOT / "fuentes.json").read_bytes())
        cls.secciones = Network.read(set()).sections

    def archivo(self, k):
        return checked_path(self.fuentes, k, ROOT)

    def test_el_tubo_norte_no_se_admite_como_operativo(self):
        estados = json.loads(gzip.decompress(self.archivo("ign-036-estados").read_bytes()))
        norte, sur = "FFCC_TR180000000195", "FFCC_TR180000000367"
        comprobar_estado(estados[norte], norte, "underConstruction")
        comprobar_estado(estados[sur], sur, "functional")
        with self.assertRaisesRegex(ValueError, "estado"):
            comprobar_estado(estados[norte], norte, "functional")
        with self.assertRaisesRegex(ValueError, "otro tramo"):
            comprobar_estado(estados[sur], norte, "functional")
        alterada = {**estados[sur], "sha256": sha256(b"").hexdigest()}
        with self.assertRaisesRegex(ValueError, "huella"):
            comprobar_estado(alterada, sur, "functional")

    def test_el_eje_curvo_sigue_ambas_bocas_pero_no_la_recta_del_tunel(self):
        sur = self.secciones[QUEJIGARES].granada.recorrido
        tunel = via(self.archivo, 209507609, "1435", 1753716472, tunel=True)
        a, b = (Point(tunel.coords[i]) for i in [0, -1])
        for p in (a, b):
            self.assertLess(sur.distance(p), 0.6)
        arco = substring(sur, sur.project(a), sur.project(b))
        self.assertGreater(arco.hausdorff_distance(tunel), 70)
        self.assertGreater(arco.length, tunel.length + 25)

    def test_sin_saltos_ni_empalmes_fuera_de_la_seccion(self):
        oeste = LineString([(0, 0), (2, 0)])
        este = LineString([(4, 0), (6, 0)])
        with self.assertRaisesRegex(ValueError, "Discontinuidad"):
            unir([oeste, este])
        with self.assertRaisesRegex(ValueError, "empalme"):
            empalmar(oeste, este, 5)

    def test_los_tres_carriles_no_se_pueden_leer_como_via_solo_estandar(self):
        for identificador, aguja in [
            (1135684127, 2197304225),
            (375833910, 2329240509),
            (530607039, 10958058855),
        ]:
            with self.subTest(via=identificador):
                with self.assertRaisesRegex(ValueError, "ancho"):
                    via(self.archivo, identificador, "1435", aguja)

    def test_chana_no_se_completa_por_proximidad(self):
        control = self.secciones[TOCON].granada
        clave = LINEA + ":pb-illora:bif-la-chana"
        tramos = {clave: LineString(list(control.llegada.coords)[::-1]), CHANA: control.salida}
        self.assertIsNotNone(aguja_chana(tramos, control))
        self.assertIsNone(aguja_chana({clave: tramos[clave]}, control))
        self.assertIsNone(
            aguja_chana({**tramos, CHANA: translate(control.salida, xoff=0.25)}, control)
        )
        mod = replace(control, llegada=translate(control.llegada, yoff=1))
        self.assertIsNone(aguja_chana(tramos, mod))
        medicion = ([(0, 800)], {clave}, 2, {"fuente": "ign-036-tocon"})
        # Nunca se acredita un tramo anterior al arco de confluencia.
        self.assertEqual(verificar_confluencia(medicion, tramos, control, 1000), medicion)
        self.assertEqual(verificar_confluencia(medicion, {}, control, 1000), medicion)

    def test_santa_ana_necesita_la_parada_y_el_tramo_de_la_030(self):
        control = self.secciones[SANTA].granada
        p = Point(TO_GRID(-4.719526, 37.070194))
        linea = {
            "nodes": [
                {
                    "id": "antequera-santa-ana",
                    "adif_code": "02003",
                    "lon": -4.719526,
                    "lat": 37.070194,
                }
            ]
        }
        salida = {SALIDA: control.salida}
        self.assertIsNone(salida_santa_ana(linea, linea, salida, {}, control))
        otra = {"nodes": [dict(linea["nodes"][0], adif_code="02004")]}
        previos = {ENTRADA: LineString([*list(control.llegada.coords)[::-1][:-1], p.coords[0]])}
        self.assertIsNone(salida_santa_ana(otra, linea, salida, previos, control))
        self.assertIsNone(salida_santa_ana(linea, otra, salida, previos, control))
        self.assertIsNotNone(salida_santa_ana(linea, linea, salida, previos, control))
