"""Las dos relaciones de León empiezan o acaban donde termina la lanzadera."""

import unittest

from contraste_horario import checked_leon_train, expand
from horarios import ROOT, read_trains


class RegionalLeon(unittest.TestCase):
    def test_unicamente_el_trayecto_en_tren_desde_la_asuncion(self):
        trenes = read_trains("renfe", ROOT / "originales/google_transit_av_ld_md_2026-12-18.zip")[0]
        dias = expand("2026-12-15/2027-01-24")
        a = "asuncion-aranguren:la-asuncion-universidad:san-feliz"
        b = "asuncion-aranguren:aranguren-apeadero:aranguren"
        c = "santander-bilbao-concordia:aranguren:guenes"
        d = "santander-bilbao-concordia:ametzola:bilbao-la-concordia"
        segmentos = (
            {a, b, c, d}
            | {f"asuncion-aranguren:{i}" for i in range(48)}
            | {f"santander-bilbao-concordia:{i}" for i in range(11)}
        )
        for numero in ("71876", "71891"):
            servicio = next(t for t in trenes if t.number == numero)
            paradas = list(servicio.sequence)
            self.assertEqual(paradas.count("05778"), 1)
            p = {
                "operador": "renfe",
                "ámbito": "MD",
                "servicios": ["Regional"],
                "calendario": {numero: "2026-12-15/2027-01-24"},
                "observaciones": ["acceso de León sin tren hasta La Asunción"],
                "paradas": [k for k in paradas if k != "05778"],
            }
            self.assertTrue(checked_leon_train(p, dias, segmentos))
            for incorrecto in [
                p | {"paradas": paradas},
                p | {"paradas": p["paradas"][::-1]},
                p | {"paradas": p["paradas"][:-1]},
                p | {"observaciones": [*p["observaciones"], "otro plan"]},
                p | {"calendario": {"71855": "2026-12-18"}},
            ]:
                self.assertFalse(checked_leon_train(incorrecto, dias, segmentos))
            self.assertFalse(checked_leon_train(p, dias | {"2027-01-25"}, segmentos))
            self.assertFalse(checked_leon_train(p, dias, segmentos - {b}))
            self.assertFalse(
                checked_leon_train(
                    p, dias, segmentos | {"palencia-santander:cillamayor:mataporquera"}
                )
            )
