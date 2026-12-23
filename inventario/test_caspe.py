"""Revalidación de las horas que distinguen distintas versiones de un mismo tren."""

import unittest
from dataclasses import replace
from datetime import date

from caspe import corregir_passeig, minutos, version_de_navidad, versiones_de_enero
from horarios import Call, Train


def tren(numero, estaciones, horas, dia):
    return Train(
        "renfe",
        "prueba",
        numero,
        "Regional",
        "R15",
        tuple(
            Call(c, minutos(h), minutos(h), True, True)
            for c, h in zip(estaciones.split(), horas.split(), strict=True)
        ),
        frozenset({dia}),
    )


class CuadroDeCaspe(unittest.TestCase):
    def test_salida_cotejada_solo_hasta_reyes(self):
        dia = date(2026, 12, 22)
        viaje = tren("17501", "71802", "08:55", dia)
        huella = [("71802", 32100, 32100, True, False)]
        corregir_passeig(replace(viaje, dates=frozenset({date(2026, 12, 21)})), huella)
        self.assertEqual(huella[0][2], 32100)
        corregir_passeig(viaje, huella)
        self.assertEqual(huella, [("71802", 32100, 32160, True, False)])
        with self.assertRaisesRegex(ValueError, "Cambio de hora"):
            corregir_passeig(viaje, huella)
        with self.assertRaisesRegex(ValueError, "vigencia"):
            corregir_passeig(replace(viaje, dates=frozenset({date(2027, 1, 7)})), huella)

    def test_un_fragmento_navideno_no_se_descarta_por_el_numero(self):
        dia = date(2026, 12, 24)
        secuencia = "71204 71206 71207 71208 71209"
        antiguo = tren("15032", secuencia, "07:03 07:19 07:27 07:36 07:46", dia)
        activo = tren("15032", secuencia + " 79400", "08:17 08:33 08:41 08:50 09:01 11:58", dia)
        version_de_navidad(antiguo, activo, dia)
        with self.assertRaisesRegex(ValueError, "fechas"):
            version_de_navidad(antiguo, activo, date(2027, 1, 9))
        with self.assertRaisesRegex(ValueError, "alcance"):
            version_de_navidad(antiguo, antiguo, dia)
        cambiado = replace(
            antiguo, calls=(replace(antiguo.calls[0], departure=25381), *antiguo.calls[1:])
        )
        with self.assertRaisesRegex(ValueError, "cuadro"):
            version_de_navidad(cambiado, activo, dia)

    def test_por_quinto_dos_versiones_del_mismo_17505(self):
        dia = date(2027, 1, 1)
        secuencia = "71400 71307 71303 71302 71300 71211 71210 71209 71208 71207 71206 71204 71105"
        regional = tren(
            "17505",
            secuencia,
            "17:35 17:44 18:07 18:14 18:27 18:37 18:45 18:57 19:09 19:19 19:28 19:44 20:33",
            dia,
        )
        largo = tren(
            "17505",
            secuencia + " 04040",
            "17:35 17:45 18:11 18:19 18:34 18:48 19:01 19:11 19:23 19:33 19:42 19:58 20:45 21:40",
            dia,
        )
        versiones_de_enero(regional, largo, dia)
        with self.assertRaisesRegex(ValueError, "cuadro"):
            versiones_de_enero(largo, largo, dia)
        versiones_de_enero(regional, largo, date(2027, 1, 15))
        for d in range(16, 22):
            versiones_de_enero(regional, largo, date(2027, 1, d))
        with self.assertRaisesRegex(ValueError, "Nueva versión"):
            versiones_de_enero(regional, largo, date(2027, 1, 22))
        with self.assertRaisesRegex(ValueError, "paradas"):
            versiones_de_enero(replace(regional, calls=regional.calls[1:]), largo, dia)
