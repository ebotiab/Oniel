"""Las fuentes de Adif, IGN, OSM y Renfe se contrastan antes de leer el visor."""

import unittest
from collections import Counter
from datetime import datetime

import sol
from contraste_horario import checked_sol_train, expand


class Tuneles(unittest.TestCase):
    def test_la_300_tiene_dos_velocidades_en_el_interior_del_tunel(self):
        velocidades = sol.comprobar_vias()
        self.assertEqual(len(velocidades), 26)
        self.assertEqual(
            [velocidades[i] for i in [695991679, 1037434521, 192954968, 99791873]], [80, 80, 85, 85]
        )
        self.assertEqual(set(velocidades.values()), {35, 45, 50, 60, 80, 85})

    def test_el_mismo_tren_no_cuenta_dos_veces_por_repetir_la_posicion(self):
        puntos = list(sol.medir())
        unicos = {(r[0], r[1], r[3], r[4]) for r in puntos}
        self.assertEqual((len(puntos), len(unicos)), (112, 112))
        viajes = {(d, n) for d, n, _, _ in unicos}
        self.assertEqual(Counter(d.day for d, n in viajes), {16: 9, 17: 22, 18: 18, 19: 8})
        trenes = {n for d, n in viajes}
        self.assertEqual(len(trenes), 24)
        self.assertTrue({"00190", "00299", "17041", "18035", "18044", "18170"} <= trenes)
        self.assertFalse({"17100", "17106"} & trenes)
        for dia, n, viaje, _, _, d300, d900, stamp, f, _ in puntos:
            self.assertTrue(viaje.startswith(n))
            self.assertLessEqual(d300, 5)
            self.assertGreaterEqual(d900, 100)
            captura = datetime.fromisoformat(f)
            self.assertEqual(captura.date(), dia)
            self.assertLess(
                abs((captura - datetime.fromisoformat(stamp)).total_seconds() - 3600), 150
            )

    def test_el_refuerzo_termina_en_ciudad_real_para_ambos_regionales(self):
        def tramos(linea, nodos):
            puntos = nodos.split()
            return {f"{linea}:{a}:{b}" for a, b in zip(puntos[:-1], puntos[1:], strict=True)}

        via = tramos(
            "enlace-tunel-sol",
            "madrid-puerta-de-atocha paso-nuevos-ministerios-sol madrid-chamartin",
        )
        via |= tramos(
            "convencional-madrid-alcazar-cordoba",
            "madrid-puerta-de-atocha bif-planetario aranjuez castillejo-anover villasequilla tembleque el-romeral villacanas quero alcazar-de-san-juan cinco-casas manzanares",
        )
        via |= tramos("manzanares-ciudad-real", "manzanares daimiel almagro ciudad-real")
        periodo = "2026-12-15/2027-01-24"
        dias = expand(periodo)
        for tren, recorrido in [
            ("17041", "37200 94004 94002 50100 50002 60400 60301 60300 60203 60200 18000 17000"),
            ("18170", "17000 18000 60200 60300 60400 50002 50100 94002 94004 37200"),
        ]:
            p = {
                "operador": "renfe",
                "ámbito": "MD",
                "servicios": ["Regional"],
                "observaciones": ["sin tren Ciudad Real–Puertollano en el plan de refuerzo"],
                "calendario": {tren: periodo},
                "paradas": recorrido.split(),
                "huellas": [
                    ["renfe", tren, "a", "2026-12-15/2026-12-16"],
                    ["renfe", tren, "b", "2026-12-17/2027-01-24"],
                ],
            }
            self.assertTrue(checked_sol_train(p, dias, via))
            for cambio in [
                {"calendario": {"35824": periodo}},
                {"servicios": ["AVANT"]},
                {"observaciones": ["otro plan"]},
                {"paradas": [*p["paradas"], "37300"]},
                {"huellas": p["huellas"][:1]},
            ]:
                self.assertFalse(checked_sol_train(p | cambio, dias, via))
            self.assertFalse(checked_sol_train(p, dias - {"2026-12-16"}, via))
            self.assertFalse(checked_sol_train(p, dias, via | {"otra:ciudad-real:puertollano"}))
            self.assertFalse(
                checked_sol_train(
                    p, dias, {t.replace("enlace-tunel-sol", "enlace-atocha-chamartin") for t in via}
                )
            )
