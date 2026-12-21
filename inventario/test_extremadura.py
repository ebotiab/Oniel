"""Longitud compartida en El Chaparral y continuidad real en San Nicolás."""

import gzip
import json
from datetime import datetime
from unittest import TestCase
from zoneinfo import ZoneInfo

from shapely import LineString, Point
from shapely.affinity import translate
from shapely.ops import substring

import extremadura as ex
import romanos as r
from ejes import corridors, read_table
from red import ROOT, TO_GRID, Network, checked_path


class Extremadura(TestCase):
    @classmethod
    def setUpClass(cls):
        claves = {k for v in read_table("ejes") for k in v["secuencia"].split()[::2]}
        cls.red = Network.read(claves | {"37604"})
        cls.ejes = corridors(cls.red)

    def test_el_chaparral_separa_los_dos_brazos_en_la_aguja(self):
        a, b, c = [self.red.sections[k] for k in (ex.MONFRAGUE, ex.PLASENCIA, ex.DIRECTO)]
        self.assertEqual((a.length, b.length, c.length), (2226, 2616, 4781))
        self.assertEqual(a.length + b.length, 2176 + 2666)
        self.assertEqual(a.path.coords[-1], b.path.coords[0])
        self.assertEqual(c.path.coords[0], b.path.coords[0])
        self.assertEqual(self.red.points["B3500"], Point(b.path.coords[0]))
        with self.assertRaisesRegex(ValueError, "Solapamiento"):
            ex.bifurcacion(a.path, b.path, b.path)
        with self.assertRaisesRegex(ValueError, "aguja"):
            ex.bifurcacion(a.path, b.path, substring(c.path, 5, c.path.length))

    def test_la_026_llega_a_la_520_por_la_via_abierta(self):
        via = self.red.sections[ex.MONTIJO].path
        aguja = self.red.points["san-nicolas-comun"]
        self.assertLess(via.distance(aguja), 0.01)
        self.assertAlmostEqual(via.project(aguja), 16056, delta=4)
        after = self.ejes["026"].cut("san-nicolas-comun", "37606")
        self.assertEqual({q.part.section.line for q in after}, {"520"})

    def test_el_tunel_exige_acuerdo_entre_las_dos_bocas_y_el_eje(self):
        g = self.red.sections[ex.TUNEL].path
        corta = LineString([g.coords[0], g.coords[1]])
        with self.assertRaisesRegex(ValueError, "longitudes"):
            ex.comprobar_tunel(corta, corta, g)

    def test_san_nicolas_exige_ambos_accesos_y_distingue_las_dos_vias(self):
        (q,) = self.ejes["520"].cut("37604", "san-nicolas-comun")
        p = q.part
        via, enlace = p.section.san_nicolas
        base = ([(0, p.length - 146)], [ex.VIA_520], 5.0, {"línea": "la-isla-san-nicolas"})
        completo = ex.llegada_san_nicolas(p, base, via, enlace)
        self.assertEqual(completo[0], [(0, p.length)])
        self.assertEqual(completo[3]["últimos_m"], 146)
        for manual in [
            (via, via),
            (enlace, via),
            (via, None),
            (None, enlace),
            (via.reverse(), enlace),
            (substring(via, 0, via.length - 0.4), enlace),
            (via, substring(enlace, 0, enlace.length - 0.3)),
        ]:
            self.assertEqual(ex.llegada_san_nicolas(p, base, *manual), base)
        incompleto = ([(0, p.length - 500)], *base[1:])
        self.assertEqual(ex.llegada_san_nicolas(p, incompleto, via, enlace), incompleto)

    def test_los_romanos_necesita_la_026_completa_y_distinta_de_la_518(self):
        fuentes = json.loads((ROOT / "fuentes.json").read_text())
        via = r.cadena(lambda k: checked_path(fuentes, k))
        directa, antigua = [self.red.sections[k] for k in (r.DIRECTA, r.ANTIGUA)]
        self.assertEqual((directa.length, antigua.length), (2892, 4190))
        eje, otra = directa.path, antigua.path
        self.assertEqual(
            r.verificar(eje, otra, via),
            {
                "cota_de_distancia_m": 3.54,
                "separación_interior_518_m": 1091.7,
            },
        )
        self.assertIsNone(r.verificar(eje, eje, via))
        self.assertIsNone(r.verificar(eje, otra, otra))
        self.assertIsNone(r.verificar(eje, otra, via.reverse()))
        self.assertIsNone(
            r.verificar(eje, otra, substring(via, 0, via.project(Point(eje.coords[-1])) - 5))
        )
        self.assertIsNone(r.verificar(eje, otra, translate(via, xoff=14, yoff=16)))
        # Ni siquiera con los extremos correctos basta una recta entre las dos agujas.
        self.assertIsNone(r.verificar(eje, otra, LineString([eje.coords[0], eje.coords[-1]])))

    def test_posiciones_interiores_de_los_romanos_en_ambos_sentidos(self):
        fuentes = json.loads((ROOT / "fuentes.json").read_text())
        directa, antigua = [self.red.sections[k].path for k in (r.DIRECTA, r.ANTIGUA)]
        claves = set()
        circulaciones = {}
        for fila in read_table("los-romanos"):
            clave = fila["fuente"]
            self.assertNotIn(clave, claves)
            claves.add(clave)
            with gzip.open(checked_path(fuentes, clave)) as f:
                datos = json.load(f)
            hora = datetime.fromtimestamp(
                int(datos["header"]["timestamp"]), ZoneInfo("Europe/Madrid")
            )
            dia, tren, viaje = fila["día"], fila["número"], fila["viajes"]
            self.assertEqual(hora.date().isoformat(), dia)
            self.assertEqual(viaje[:5], tren)
            entidades = [
                e["vehicle"]
                for e in datos["entity"]
                if e.get("vehicle", {}).get("trip", {}).get("tripId", "").startswith(tren)
            ]
            self.assertEqual(sorted(e["trip"]["tripId"] for e in entidades), viaje.split())
            (posicion,) = {
                (e["position"]["longitude"], e["position"]["latitude"]) for e in entidades
            }
            punto = Point(*TO_GRID(*posicion))
            self.assertLess(directa.distance(punto), 0.2)
            self.assertGreater(antigua.distance(punto), 80)
            circulaciones.setdefault((dia, tren), []).append((hora, directa.project(punto)))
        self.assertEqual(len(claves), 25)
        self.assertEqual(len(circulaciones), 10)
        self.assertEqual(
            {n for d, n in circulaciones},
            {"18775", "00299", "00190", "17902", "17907", "17026", "17012"},
        )
        sentidos = set()
        for tramo in circulaciones.values():
            tramo.sort()
            for (inicio, a), (fin, b) in zip(tramo, tramo[1:], strict=False):
                self.assertLess(inicio, fin)
                self.assertNotEqual(a, b)
                sentidos.add(a < b)
        self.assertEqual(sentidos, {False, True})
