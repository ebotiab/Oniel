"""Mantener separados el horario, la observación por número y la parada objetivo."""

import csv
import gzip
import tempfile
from hashlib import sha256
from pathlib import Path
from unittest import TestCase, main

from contrastar import BASE, TRENES, contar


class Huelva(TestCase):
    def test_ocho_archivos_no_prueban_una_supresion(self):
        with (BASE / "posiciones.tsv").open() as f:
            tabla = list(csv.DictReader(f, delimiter="\t"))
        self.assertEqual([r["día UTC"] for r in tabla], [f"2026-12-{n}" for n in range(15, 23)])
        self.assertEqual(sum(int(r["filas renfe_ld"]) for r in tabla), 3157009)
        self.assertEqual([sum(int(r[k]) for r in tabla) for k in TRENES], [0, 6298, 5954, 2948])
        self.assertTrue(all(int(r["prefijo 02384 en otras fuentes"]) == 0 for r in tabla))
        self.assertEqual(sum(int(r["filas con parada 43019"]) for r in tabla), 2369)
        self.assertTrue(all("13095" in r["números con parada 43019"].split() for r in tabla))

    def test_trenes_y_fechas_no_intercambiables(self):
        with (BASE / "calendario.tsv").open() as f:
            filas = list(csv.DictReader(f, delimiter="\t"))
        d = {r["número"]: r for r in filas}
        self.assertEqual(len(filas), len(TRENES))
        self.assertEqual([int(d[n]["días"]) for n in TRENES], [38, 40, 40, 39])
        self.assertEqual([d[n]["parada en Santa Justa"] for n in TRENES], ["no", "sí", "sí", "sí"])
        self.assertEqual([d[n]["llegada"] for n in ("02384", "13095")], ["22:15", "22:38"])
        self.assertEqual(d["13095"]["origen"], "51003")
        for r in filas:
            self.assertEqual(len(set(r["fechas"].split())), int(r["días"]))
        self.assertEqual(
            [d for d in d["02384"]["fechas"].split() if d < "2026-12-23"],
            [f"2026-12-{i}" for i in range(16, 23)],
        )

    def test_se_cuenta_el_numero_aunque_falten_coordenadas(self):
        cab = "received_at,reported_at,train_id,source,trip_id,lat,lon,status,stop_id,delay_s,speed_kmh,flags\n"
        filas = (
            "12,11,renfe_ld:02384a,renfe_ld,02384a,,,,43019,,,\n"
            "13,12,renfe_ld:102384b,renfe_ld,102384b,,,,43019,,,\n"
            "13,12,otro:02384x,otro,02384x,,,,43019,,,\n"
            "13,12,renfe_ld:13095c,renfe_ld,13095c,,,,43019,,,\n"
        )
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "muestra.csv.gz"
            p.write_bytes(gzip.compress((cab + filas).encode()))
            r = contar(p, {"sha256_gz": sha256(p.read_bytes()).hexdigest()})
            self.assertEqual(r["filas renfe_ld"], 3)
            self.assertEqual(r["02384"], 1)
            self.assertEqual(r["prefijo 02384 en otras fuentes"], 1)
            self.assertEqual(r["13095"], 1)


if __name__ == "__main__":
    main()
