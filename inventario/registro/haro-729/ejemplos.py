import unittest
from datetime import datetime, timedelta

import comprobar as haro
import lectura as archivo
from pyproj import Transformer


class CortesDeHaro(unittest.TestCase):
    def test_lunes_y_fin_de_semana(self):
        muestras = haro.cotejar()
        self.assertEqual(
            [(v["fecha"], v["número"]) for v in muestras],
            [
                ("2026-11-23", "00437"),
                ("2026-11-23", "00438"),
                ("2026-11-28", "00438"),
                ("2026-11-29", "00437"),
                ("2026-12-14", "00437"),
                ("2026-12-14", "00438"),
            ],
        )
        for caso in muestras:
            pasos = caso["muestras"]
            tramos = haro.TRAMOS if caso["número"] == "00438" else haro.TRAMOS[::-1]
            self.assertEqual([x["tramo"] for x in pasos], [k for k in tramos for _ in range(2)])
            self.assertEqual(len({x["posición"]["reported_at"] for x in pasos}), 6)

    def test_sin_tramo_central(self):
        with self.assertRaisesRegex(ValueError, "Distancia insuficiente"):
            haro.comprobar_paso("00438", self.serie() | {haro.TRAMOS[1]: []})

    def test_no_prolongar_paso_en_sentido_opuesto(self):
        with self.assertRaisesRegex(ValueError, "Distancia insuficiente"):
            haro.comprobar_paso("00437", self.serie())

    def test_distinguir_orden_de_paso_de_orden_de_descarga(self):
        datos = self.serie()
        datos[haro.TRAMOS[2]] = [
            (t - timedelta(hours=2), c - timedelta(hours=2), m, f)
            for t, c, m, f in datos[haro.TRAMOS[2]]
        ]
        with self.assertRaisesRegex(ValueError, "orden temporal"):
            haro.comprobar_paso("00438", datos)

    def test_posicion_durante_un_corte(self):
        ejes = haro.geometria()
        a, b = Transformer.from_crs(25830, 4326, always_xy=True).transform(
            *ejes[haro.TRAMOS[0]].interpolate(8000).coords[0]
        )
        recibido = datetime(2026, 12, 12, 14, 0, tzinfo=archivo.ZONA)
        f = {"lon": str(a), "lat": str(b), "reported_at": str(int(recibido.timestamp()))}
        with self.assertRaisesRegex(ValueError, "posición interior"):
            list(haro.seleccionar([(recibido, "00438", f)], ejes))

    def serie(self):
        base = datetime(2026, 12, 14, 13, 35, tzinfo=archivo.ZONA)

        def punto(segundos, metros):
            hora = base + timedelta(seconds=segundos)
            return hora, hora, metros, {}

        return {
            k: [punto(900 * i + j * 300, v * j) for j in range(3)]
            for i, (k, v) in enumerate(zip(haro.TRAMOS, (22000, 800, 4000), strict=True))
        }
