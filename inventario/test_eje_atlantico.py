"""Extremos contrastados independientemente en el Eje Atlántico."""

from unittest import TestCase

from shapely import LineString
from shapely.ops import substring

import eje_atlantico as eje
from red import Network


class EjeAtlantico(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.red = Network.read({"23005"})
        cls.s = cls.red.sections

    def test_vigo_empieza_en_el_punto_de_parada(self):
        tramos = sorted(
            (p for p in self.red.parts.values() if p.section.key == eje.VIGO), key=lambda p: p.start
        )
        self.assertEqual(
            [(t.a, t.b, t.length) for t in tramos],
            [("fondo-850", "08223", 148), ("08223", "08224", 11407)],
        )

    def test_en_angueira_el_tronco_pertenece_a_la_salida_hacia_osebe(self):
        p, u, o = [self.s[k] for k in (eje.PADRON, eje.ULLA, eje.OSEBE)]
        self.assertEqual((p.length, u.length, o.length), (6719, 12817, 12610))
        self.assertEqual(u.length + o.length, 13036 + 12391)
        self.assertEqual(p.path.coords[-1], u.path.coords[-1])
        self.assertEqual(p.path.coords[-1], o.path.coords[0])
        self.assertGreater(p.path.hausdorff_distance(u.path), 1000)

    def test_los_dos_itinerarios_comparten_ambas_agujas(self):
        a, b = [self.s[k] for k in (eje.DIRECTA, eje.PORTELA)]
        self.assertEqual((a.length, b.length), (4081, 4100))
        for i in [0, -1]:
            self.assertEqual(a.path.coords[i], b.path.coords[i])
        self.assertEqual(self.s[eje.PONTEVEDRA].path.coords[-1], a.path.coords[0])
        self.assertEqual(self.s[eje.VILAGARCIA].path.coords[0], a.path.coords[-1])
        self.assertGreater(a.path.hausdorff_distance(b.path), 280)

    def test_no_se_completa_por_la_otra_via_ni_con_un_hueco_interior(self):
        p = next(t for t in self.red.parts.values() if t.section.key == eje.DIRECTA)
        directo = self.s[eje.DIRECTA].path
        ramal = self.s[eje.PORTELA].path
        (nombre,) = eje.TRAMOS[eje.DIRECTA]

        def prueba(traza, spans):
            datos = (spans, [nombre], 7.8, {"línea": eje.EJE})
            return eje.extremos(datos, p, {nombre: traza})[0]

        parcial = [(48, p.length - 51)]
        self.assertEqual(prueba(directo.reverse(), parcial), [(0, p.length)])
        for via in [directo, ramal.reverse(), substring(directo, 1, directo.length).reverse()]:
            self.assertEqual(prueba(via, parcial), parcial)
        for spans in [[(0, 20), (25, p.length)], [(101, p.length)], [(0, p.length - 110)]]:
            self.assertEqual(prueba(directo.reverse(), spans), spans)

    def test_portela_solo_admite_la_continuidad_en_orden_hasta_faxil(self):
        partes = sorted(
            (p for p in self.red.parts.values() if p.section.key == eje.PORTELA),
            key=lambda p: p.start,
        )
        sur, norte = partes
        self.assertEqual(sur.b, "23005")
        self.assertEqual(norte.a, "23005")
        a, b = eje.TRAMOS[eje.PORTELA]
        ruta = {a: norte.geometry.reverse(), b: sur.geometry.reverse()}

        def prueba(vias, spans):
            return eje.extremos((spans, [a], 0.1, {"línea": eje.VARIANTE}), norte, vias)[0]

        intervalos = [(0, norte.length - 24)]
        self.assertEqual(prueba(ruta, intervalos), [(0, norte.length)])
        self.assertEqual(prueba({a: ruta[a]}, intervalos), intervalos)
        # Aunque la discontinuidad mida centímetros se exige un único recorrido.
        x, y = ruta[b].coords[0]
        desplazada = LineString([(x + 0.02, y), *ruta[b].coords[1:]])
        self.assertEqual(prueba({a: ruta[a], b: desplazada}, intervalos), intervalos)
        en_estacion = [(2, norte.length)]
        self.assertEqual(prueba(ruta, en_estacion), en_estacion)
