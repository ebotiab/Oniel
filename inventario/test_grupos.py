"""Pruebas del cotejo sin cambiar las fechas ni las variantes elegidas."""

import json
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlparse

from verificar_servicio import LOCAL, by_day, digest


class Groups(unittest.TestCase):
    def test_por_fecha_conserva_orden_huella_y_calendario(self):
        day, alt = "2026-12-17", "2026-12-25"
        data = [
            ("patrón", "op", "número", "t+é&" + str(i), [day, alt] if i % 2 else [alt])
            for i in range(43)
        ]
        calls = []

        def api(base, route):
            self.assertEqual(base, LOCAL)
            self.assertTrue(route.startswith("/api/services?"))
            query = parse_qs(urlparse(route).query)
            calls.append(query)
            return [{"id": s} for s in query["ids"]], "huella-de-grupo"

        with patch("verificar_servicio.query", side_effect=api):
            found, batches = by_day(LOCAL, data, day)
        self.assertEqual(len(batches), 4)
        self.assertEqual([len(q["ids"]) for q in calls], [20, 2, 20, 1])
        self.assertEqual(len(found), len(data))
        for i, (_, _, _, service, days) in enumerate(data):
            _, obj, sha = found[i]
            self.assertEqual(obj["id"], service)
            self.assertEqual(
                sha, digest(json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode())
            )
            matches = [q["date"] for q in calls if service in q["ids"]]
            self.assertEqual(matches, [[days[0]]])

    def test_respuesta_incompleta_ausente_o_desordenada(self):
        first = ("a", "op", "1", "t1", ["2026-12-17"])
        second = ("b", "op", "2", "t2", ["2026-12-17"])
        for body in ([], [{"id": "t1"}], [None, {"id": "t2"}], [{"id": "t2"}, {"id": "t1"}]):
            with (
                self.subTest(body=body),
                patch("verificar_servicio.query", return_value=(body, "huella")),
                self.assertRaises(ValueError),
            ):
                by_day(LOCAL, [first, second], "2026-12-17")
