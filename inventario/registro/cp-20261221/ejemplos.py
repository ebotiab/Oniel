"""Controles de la hora, sentido, calendario y huecos del Raiano."""

from unittest import TestCase, main

from comprobar import verificar_dia


def paso(n, entrada, salida, estimado=False):
    return {
        "service": {"operator_id": "cp", "train_number": n},
        "kind": "estimado" if estimado else "publicado",
        "enter": entrada,
        "exit": salida,
        "km_increasing": n in ("482", "486"),
    }


def tarde():
    return [paso("485", "17:26", "17:31", True), paso("486", "19:41", "19:46", True)]


def completo():
    return [paso("481", "12:50", "12:55"), paso("482", "14:09", "14:14"), *tarde()]


class Controles(TestCase):
    def test_navidad_es_parcial(self):
        verificar_dia("2026-12-25", {"partial_operator_ids": ["cp"], "passes": tarde()})
        with self.assertRaises(ValueError):
            verificar_dia("2026-12-25", {"passes": tarde()})
        with self.assertRaises(ValueError):
            verificar_dia("2026-12-25", {"partial_operator_ids": ["cp"], "passes": completo()})

    def test_limites(self):
        for dia in ("2026-12-12", "2027-12-12"):
            verificar_dia(dia, {"missing_operator_ids": ["cp"], "passes": []})
            with self.assertRaises(ValueError):
                verificar_dia(dia, {"passes": []})

    def test_sentido_horas_y_duplicado(self):
        dia = "2026-12-21"
        verificar_dia(dia, {"passes": completo()})
        for campo, valor in [
            ("km_increasing", True),
            ("enter", "12:51"),
            ("exit", "12:54"),
            ("kind", "estimado"),
        ]:
            trenes = completo()
            trenes[0][campo] = valor
            with self.assertRaises(ValueError):
                verificar_dia(dia, {"passes": trenes})
        with self.assertRaises(ValueError):
            verificar_dia(dia, {"passes": completo() + tarde()})


if __name__ == "__main__":
    main()
