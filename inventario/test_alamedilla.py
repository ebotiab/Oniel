"""Cruces de Ávila y Salamanca y sentido de la última parada."""

import json
from datetime import date
from unittest import TestCase
from urllib.parse import parse_qs, urlsplit

from shapely.ops import substring

import alamedilla
import salida_avila as av
from agujas import sin_repetir
from cotejo import por_avila
from red import ROOT, Part, Section, checked_path, features, project
from test_pinar import manifest


def lines(*parts):
    data = manifest(*[(k, g.coords) for k, g in parts])
    for entry in data.values():
        for segment in entry["segments"]:
            segment["status"] = "disponible"
            segment["tracks"] = 2 if segment["id"] == av.COMUN else 1
    return data


class TestAgujas(TestCase):
    @classmethod
    def setUpClass(cls):
        fuentes = json.loads((ROOT / "fuentes.json").read_bytes())
        v = features(fuentes, "tramos", "CODTRAMO")

        def eje(k):
            return project(v[k])

        def archivo(k):
            return checked_path(fuentes, k)

        def parte(k, a, b, metros, hasta, referencia):
            s = Section("adif", k, k[2:5], a, b, metros, "1668", eje(k), contraste_ign=referencia)
            return Part(s, a, b, 0, hasta)

        cls.avila = parte(av.AVILA, "10400", "34002", 36100, 15725, av.avila(archivo, eje))
        cls.salamanca = parte(av.ALAMEDILLA, "30100", "30110", 900, 900, av.salamanca(archivo, eje))
        cls.osm = {
            n: av.via(archivo, n)
            for n in (195074104, 400877193, 400877194, 23564572, 400830393, 42998322)
        }

    def test_solo_una_vez_hasta_la_aguja(self):
        def medir(a, b):
            return list(sin_repetir([(av.AVILA, a, b)]))

        self.assertEqual(
            medir(0, 15725),
            [(av.LLEGADA, 22784, 22828), (av.NORTE, 0, 486), (av.AVILA, 538, 15725)],
        )
        self.assertEqual(medir(12, 44), [(av.LLEGADA, 22796, 22828)])
        self.assertEqual(medir(44, 291), [(av.NORTE, 0, 243)])
        self.assertEqual(medir(291, 540), [(av.NORTE, 243, 486), (av.AVILA, 538, 540)])
        self.assertEqual(medir(15725, 36100), [(av.AVILA, 15725, 36100)])
        with self.assertRaises(ValueError):
            medir(0, 36101)

    def test_desde_avila_se_cruza_la_otra_via_antes_de_separarse(self):
        salida = self.osm[195074104].reverse()
        cruce = av.union([self.osm[400877193], self.osm[400877194]])
        rama = self.osm[23564572]
        camino = self.avila.geometry
        cola = substring(camino, camino.project(av.Point(rama.coords[-1])) + 50, camino.length)
        inicio = substring(camino, 0, camino.project(av.Point(salida.coords[0])) - 20)
        salida = av.LineString([*inicio.coords, *salida.coords])
        data = lines(
            (av.COMUN, salida),
            (av.ESCAPE, cruce),
            (av.RAMA, av.LineString([*rama.coords, *cola.coords])),
        )
        self.assertEqual(por_avila(self.avila, data)[0], [(0, 15725)])
        data[f"lines/{av.TRONCO}.json"]["segments"][0]["tracks"] = 1
        self.assertIsNone(por_avila(self.avila, data))
        self.assertIsNone(por_avila(self.avila, lines((av.COMUN, salida), (av.RAMA, rama))))

    def test_no_confunde_el_acceso_desde_medina_con_el_de_penaranda(self):
        eje = self.salamanca.section.contraste_ign
        acceso = substring(eje, 0, 482)
        final = substring(eje, 482, eje.length)
        data = lines(
            (av.MEDINA, self.osm[42998322]),
            (av.DESVIO, self.osm[400830393]),
            (av.ACCESO, acceso),
            (av.FINAL, final),
        )
        self.assertEqual(por_avila(self.salamanca, data)[0], [(0, 900)])
        data[f"lines/{av.LINEA}.json"]["segments"][1]["status"] = "cerrado"
        self.assertIsNone(por_avila(self.salamanca, data))
        self.assertIsNone(por_avila(self.salamanca, lines((av.ACCESO, acceso), (av.FINAL, final))))


class TestAlamedilla(TestCase):
    def test_revisar_si_se_ofrece_un_regreso_o_si_faltan_calendarios(self):
        p = {
            "paradas": ["30110", "30100", "10000"],
            "tramos": [[alamedilla.SECTION, -1]],
            "operador": "renfe",
            "ámbito": "MD",
            "servicios": ["Regional"],
            "asignación": "asignado",
        }
        with self.assertRaisesRegex(ValueError, "sentido"):
            alamedilla.check_offer({"vuelta": p})
        with self.assertRaisesRegex(ValueError, "oferta"):
            alamedilla.check_offer({})
        self.assertFalse(
            alamedilla.reviewed(date(2027, 1, 25), {f"lines/{av.LINEA}.json": {"line": {}}}, {})
        )

    def test_la_api_permite_recorrer_la_via_en_sentido_contrario(self):
        red = [{"line": {"id": av.LINEA}}]

        def query(path):
            params = parse_qs(urlsplit(path).query)
            return {
                "routes": [
                    {
                        "node_ids": [params[k][0] for k in ("from", "to")],
                        "segment_ids": [av.FINAL],
                        "line_ids": [av.LINEA],
                        "reverse_node_ids": [],
                    }
                ]
            }, "abc"

        rows = alamedilla.verify_routes(red, "2026-12-20", query)
        self.assertEqual(len(rows), 2)
        self.assertIn("from=salamanca-la-alamedilla&", rows[1]["parámetros"])
        with self.assertRaises(ValueError):
            alamedilla.verify_routes(red, "2026-12-20", lambda _: ({"routes": []}, "abc"))
