import unittest
from datetime import date

import autobuses_haro as bus


class AutobusesDeHaro(unittest.TestCase):
    def test_tres_horarios_cuatro_fechas_no_duplican_los_desplazamientos(self):
        datos = bus.calcular()
        self.assertEqual(list(datos), ["2026-11-08", "2026-11-12", "2026-11-17"])
        filas = datos["2026-11-17"]
        self.assertTrue(all(v == filas for v in datos.values()))
        self.assertEqual(len(filas), 20)
        self.assertEqual(len({(v["día"], v["número"]) for v in filas}), 20)
        self.assertEqual(len({(v["día"], v["tren"]) for v in filas}), 12)
        for f in filas:
            self.assertNotIn("81002", f["paradas"])
            self.assertEqual((f["paradas"][0], f["paradas"][-1]), bus.TREN[f["número"]])
            self.assertLess(f["salida_s"], f["llegada_s"])
            if f["número"] == "00437":
                self.assertEqual(f["salida_s"], 17 * 3600 + 57 * 60)
            if f["número"] == "00438":
                self.assertEqual(f["llegada_s"], 12 * 3600 + 54 * 60)
        self.assertNotIn(date(2026, 11, 28), bus.CORTES)

    def test_un_aviso_no_permite_suponer_trenes_que_faltan(self):
        with self.assertRaisesRegex(ValueError, "Revisar las ofertas"):
            bus.verificar({})

    def test_viajes_duplicados(self):
        d = bus.CORTES[0]
        with self.assertRaisesRegex(ValueError, "2 viajes"):
            bus.tramo({(d, "00438"): [1, 2]}, d, "00438")
