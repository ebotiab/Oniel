"""Criterios y excepciones de los trenes de Mallorca."""

import json
from datetime import date
from unittest import TestCase

from contraste_mallorca import (
    INCA,
    LINEAS,
    REGISTRO,
    ROOT,
    clasificar,
    comprobar_visor,
    cuadro,
    leer_gtfs,
    resumen,
    verificar,
)


class ServiciosDeMallorca(TestCase):
    @classmethod
    def setUpClass(cls):
        ficha = json.loads((REGISTRO / "fuentes.json").read_bytes())["CTM"]
        archivo = ROOT / ficha["archivo"]
        verificar(archivo, ficha)
        cls.version, cls.dias = leer_gtfs(archivo, date(2026, 12, 18))

    def test_seis_patrones_con_las_paradas_comerciales(self):
        datos = resumen(self.dias)
        esperado = json.loads((REGISTRO / "medicion.json").read_bytes())
        self.assertEqual(self.version, esperado["edición"])
        self.assertEqual(datos, esperado["CTM"])
        self.assertEqual(datos["días"], 183)
        self.assertEqual(datos["distintos"], 22335)
        self.assertEqual(datos["repeticiones"], 102)
        self.assertEqual(len(datos["patrones"]), 6)
        for viaje in datos["patrones"]:
            self.assertGreater(viaje["distintos"], 0)
            self.assertEqual(viaje["servicio"], "Cercanías")

    def test_la_misma_cabecera_no_implica_la_misma_clase(self):
        t3 = LINEAS["T3"][1]
        self.assertEqual(clasificar("T3", "1", t3[::-1]), "Cercanías")
        for linea, sentido, paradas in [
            ("regional", "0", t3),
            ("T3", "0", INCA),
            ("T3", "0", t3[::-1]),
            ("T1", "1", t3[::-1]),
            ("T2", "0", t3),
            ("T3", "0", (*t3[:-1], "nueva", t3[-1])),
        ]:
            with self.assertRaises(ValueError):
                clasificar(linea, sentido, paradas)

    def test_no_se_prolonga_la_oferta_al_acabar_la_vigencia(self):
        self.assertEqual(max(self.dias), date(2027, 6, 18))
        with self.assertRaises(ValueError):
            leer_gtfs(ROOT / "originales/ctm_mallorca_2026-12-20.zip", date(2027, 6, 19))

    def test_se_conservan_las_excepciones_y_los_nocturnos(self):
        for dia in (date(2026, 12, 24), date(2026, 12, 31)):
            self.assertEqual(cuadro(dia), "vísperas")
            self.assertEqual(self.dias[dia].total(), 139)
        for dia in (date(2026, 12, 25), date(2027, 1, 1)):
            viajes = self.dias[dia]
            self.assertEqual(len(viajes), 87)
            self.assertEqual(viajes.total(), 138)
            self.assertEqual(sum(h[0] < "06:00" for _, _, h in viajes), 8)
        self.assertEqual(cuadro(date(2027, 1, 17)), "refuerzos")
        self.assertEqual(cuadro(date(2027, 1, 23)), "domingo o festivo")
        self.assertEqual(cuadro(date(2027, 3, 29)), "domingo o festivo")

    def test_hay_que_revisar_cualquier_alta_en_el_visor(self):
        with self.assertRaises(ValueError):
            comprobar_visor({"nodes": []}, {"datasets": [{"operator_id": "SFM"}]})
        with self.assertRaises(ValueError):
            comprobar_visor(
                {"nodes": [{"id": "inca", "lon": 2.91, "lat": 39.71}]}, {"datasets": []}
            )
