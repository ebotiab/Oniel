"""Casos físicos de una unión de líneas e incidencias del calendario."""

import unittest

from horas_enlaces import codigo_por_nodo, cruces, revisar

INDICE = {
    "nodes": [
        {"id": "b", "adif_code": "00002"},
        {"id": "madrid-puerta-de-atocha", "adif_code": "60000"},
    ]
}
PASO = ["alfa:a:b", True, "estimado", 900.0, 1000.0]
OTRO = ["beta:b:c", True, "estimado", 1000.0, 1200.0]


def viaje(*pasos, paradas=None):
    return {
        "edición": "x",
        "viaje": "y",
        "número": "00010",
        "operador": "renfe",
        "días": ["2026-12-15", "2026-12-19"],
        "pasos": list(pasos),
        "paradas": paradas or [],
    }


class TestEnlaces(unittest.TestCase):
    def comprobar(self, *pasos, paradas=None):
        resultado = list(cruces(viaje(*pasos, paradas=paradas), codigo_por_nodo(INDICE)))
        self.assertEqual(len(resultado), 1)
        return resultado[0]

    def test_ambos_sentidos_y_orden(self):
        self.assertEqual(self.comprobar(OTRO, PASO)["estado"], "paso continuo")
        vuelta = self.comprobar(
            ["alfa:a:b", False, "estimado", 1000, 1100], ["beta:b:c", False, "estimado", 700, 1000]
        )
        self.assertEqual(vuelta["tramos"], ["beta:b:c", "alfa:a:b"])
        self.assertEqual(vuelta["diferencia_s"], 0)

    def test_una_espera_necesita_parada_y_horas(self):
        despues = [*OTRO[:3], 1060, 1200]
        self.assertEqual(
            self.comprobar(PASO, despues, paradas=[["00002", 1000, 1060]])["estado"],
            "parada coincidente",
        )
        for llamada in (["otro", 1000, 1060], ["00002", 900, 1060]):
            self.assertEqual(
                self.comprobar(PASO, despues, paradas=[llamada])["estado"],
                "intervalo por justificar",
            )
        self.assertEqual(
            self.comprobar(PASO, OTRO, paradas=[["00002", 1000, 1060]])["estado"],
            "parada por contrastar",
        )

    def test_atocha_con_dos_codigos(self):
        a = ["tunel:madrid-puerta-de-atocha:recoletos", False, "estimado", 2100, 2250]
        b = ["sur:madrid-puerta-de-atocha:planetario", True, "estimado", 2400, 2710]
        for id_ in ("18000", "60000"):
            self.assertEqual(
                self.comprobar(b, a, paradas=[[id_, 2250, 2400]])["estado"], "parada coincidente"
            )

    def test_solape_y_falta_de_hora_no_se_compensan(self):
        solape = self.comprobar(PASO, [*OTRO[:3], 999.7, 1200])
        self.assertEqual(solape["estado"], "solape")
        self.assertEqual(solape["diferencia_s"], -0.3)
        self.assertEqual(
            self.comprobar(PASO, [*OTRO[:3], None, None])["estado"], "sin hora en el enlace"
        )
        self.assertEqual(
            self.comprobar(PASO, [OTRO[0], False, *OTRO[2:]])["estado"], "sentido por revisar"
        )
        self.assertEqual(
            self.comprobar(PASO, [OTRO[0], None, *OTRO[2:]])["estado"], "sentido por revisar"
        )

    def test_no_se_presupone_la_correspondencia_de_las_segundas_pasadas(self):
        self.assertEqual(
            self.comprobar(PASO, OTRO, [PASO[0], False, "estimado", 1200, 1300])["estado"],
            "varias visitas",
        )
        self.assertEqual(
            list(cruces(viaje(PASO, ["alfa:b:c", True, "estimado", 1000, 1100]), {})), []
        )

    def test_periodo_y_duplicados(self):
        v = viaje(PASO, [*OTRO[:3], 999, 1200])
        r = revisar([v], INDICE, "2026-12-16")
        self.assertEqual(r["viajes"], 1)
        self.assertEqual(r["pendientes"][0]["días"], 1)
        self.assertEqual(r["pendientes"][0]["primero"], "2026-12-19")
        for filas in (
            [v, v],
            [v | {"días": v["días"] * 2}],
            [viaje(PASO[:3])],
            [viaje(PASO, [*OTRO[:3], 1200, 1199])],
            [],
        ):
            with self.assertRaises(ValueError):
                revisar(filas, INDICE, "2026-12-16")
