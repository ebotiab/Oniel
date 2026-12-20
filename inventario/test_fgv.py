import csv
import json
import unittest
from collections import Counter
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory

from contraste_fgv import (
    DIAS,
    REGISTRO,
    calendario,
    comparar,
    en_visor,
    fuentes,
    noches,
    producto,
    saltos,
)


class ContrasteFGV(unittest.TestCase):
    def test_distingue_las_redes_y_no_acepta_una_linea_nueva(self):
        self.assertEqual(producto("València", "9"), "metro")
        self.assertEqual(producto("Alicante", "9"), "cercanías")
        self.assertEqual(producto("Alicante", "4"), "tranvía")
        self.assertEqual(producto("València", "7"), "metro")
        with self.assertRaises(ValueError):
            producto("Alicante", "8")

    def test_el_calendario_incluye_las_excepciones(self):
        base = dict.fromkeys(DIAS, "0") | dict(
            service_id="s", sunday="1", start_date="20261220", end_date="20261227"
        )
        cambios = [
            dict(service_id="s", date="20261220", exception_type="2"),
            dict(service_id="s", date="20261224", exception_type="1"),
        ]
        self.assertEqual(calendario([base], cambios)["s"], {date(2026, 12, 24), date(2026, 12, 27)})
        with self.assertRaises(ValueError):
            calendario([base], cambios + cambios)

    def test_los_duplicados_y_el_orden_de_paradas_importan(self):
        d = date(2026, 12, 20)
        x = ("B", "A", "C")
        y = ("B", "C", "A")
        self.assertEqual(
            comparar({d: Counter({x: 2})}, {d: Counter({x: 1, y: 1})}),
            [dict(fecha=str(d), comunes=1, solo_operador=1, solo_copia=1)],
        )
        with self.assertRaises(ValueError):
            comparar({d: Counter()}, {})

    def test_salidas_antes_y_despues_de_medianoche(self):
        a = ("1", (("15", "26:04:00", "26:04:00"), ("16", "26:10:00", "26:10:00")))
        b = ("3", (("20", "03:15:00", "03:15:00"), ("21", "03:14:00", "03:14:00")))
        oferta = {date(2027, 6, 20): Counter({a: 2}), date(2027, 6, 21): Counter({b: 1})}
        self.assertEqual(noches("Alicante", oferta)["2027-06-20"], {"1": 2, "3": 1})
        self.assertEqual(saltos("Alicante", oferta), [["Alicante", "3", "20", "21", 1]])

    def test_exige_revisar_una_edicion_distinta(self):
        with TemporaryDirectory() as carpeta:
            directorio = Path(carpeta)
            ficha = json.loads((REGISTRO / "fuentes.json").read_bytes())
            (directorio / ficha["alicante"]["fichero"]).write_bytes(b"distinto")
            with self.assertRaisesRegex(ValueError, "fuente"):
                fuentes(directorio)
            (directorio / "index.json").write_text('{"nodes":[]}')
            (directorio / "coverage.json").write_text('{"datasets":[{"operator_id":"FGV"}]}')
            with self.assertRaisesRegex(ValueError, "operador"):
                en_visor(directorio, {})

    def test_patrones_y_totales_por_servicio(self):
        m = json.loads((REGISTRO / "medicion.json").read_bytes())
        with (REGISTRO / "patrones.tsv").open() as f:
            filas = list(csv.DictReader(f, delimiter="\t"))
        for nombre, red in (("alicante", "Alicante"), ("valencia", "València")):
            res = m[nombre]
            ps = [p for p in filas if p["red"] == red]
            self.assertEqual(res["huecos"], 0)
            self.assertEqual(res["duplicados"], 0)
            self.assertEqual(res["patrones"], len(ps))
            self.assertEqual(res["patrones_vigentes"], sum(int(p["dias"]) > 0 for p in ps))
            self.assertEqual(res["fichas"], sum(int(p["fichas"]) for p in ps))
            self.assertEqual(len(ps), len({(p["linea"], p["huella"]) for p in ps}))
            for p in ps:
                self.assertEqual(p["clase"], producto(red, p["linea"]))
                self.assertEqual(int(p["fichas"]), int(p["tipo0"]) + int(p["tipo1"]))
            self.assertEqual(res["circulaciones"], sum(int(p["circulaciones"]) for p in ps))
            for linea, n in res["circulaciones_por_linea"].items():
                self.assertEqual(n, sum(int(p["circulaciones"]) for p in ps if p["linea"] == linea))
        self.assertEqual(len(m["comparacion"]), 12)
        self.assertEqual(
            [x["fecha"] for x in m["comparacion"] if x["solo_operador"] or x["solo_copia"]],
            ["2026-12-24", "2026-12-25", "2026-12-31"],
        )
