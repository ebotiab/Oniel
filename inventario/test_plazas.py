"""Una coincidencia horaria es un candidato. La fuente del servicio decide si hay un solo tren."""

import csv
from dataclasses import replace
from datetime import date, timedelta
from unittest import TestCase

from horarios import ROOT, Call, Train
from plazas import (
    CALATAYUD,
    CORTE,
    DOCUMENTADAS,
    EXTREMADURA,
    GALICIA,
    MIRANDA,
    PARADAS_SALAMANCA,
    informe,
    recuentos_previos,
    solapes,
)


class Coincidencias(TestCase):
    def setUp(self):
        calls = tuple(Call(s, i * 100, i * 100 + 10, True, True) for i, s in enumerate("ABCDE"))
        self.tren = Train(
            "renfe",
            "x",
            "04",
            "Intercity",
            "ruta",
            calls,
            frozenset({CORTE, CORTE + timedelta(days=1)}),
        )
        self.otro = Train(
            "renfe",
            "y",
            "37",
            "Regional",
            "tramo",
            (
                replace(calls[1], arrival=calls[1].departure),
                replace(calls[2], alighting=False),
                replace(calls[3], departure=calls[3].arrival),
            ),
            frozenset({CORTE}),
        )

    def test_horas_utiles_segun_cada_oferta(self):
        for par in ([self.tren, self.otro], [self.otro, self.tren]):
            self.assertEqual(
                solapes(par, CORTE), {("37", "Regional", "04", "Intercity", "B", "D", 3): {CORTE}}
            )
            self.assertFalse(solapes(par, CORTE + timedelta(days=1)))

    def test_no_basta_coincidir_entre_las_cabeceras(self):
        a, b, c = self.otro.calls
        for calls in [
            (a, c),
            (c, b, a),
            (a, replace(b, arrival=201), c),
            (a, replace(b, departure=211), c),
        ]:
            self.assertFalse(solapes([self.tren, replace(self.otro, calls=calls)], CORTE))
        self.assertFalse(solapes([self.tren, replace(self.otro, number="04")], CORTE))
        self.assertFalse(
            solapes(
                [self.tren, replace(self.otro, dates=frozenset({CORTE + timedelta(days=2)}))], CORTE
            )
        )


class BilletesComprobados(TestCase):
    def test_pajares_extremadura_calatayud_y_miranda(self):
        pares = {}
        dias = {}
        for (c, n), (a, b, d) in DOCUMENTADAS.items():
            inicio = len(dias.get(c, ()))
            fechas = {CORTE + timedelta(days=inicio + i) for i in range(d)}
            producto = "AVLO" if c in ("37121", "37190") else "Intercity"
            if (c, n) in CALATAYUD:
                pares[c, "AVANT", n, "AVE", a, b, 2] = fechas
            elif (c, n) in GALICIA:
                marca = "AVLO" if c in ("34154", "34295", "34334", "34405") else "AVE"
                pares[c, "AVANT", n, marca, a, b, 2 if c == "34475" else 3] = fechas
            else:
                pares[
                    c,
                    "Regional",
                    n,
                    producto,
                    a,
                    b,
                    7 if (c, n) in MIRANDA else PARADAS_SALAMANCA.get(c, 2),
                ] = fechas
            dias.setdefault(c, set()).update(fechas)
            dias[n] = fechas
        pares["17999", "Regional", "00999", "Intercity", "35400", "37606", 2] = {CORTE}
        filas = list(informe(pares, dias))
        self.assertEqual(sum(f[8] for f in filas if f[9] == "plazas documentadas #604"), 188)
        self.assertEqual(sum(f[8] for f in filas if f[9] == "plazas documentadas #594"), 72)
        self.assertEqual([f[0] for f in filas if f[9] == "revisar"], ["17999"])
        self.assertEqual(len(EXTREMADURA), 8)
        self.assertEqual(sum(f[8] for f in filas if f[9] == "plazas documentadas #671"), 171)
        self.assertEqual(sum(f[8] for f in filas if f[9] == "plazas documentadas #676"), 74)
        self.assertEqual(sum(f[8] for f in filas if f[9] == "plazas documentadas #698"), 148)
        self.assertEqual(len(dias["34963"]), 23)
        self.assertEqual(sum(f[8] for f in filas if f[9] == "plazas documentadas #710"), 331)
        dias["37392"] = dias["37392"] - {CORTE}
        with self.assertRaisesRegex(ValueError, "Faltan billetes"):
            list(informe(pares, dias))

    def test_ourense_y_santiago_conservan_la_marca_y_el_extremo_del_billete(self):
        for c, n, p, b, t in [
            ("34475", "04475", "AVE", "31412", 3),
            ("34154", "04154", "AVE", "22100", 3),
            ("34295", "04295", "AVLO", "31412", 2),
        ]:
            k = (c, "AVANT", n, p, GALICIA[c, n][0], b, t)
            with self.assertRaisesRegex(ValueError, "Ha cambiado el servicio"):
                list(informe({k: {CORTE}}, {c: {CORTE}, n: {CORTE}}))

    def test_no_basta_el_numero_si_cambia_el_producto_o_el_recorrido(self):
        for p, a, b in [
            ("AVLO", "35400", "37606"),
            ("Intercity", "37500", "37606"),
            ("Intercity", "37606", "35400"),
        ]:
            with self.assertRaisesRegex(ValueError, "Ha cambiado"):
                list(informe({("37392", "Regional", "00192", p, a, b, 3): {CORTE}}, {}))

    def test_un_ave_distinto_el_mismo_dia_no_se_puede_adivinar(self):
        pares = {
            ("34963", "AVANT", n, "AVE", "70600", "04040", 2): {CORTE} for n in ("03063", "03263")
        }
        with self.assertRaisesRegex(ValueError, "Más de un tren"):
            list(informe(pares, {n: {CORTE} for n in ("34963", "03063", "03263")}))

    def test_el_ave_debe_tener_el_producto_y_paradas_documentados(self):
        for credencial, producto, paradas in [
            ("AVANT", "AVE", 3),
            ("Regional", "AVE", 2),
            ("AVANT", "AVLO", 2),
        ]:
            with self.assertRaisesRegex(ValueError, "Ha cambiado"):
                list(
                    informe(
                        {
                            ("34963", credencial, "03263", producto, "70600", "04040", paradas): {
                                CORTE
                            }
                        },
                        {},
                    )
                )

    def test_el_regional_de_miranda_necesita_siete_paradas_y_su_sentido(self):
        for a, b, n in [("11200", "04040", 6), ("04040", "11200", 7)]:
            with self.assertRaisesRegex(ValueError, "Ha cambiado"):
                list(informe({("37437", "Regional", "00437", "Intercity", a, b, n): {CORTE}}, {}))


class EdicionDelDia23(TestCase):
    def test_los_billetes_retirados_no_descuentan_el_avlo(self):
        previos = recuentos_previos(date(2026, 12, 23))
        self.assertEqual(previos["37121", "04121"], 25)
        self.assertEqual(previos["37190", "04190"], 28)
        with (ROOT / "criterios/plazas-20261223.tsv").open(encoding="utf-8") as f:
            filas = {(r["número"], r["otro"]): r for r in csv.DictReader(f, delimiter="\t")}
        self.assertNotIn("2027-01-03", filas["37121", "04121"]["fechas"].split(","))
        for pareja in DOCUMENTADAS:
            self.assertEqual(int(filas[pareja]["días"]), previos[pareja])
