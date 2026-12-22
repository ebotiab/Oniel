"""Pruebas del contraste de la prolongación excepcional a Hendaia."""

import gzip
import json
import unittest
from datetime import date

from bidasoa import BASE, LineString, comparar, cortar, encadenar, entre


class Bidasoa(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d = json.loads(json.dumps(comparar(), ensure_ascii=False))

    def test_los_elementos_de_osm_se_archivan_sin_autoria_individual(self):
        fuentes = json.loads((BASE / "fuentes.json").read_bytes())
        for nombre in ("osm-10025269", "osm-10025159"):
            ficha = fuentes[nombre]
            self.assertRegex(ficha["sha256_descarga"], "^[0-9a-f]{64}$")
            archivo = BASE / ficha["fichero"]
            datos = json.loads(gzip.decompress(archivo.read_bytes()))
            for elemento in datos["elements"]:
                self.assertTrue({"user", "uid", "changeset"}.isdisjoint(elemento))

    def test_informe(self):
        self.assertEqual(self.d, json.loads((BASE / "contraste.json").read_bytes()))

    def test_detalle_por_servicio_no_por_marca(self):
        d = self.d
        self.assertEqual(d["edición_anterior"]["directos_en_ambos_sentidos"], 0)
        self.assertEqual(d["edición_nueva"]["directos_en_ambos_sentidos"], 1)
        self.assertEqual(d["nuevo"]["fechas"], ["2027-01-02"])
        self.assertEqual(d["nuevo"]["línea"], "FCC")
        self.assertEqual(d["nuevo"]["sentido"], "1")
        self.assertEqual(d["número_de_paradas"], 60)
        c = d["edición_nueva"]
        self.assertEqual((c["trenes_día"]["FCC"], c["fcc_con_lezama"]), (288, 287))
        self.assertEqual([x[1] for x in c["salidas_a_hendaia"]], ["T1", "FCC", "T1"])
        self.assertEqual(
            [x[4] for x in c["salidas_a_hendaia"]], ["20:47:00", "20:58:00", "21:02:00"]
        )

    def test_todo_el_calendario(self):
        d = self.d
        self.assertEqual(d["bajas_E1"], {"2026-12-21": 169, "2027-01-02": 1})
        self.assertEqual(d["altas_E1"], {"2027-01-31": 119})
        huecos = sorted(
            str(f) for f in entre(date(2027, 1, 4), date(2027, 1, 29)) if f.weekday() < 5
        )
        self.assertEqual(d["edición_nueva"]["días_sin_E1"], huecos)
        self.assertEqual(
            d["cambio_hasta_pasaia"]["después"],
            [["Altzola-Elgoibar", "19:26:00", "19:26:00"], ["Pasaia", "20:55:00", "20:58:00"]],
        )

    def test_mismo_eje_en_dos_sentidos(self):
        d = self.d
        self.assertLess(d["distancia_entre_ejes_hausdorff_m"], 10)
        self.assertEqual(d["separación_en_el_límite_m"], 0)
        self.assertLess(d["distancia_del_cruce_gtfs_m"], 3)
        for lado, metros, sin_velocidad in (("ida", 13500.52, 4), ("vuelta", 13516.13, 6)):
            r = d[lado]
            self.assertAlmostEqual(r["extensión_española_m"], metros, places=2)
            self.assertEqual(r["frontera"], [-1.7855653, 43.3500313])
            self.assertEqual(r["etiquetas_observadas"]["maxspeed"]["sin dato"], sin_velocidad)
            self.assertEqual(r["etiquetas_observadas"]["gauge"], {"1000": 61})
            self.assertEqual(r["etiquetas_observadas"]["voltage"], {"1500": 61})
            p = r["paradas_españolas"]
            self.assertEqual(len(p), 10)
            self.assertEqual(p[0]["nombre"], "Pasaia")
            self.assertLess(p[-1]["desde_pasaia_m"], metros)
            self.assertEqual(
                [x["gtfs"] for x in p], [x[0] for x in d["horas_en_la_prolongación"][:-1]]
            )
            self.assertTrue(
                all(
                    b["desde_pasaia_m"] > a["desde_pasaia_m"]
                    for a, b in zip(p, p[1:], strict=False)
                )
            )

    def test_discontinuidad_o_retorno(self):
        for nodos in ([5, 6], [1, 2]):
            with self.assertRaises(ValueError):
                encadenar(
                    [10, 11, 12],
                    {10: {"nodes": [0, 1]}, 11: {"nodes": [1, 2]}, 12: {"nodes": nodos}},
                )

    def test_sin_cruce_o_mas_de_uno(self):
        eje = LineString([(0, 0), (10, 0)])
        for puntos in ([(0, 1), (10, 1)], [(0, -1), (5, 1), (10, -1)]):
            with self.assertRaisesRegex(ValueError, "único cruce"):
                cortar(eje, LineString(puntos))
