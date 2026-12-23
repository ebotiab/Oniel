"""Una parada en Montijo entre los dos enlaces con la 026."""

from unittest import TestCase

from contraste_horario import enlaces_de_montijo

VIA = "lav-plasencia-badajoz:"
GRANJA = "ramal-merida:bif-granja-las-encinas:aljucen"
MONTIJO = VIA + "bif-montijo-este-026:bif-montijo-oeste-026"
ISLA = VIA + "bif-granja-las-encinas:bif-la-isla-026"
DIRECTOS = {ISLA, MONTIJO}
RECORRIDO = {
    "ramal-merida:aljucen:merida",
    "enlace-aljucen-la-garrovilla:aljucen:bif-la-isla",
    "enlace-bif-la-isla:bif-la-isla:bif-la-isla-026",
    VIA + "bif-la-isla-026:bif-montijo-este-026",
    "enlace-montijo-este:bif-montijo-este-026:bif-montijo-este",
    "la-isla-san-nicolas:bif-montijo-este:montijo",
    "la-isla-san-nicolas:montijo:montijo-el-molino",
    "la-isla-san-nicolas:montijo-el-molino:bif-montijo-oeste",
    "enlace-montijo-oeste:bif-montijo-oeste:bif-montijo-oeste-026",
    VIA + "bif-montijo-oeste-026:bif-san-nicolas",
}
TODOS = RECORRIDO | DIRECTOS | {GRANJA}
PASO = [
    (k, 1)
    for k in """045200130:0-6067 045200145:0-4560 045200145:4560-5483
 150260110:0-9027 520-ME:0-415 045200147:9497-12059 045200148:0-610
 045200148:610-1208 520-MO:0-432 150260120:1992-2802 150260130:0-16034
 045200157:16052-17177 045200160:0-15710""".split()
]
GIRO = [("055100005:0-1487", 1), ("045200130:0-6067", -1)]
RECTO = [("045200120:3213-31332", 1)]
PARADAS = ["merida", "montijo", "badajoz"]


class EnlacesDeMontijo(TestCase):
    def test_por_caceres_se_entra_y_se_sale_por_aljucen(self):
        ida = GIRO + PASO
        llamadas = ["caceres", *PARADAS]
        esperado = RECORRIDO | {GRANJA}
        self.assertEqual(enlaces_de_montijo(TODOS, llamadas, ida), esperado)
        vuelta = [(k, -d) for k, d in ida[::-1]]
        self.assertEqual(enlaces_de_montijo(TODOS, llamadas[::-1], vuelta), esperado)
        self.assertIsNone(enlaces_de_montijo(TODOS - {GRANJA}, llamadas, ida))
        self.assertIsNone(enlaces_de_montijo(TODOS, llamadas, GIRO + ida))
        self.assertIsNone(enlaces_de_montijo(TODOS, llamadas, RECTO + PASO))

    def test_el_18770_desde_guarena_pasa_una_vez_por_aljucen(self):
        paradas = ["guarena", *PARADAS]
        secuencia = RECTO + PASO
        self.assertEqual(enlaces_de_montijo(TODOS, paradas, secuencia), RECORRIDO)
        for omitido in RECORRIDO:
            self.assertIsNone(enlaces_de_montijo(TODOS - {omitido}, paradas, secuencia))
        for i, k in enumerate(secuencia):
            if k[0].startswith("520-ME:"):
                continue
            otros = secuencia[:i] + secuencia[i + 1 :]
            self.assertIsNone(enlaces_de_montijo(TODOS, paradas, otros))
        self.assertIsNone(enlaces_de_montijo(TODOS, paradas, GIRO + PASO))
        self.assertIsNone(enlaces_de_montijo(TODOS, paradas[::-1], secuencia))

    def test_los_que_paran_en_la_garrovilla_y_los_directos_quedan_fuera(self):
        llamadas = ["merida", "garrovilla-las-vegas", "montijo", "montijo-el-molino", "badajoz"]
        otro = [k for k in PASO if not k[0].startswith("520-ME:")]
        self.assertEqual(enlaces_de_montijo(TODOS, llamadas, otro), TODOS)
        self.assertIsNone(enlaces_de_montijo(TODOS, llamadas, RECTO + PASO))
        self.assertEqual(enlaces_de_montijo(DIRECTOS, ["caceres", "badajoz"], []), DIRECTOS)

    def test_sin_parada_en_montijo_pasan_a_la_026_en_la_isla(self):
        nuevas = [
            ("150260110:9027-10889", 1),
            ("150260120:0-1992", 1),
            ("150260120:1992-2802", 1),
        ]
        ida = GIRO + PASO[:4] + nuevas + PASO[10:]
        paradas = ["caceres", "merida", "badajoz"]
        vias = {
            GRANJA,
            ISLA,
            MONTIJO,
            "ramal-merida:aljucen:merida",
            "enlace-aljucen-la-garrovilla:aljucen:bif-la-isla",
            "enlace-bif-la-isla:bif-la-isla:bif-la-isla-026",
            VIA + "bif-la-isla-026:bif-montijo-este-026",
            VIA + "bif-montijo-oeste-026:bif-san-nicolas",
        }
        vuelta = [(k, -d) for k, d in ida[::-1]]
        self.assertEqual(enlaces_de_montijo(vias, paradas, ida), vias - {ISLA})
        self.assertEqual(enlaces_de_montijo(vias, paradas[::-1], vuelta), vias - {ISLA})
        # Falta un enlace o el tren no gira en Mérida.
        self.assertIsNone(enlaces_de_montijo(vias - {GRANJA}, paradas, ida))
        self.assertEqual(enlaces_de_montijo(vias, paradas, ida[2:]), vias)
