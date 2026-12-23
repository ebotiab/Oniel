"""Solo se invierte la orientación local de un tramo compartido declarado."""

import copy
import unittest

from cotejo import continuity


def ficha():
    nodes = [{"id": key, "seq": i, "km": (i - 1) * 2} for i, key in enumerate(("a", "x", "b"), 1)]
    parts = []
    features = []
    for seq, owner, start, end, u, v in [(1, "otra", "x", "a", 2, 0), (2, "local", "x", "b", 2, 4)]:
        part = dict(
            id=f"{owner}:{start}:{end}",
            seq=seq,
            line_id=owner,
            from_node_id=start,
            to_node_id=end,
            km_from=u,
            km_to=v,
        )
        parts.append(part)
        features.append(
            {
                "properties": dict(part),
                "geometry": {
                    "type": "LineString",
                    "coordinates": [[-3 + km / 100, 40] for km in (u, v)],
                },
            }
        )
    return {
        "line": {"id": "local", "shared_segment_ids": ["otra:x:a"]},
        "nodes": nodes,
        "segments": parts,
        "segment_features": {"features": features},
    }


class AccesoInverso(unittest.TestCase):
    def test_sentido_local_sin_tocar_el_titular(self):
        data = ficha()
        original = copy.deepcopy(data)
        self.assertEqual(continuity(data), [])
        self.assertEqual(data, original)

    def test_exige_otra_linea_y_kilometros_de_los_extremos(self):
        for field in ("shared_segment_ids", "id", "km_from", "seq"):
            with self.subTest(field=field):
                data = ficha()
                if field == "id":
                    data["line"]["id"] = "otra"
                elif field == "shared_segment_ids":
                    data["line"][field] = []
                elif field == "km_from":
                    data["segments"][0][field] = 0
                else:
                    data["nodes"][0]["seq"] = 0
                self.assertTrue(continuity(data))

    def test_mide_el_salto_en_la_aguja(self):
        data = ficha()
        data["segment_features"]["features"][0]["geometry"]["coordinates"][0][1] += 0.001
        self.assertEqual(
            continuity(data)[0][:3], ("salto de la polilínea", "otra:x:a", "local:x:b")
        )
