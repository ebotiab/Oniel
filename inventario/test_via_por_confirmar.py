"""Una vía estimada en Asturias no convierte en erróneo un horario que coincide."""

from unittest import TestCase

from contraste_horario import VIAS_ASTURIAS, solo_cambia_la_via

RIO = "villallana-ujo:desvio-villallana:ujo-sur"
TUNEL = "leon-oviedo-gijon:desvio-villallana:ujo-sur"
OLLONIEGO = "variante-olloniego:padrun-sur:padrun-norte"
DIRECTA = "leon-oviedo-gijon:padrun-sur:padrun-norte"
COMUN = "leon-oviedo-gijon:ujo-sur:ujo"


def tren(*tramos):
    return {"pasos": [[t, True, "estimado"] for t in tramos]}


class ViaPorConfirmar(TestCase):
    def test_solo_se_admiten_las_dos_parejas_conocidas(self):
        self.assertEqual(
            set(VIAS_ASTURIAS), {frozenset({RIO, TUNEL}), frozenset({OLLONIEGO, DIRECTA})}
        )
        esperado = {COMUN, RIO, DIRECTA}
        for pasos in ((COMUN, TUNEL, DIRECTA), (COMUN, RIO, OLLONIEGO), (COMUN, TUNEL, OLLONIEGO)):
            self.assertTrue(solo_cambia_la_via(tren(*pasos), esperado, {"tramos"}), pasos)

    def test_faltar_repetir_o_cambiar_otro_tramo_sigue_siendo_un_error(self):
        esperado = {COMUN, RIO, DIRECTA}
        for pasos in (
            (COMUN, DIRECTA),
            (COMUN, RIO, TUNEL, DIRECTA),
            (TUNEL, DIRECTA),
            (COMUN, TUNEL, DIRECTA, "otra:a:b"),
            (COMUN, RIO, DIRECTA),
        ):
            self.assertFalse(solo_cambia_la_via(tren(*pasos), esperado, {"tramos"}), pasos)

    def test_una_hora_una_parada_o_un_camino_desconocido_no_se_disculpan(self):
        distinto = tren(COMUN, TUNEL, DIRECTA)
        esperado = {COMUN, RIO, DIRECTA}
        self.assertFalse(solo_cambia_la_via(distinto, esperado, {"tramos", "horas o permisos"}))
        self.assertFalse(solo_cambia_la_via(distinto, esperado, {"paradas"}))
        self.assertFalse(solo_cambia_la_via(distinto, None, {"tramos"}))
