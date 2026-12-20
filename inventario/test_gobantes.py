"""El enlace de Gobantes evita los dos lados de la estación de Santa Ana."""

from unittest import TestCase

from contraste_horario import enlace_de_gobantes, station_path

TRAZA = [["140300075:0-46425", -1], ["140140100:0-8585", 1], ["140360020:0-7669", 1]]
PARADAS = ["malaga-maria-zambrano", "antequera-av"]
ENLACE = "enlace-gobantes-bobadilla:bif-gobantes:bif-bobadilla"
VIA = {
    "lav-cordoba-malaga:paet-los-prados:malaga-maria-zambrano",
    "lav-cordoba-malaga:pb-alora:paet-los-prados",
    "lav-cordoba-malaga:bif-gobantes:pb-alora",
    ENLACE,
    "lav-antequera-granada:bif-bobadilla:antequera-av",
}
RAMAS = {
    "lav-cordoba-malaga:antequera-santa-ana:bif-gobantes",
    "lav-antequera-granada:antequera-santa-ana:bif-bobadilla",
}
CELDAS = VIA | RAMAS


class Gobantes(TestCase):
    def test_solo_con_secuencia_y_sentido_acreditados(self):
        self.assertIsNone(station_path(CELDAS, PARADAS))
        for traza, paradas in [
            (TRAZA, PARADAS),
            ([(k, -d) for k, d in reversed(TRAZA)], PARADAS[::-1]),
        ]:
            self.assertEqual(enlace_de_gobantes(CELDAS, paradas, traza), VIA)
            self.assertEqual(enlace_de_gobantes(VIA, paradas, traza), VIA)
            self.assertIsNone(enlace_de_gobantes(CELDAS, paradas[::-1], traza))
            self.assertIsNone(enlace_de_gobantes(CELDAS, paradas, traza[1:]))
            self.assertIsNone(enlace_de_gobantes(CELDAS, paradas, traza + traza))

    def test_no_elimina_santa_ana_de_los_trenes_que_pasan_por_ella(self):
        complementos = [["140300065:0-6758", -1], ["140360010:0-8949", 1]]
        paradas = [PARADAS[0], "antequera-santa-ana", PARADAS[1]]
        normal = CELDAS - {ENLACE}
        self.assertEqual(enlace_de_gobantes(normal, paradas, complementos), normal)
        self.assertIsNone(enlace_de_gobantes(CELDAS, paradas, TRAZA))
        for q in complementos:
            self.assertIsNone(enlace_de_gobantes(CELDAS, PARADAS, TRAZA + [q]))

    def test_un_segundo_ciclo_una_rama_ausente_o_un_salto_invalidan_el_paso(self):
        for k in VIA:
            self.assertIsNone(enlace_de_gobantes(CELDAS - {k}, PARADAS, TRAZA))
        self.assertIsNone(
            enlace_de_gobantes(CELDAS | {"otra:pb-alora:bif-bobadilla"}, PARADAS, TRAZA)
        )
        self.assertIsNone(
            enlace_de_gobantes(CELDAS, PARADAS, [TRAZA[0], [TRAZA[1][0], -1], TRAZA[2]])
        )
        self.assertIsNone(enlace_de_gobantes(CELDAS | {"otra:otro:extremo"}, PARADAS, TRAZA))
