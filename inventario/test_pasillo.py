"""Una oferta en un sentido no acredita por sí sola el camino inverso."""

import unittest
from copy import deepcopy
from datetime import date

from pasillo import (
    CALENDAR,
    CODES,
    LINE,
    NODES,
    SCHEDULES,
    SECTIONS,
    SEGMENTS,
    check_line,
    check_offer,
    reviewed,
    verify_routes,
)


def offer():
    return {
        n: {
            "paradas": ["10400", "10000", "18000", "18001", "18002", "17000"],
            "estado": "oferta registrada",
            "operador": "renfe",
            "ámbito": "MD",
            "servicios": ["Regional"],
            "tramos": [[s, -1] for s in SECTIONS],
            "huellas": [["renfe", n, h, CALENDAR]],
            "calendario": {n: CALENDAR},
            "fuentes": {"renfe": CALENDAR},
        }
        for n, h in SCHEDULES.items()
    }


def detail():
    segments = []
    features = []
    for i, k in enumerate(SEGMENTS):
        s = dict(
            id=k,
            seq=i + 1,
            tracks=2,
            status="disponible",
            line_id=LINE,
            from_node_id=NODES[i],
            to_node_id=NODES[i + 1],
        )
        segments.append(s)
        coords = [[-3.72 + 0.01 * j, 40.4] for j in (i, i + 1)]
        features.append(
            dict(properties=s.copy(), geometry=dict(type="LineString", coordinates=coords))
        )
    return {
        "line": {"id": LINE, "gauge_mm": 1668, "operator_ids": ["renfe"]},
        "nodes": [
            dict(id=n, adif_code=c, seq=i)
            for i, (n, c) in enumerate(zip(NODES, CODES, strict=True), 1)
        ],
        "segments": segments,
        "segment_features": {"features": features},
    }


class TestPasillo(unittest.TestCase):
    def test_solo_mide_las_tres_secciones_de_la_910_y_con_calendario(self):
        manifest = {f"lines/{LINE}.json": detail()}
        trains = offer()
        original = deepcopy(trains)
        start = date(2026, 12, 16)
        self.assertEqual(reviewed(start, {}, trains), set())
        self.assertEqual(reviewed(date(2027, 1, 23), manifest, trains), set())
        self.assertEqual(
            reviewed(start, manifest, trains), {("910-sur", s, "MD", -1) for s in SECTIONS}
        )
        self.assertEqual(trains, original)

    def test_no_tolera_cambiar_el_horario_el_recorrido_o_el_servicio(self):
        for key, value in [
            ("tramos", [[SECTIONS[0], -1]]),
            ("tramos", [[k, 1] for k in SECTIONS]),
            ("calendario", {}),
            ("servicios", ["Cercanías"]),
            ("huellas", []),
        ]:
            trains = offer()
            trains["17106"][key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                check_offer(trains)
        trains = offer()
        trains["otro"] = deepcopy(trains["17106"])
        trains["otro"]["paradas"].reverse()
        with self.assertRaises(ValueError):
            check_offer(trains)
        with self.assertRaises(ValueError):
            check_offer({"17100": trains["17100"]})

    def test_no_tolera_cambios_de_via_ni_saltos(self):
        for key, value in [("tracks", 1), ("status", "proyecto"), ("from_node_id", "otro")]:
            line = detail()
            line["segments"][1][key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                check_line(line)
        line = detail()
        line["segment_features"]["features"][1]["geometry"]["coordinates"][0][1] += 0.01
        with self.assertRaises(ValueError):
            check_line(line)

    def test_la_api_devuelve_las_mismas_vias_en_orden_inverso(self):
        def route(d):
            return {
                "routes": [
                    {
                        "node_ids": list(NODES[::d]),
                        "segment_ids": list(SEGMENTS[::d]),
                        "line_ids": [LINE],
                        "reverse_node_ids": [],
                    }
                ]
            }, "huella"

        def query(path):
            return route(1 if "from=madrid-principe-pio" in path else -1)

        day = "2026-12-18"
        self.assertEqual(len(verify_routes([detail()], day, query)), 2)
        with self.assertRaises(ValueError):
            verify_routes([detail()], day, lambda _: route(1))
        with self.assertRaises(ValueError):
            verify_routes([detail()], day, lambda _: ({"routes": []}, "huella"))
