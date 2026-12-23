"""La vía habitual vale para unos números y un sentido, nunca para el resto."""

import unittest
from itertools import pairwise

from ejes import corridors, read_table
from itinerarios import itinerary, read_rules
from red import Network
from vias_habituales import HACIA_LEON, HACIA_OVIEDO, habituales, reviewed

IDA = ("15410", "15211", "15100", "14100", "10600", "08004", "17000")
OLLONIEGO = {"061320010", "061320020"}
TUNEL = {"130-VILLALLANA-I"}


class ViasHabituales(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        codigos = {s for e in read_table("ejes") for s in e["secuencia"].split()[::2]}
        cls.ejes = corridors(Network.read(codigos))
        cls.legs, estado = itinerary(cls.ejes, read_rules(), "AV", IDA, "renfe")
        assert estado == "asignado"
        cls.vuelta, _ = itinerary(cls.ejes, read_rules(), "AV", IDA[::-1], "renfe")

    def secciones(self, legs):
        return {x.part.section.key for x in legs}

    def continuo(self, legs):
        self.assertTrue(all(a.destination == b.origin for a, b in pairwise(legs)))

    def test_hacia_leon_van_por_olloniego_y_junto_al_rio(self):
        for n in HACIA_LEON:
            nuevo = habituales(self.ejes, "renfe", {n}, self.legs)
            self.continuo(nuevo)
            self.assertLessEqual(OLLONIEGO, self.secciones(nuevo))
            self.assertFalse(TUNEL & self.secciones(nuevo))

    def test_hacia_oviedo_van_por_el_tunel_y_el_padrun(self):
        for n in HACIA_OVIEDO:
            nuevo = habituales(self.ejes, "renfe", {n}, self.vuelta)
            self.continuo(nuevo)
            self.assertLessEqual(TUNEL, self.secciones(nuevo))
            self.assertFalse(OLLONIEGO & self.secciones(nuevo))

    def test_no_cambia_a_los_regionales_ni_a_otro_operador(self):
        for op, n in (("renfe", "12100"), ("renfe", "12102"), ("otro", "04110")):
            self.assertEqual(habituales(self.ejes, op, {n}, self.legs), self.legs)

    def test_un_numero_en_el_sentido_contrario_o_mezclado_obliga_a_revisar(self):
        with self.assertRaisesRegex(ValueError, "Sentido inesperado"):
            habituales(self.ejes, "renfe", {"04110"}, self.vuelta)
        with self.assertRaisesRegex(ValueError, "Números de los dos sentidos"):
            habituales(self.ejes, "renfe", {"04110", "12100"}, self.legs)

    def test_un_solo_sentido_solo_con_los_trenes_estudiados(self):
        def patron(numero, legs):
            return {
                "ámbito": "AV",
                "huellas": [["renfe", numero, "", ""]],
                "tramos": [(x.part.key, 1 if x.origin == x.part.a else -1) for x in legs],
            }

        nuevo = habituales(self.ejes, "renfe", {"04110"}, self.legs)
        usos = reviewed(self.ejes, {"a": patron("04110", nuevo)})
        self.assertEqual({(e, r, d) for e, _, r, d in usos}, {("132", "AV", 1)})
        with self.assertRaisesRegex(ValueError, "Revisar los trenes"):
            reviewed(self.ejes, {"a": patron("12100", nuevo)})


if __name__ == "__main__":
    unittest.main()
