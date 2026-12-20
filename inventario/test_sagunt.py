"""Distinción del itinerario hacia los andenes de Sagunt."""

import json
from dataclasses import replace
from unittest import TestCase

from shapely import LineString
from shapely.affinity import translate
from shapely.ops import substring

import sagunt
from guadarrama import troncales
from red import ROOT, Network, Part, checked_path


class Muestreo(TestCase):
    def test_solo_se_reutiliza_el_mismo_par_orientado_con_el_mismo_limite(self):
        guia = LineString([(0, 0), (3, 0)])
        eje = translate(guia, yoff=2)
        sagunt.seguir.cache_clear()
        self.assertTrue(sagunt.seguir(eje, guia, 2))
        self.assertTrue(sagunt.seguir(LineString(eje.coords), guia, 2))
        self.assertEqual(sagunt.seguir.cache_info().hits, 1)
        self.assertFalse(sagunt.seguir(eje, guia, 1))
        self.assertFalse(sagunt.seguir(eje, guia.reverse(), 2))
        self.assertFalse(sagunt.seguir(eje.reverse(), guia, 2))
        self.assertFalse(sagunt.seguir(translate(eje, yoff=1), guia, 2))


class AgujaSagunt(TestCase):
    @classmethod
    def setUpClass(cls):
        sections = Network.read(set()).sections
        p = sections[sagunt.VIAJEROS]
        cls.ramal = sections[sagunt.MERCANCIAS]
        cls.part = Part(p, p.origin, p.destination, 0, p.length)
        cls.eje = p.path
        cls.resultado = ([(78, 1200)], [sagunt.TRAMO], 11.5, {"alternativa": sagunt.MERCANCIAS})

    def test_ign_une_las_tres_vias_y_valida_ancho_y_estado(self):
        self.assertEqual(self.part.a, "B6722")
        self.assertEqual(self.part.b, "65200")
        self.assertEqual(self.part.length, 1200)
        salida = sagunt.ampliar(self.resultado, self.part, self.ramal, self.eje)
        self.assertEqual(salida[0], [(0, 1200)])
        self.assertEqual(salida[3]["aguja"]["hasta_m"], 78)
        self.assertEqual(salida[3]["comparación_por_distancia_desde_m"], 78)
        self.assertNotIn("aguja", self.resultado[3])

    def test_no_basta_llegar_a_la_misma_aguja(self):
        for via in (
            None,
            self.ramal.path.reverse(),
            self.eje.reverse(),
            substring(self.eje, 0, 180),
            translate(self.eje, 0, 0.8),
        ):
            self.assertEqual(
                sagunt.ampliar(self.resultado, self.part, self.ramal, via), self.resultado
            )
        desvio = LineString(
            [
                self.eje.coords[0],
                self.ramal.path.interpolate(-45).coords[0],
                *substring(self.eje, 85, self.eje.length).coords,
            ]
        )
        self.assertEqual(
            sagunt.ampliar(self.resultado, self.part, self.ramal, desvio), self.resultado
        )

    def test_no_completa_otras_lagunas_ni_tramos_de_otro_origen(self):
        for spans in ([(78, 1170)], [(78, 600), (660, 1200)], [(200, 1200)]):
            prev = (spans, *self.resultado[1:])
            self.assertEqual(sagunt.ampliar(prev, self.part, self.ramal, self.eje), prev)
        for part in (
            replace(self.part, start=1),
            replace(self.part, section=replace(self.part.section, contraste_ign=None)),
        ):
            self.assertEqual(
                sagunt.ampliar(self.resultado, part, self.ramal, self.eje), self.resultado
            )

    def test_no_admite_el_ramal_de_mercancias_como_acceso_a_los_andenes(self):
        ficha = json.loads((ROOT / "fuentes.json").read_bytes())
        arcos = troncales(checked_path(ficha, "ign-610-sag-eje", ROOT), sagunt.ARCOS)
        a, b, c = arcos
        for grupo in ((a, c, b), (a.reverse(), b, c), (a, b, c.reverse())):
            with self.assertRaises(ValueError):
                sagunt.aguja(grupo, self.eje, self.ramal.path)
