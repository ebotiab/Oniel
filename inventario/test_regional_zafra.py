"""Extremo del enlace a Sevilla sin prolongar los trenes de Madrid al sur de Zafra."""

import unittest

from contraste_horario import checked_zafra_train, expand, expected_reversal

PERIODO = "2026-12-15/2027-01-24"
DIAS = expand(PERIODO)
CODIGOS = "18000 35001 35005 35105 35200 35203 35206 30000 30002 35400 37500 40002 40004 40005 40006 40008 40100".split()
PARADAS = "madrid-puerta-de-atocha leganes fuenlabrada illescas torrijos talavera-de-la-reina oropesa-de-toledo navalmoral-de-la-mata plasencia caceres merida calamonte almendralejo villafranca-de-los-barros los-santos-de-maimona zafra-feria zafra".split()
# Solo se necesita el retroceso en Plasencia y el final de la 516 para esta comprobación.
PARTES = [
    ("150260005:0-7479", -1),
    ("150260005:0-7479", 1),
    ("045160010:0-6462", 1),
    ("045160010:6462-29570", 1),
    ("045160010:29570-43734", 1),
    ("045160010:43734-56781", 1),
    ("045160010:56781-63880", 1),
    ("045160010:63880-65190", 1),
]
LINEAS = {
    "convencional-madrid-alcazar-cordoba": "madrid-puerta-de-atocha bif-planetario",
    "madrid-plasencia": "bif-planetario leganes fuenlabrada humanes illescas torrijos montearagon talavera-de-la-reina oropesa-de-toledo navalmoral-de-la-mata casatejada monfrague bif-el-chaparral bif-san-esteban",
    "lav-plasencia-badajoz": "plasencia bif-san-esteban arroyo-de-la-herrera bif-el-palmeral bif-casa-de-la-torre caceres bif-la-aldihuela bif-penas-blancas bif-granja-las-encinas",
    "ramal-merida": "bif-granja-las-encinas aljucen merida",
    "merida-zafra-los-rosales": "merida fin-catenaria-merida calamonte almendralejo villafranca-de-los-barros los-santos-de-maimona zafra-feria zafra",
}
TRAMOS = {
    f"{k}:{a}:{b}"
    for k, v in LINEAS.items()
    for a, b in zip(v.split()[:-1], v.split()[1:], strict=True)
}


def muestra(sentido):
    patron = {
        "operador": "renfe",
        "ámbito": "MD",
        "servicios": ["Regional"],
        "observaciones": ["carretera entre Zafra y Sevilla"],
        "calendario": {("17902" if sentido == 1 else "17907"): PERIODO},
        "paradas": CODIGOS[::sentido],
        "tramos": [[s, d * sentido] for s, d in PARTES[::sentido]],
    }
    return patron, expected_reversal(TRAMOS, PARADAS[::sentido], patron["tramos"])


class RegionalZafra(unittest.TestCase):
    def test_acreditar_los_dos_sentidos_del_regional_de_madrid(self):
        for d in [1, -1]:
            p, prueba = muestra(d)
            self.assertTrue(checked_zafra_train(p, DIAS, prueba))
            self.assertFalse(checked_zafra_train(p, DIAS - {"2026-12-25"}, prueba))
            self.assertFalse(checked_zafra_train(p, DIAS, None))
            self.assertFalse(checked_zafra_train(p, DIAS, (prueba[0], prueba[1][:-1])))

    def test_no_extender_a_sevilla_ni_aplicar_a_otros_trenes(self):
        p, prueba = muestra(1)
        for cambio in [
            {"paradas": CODIGOS + ["51003"]},
            {"calendario": {"18775": PERIODO}},
            {"tramos": PARTES + [("045160020:0-100", 1)]},
            {"observaciones": p["observaciones"] + ["otra incidencia"]},
        ]:
            self.assertFalse(checked_zafra_train(p | cambio, DIAS, prueba))
