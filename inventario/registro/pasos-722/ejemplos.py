import unittest
from io import BytesIO
from zipfile import ZipFile

from comprobar import buscar


def ejemplo(id="22200", parada="22200", viaje="ejemplo"):
    raw = BytesIO()
    with ZipFile(raw, "w") as z:
        z.writestr("trips.txt", "trip_id\nejemplo\n")
        z.writestr("stops.txt", f"stop_id\n{id}\n")
        z.writestr("stop_times.txt", f"stop_id,trip_id\n{parada},{viaje}\n")
    return raw.getvalue()


class Control(unittest.TestCase):
    def test_control_positivo(self):
        self.assertEqual(buscar(ejemplo())["en_guillarei"], 1)

    def test_una_parada_inesperada(self):
        with self.assertRaisesRegex(ValueError, "Revisar el paso"):
            buscar(ejemplo("22202", "22202"))

    def test_referencia_inexistente(self):
        with self.assertRaisesRegex(ValueError, "desconocida"):
            buscar(ejemplo(viaje="ausente"))

    def test_sin_control(self):
        with self.assertRaisesRegex(ValueError, "Guillarei"):
            buscar(ejemplo("12345", "12345"))


if __name__ == "__main__":
    unittest.main()
