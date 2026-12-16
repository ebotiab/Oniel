import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from zipfile import ZipFile

import referencias


class Referencias(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.source = self.root / "mixto.zip"

    def sample(self, extra="", network="C3"):
        with ZipFile(self.source, "w") as z:
            z.writestr(
                "routes.txt",
                f"route_id,route_short_name,route_type\na,{network},2\nb,C7,2\nc,C10,2\nd,R16,2\n",
            )
            z.writestr("trips.txt", "trip_id,route_id,service_id\n1,a,S\n2,b,S\n3,c,S\n4,d,S\n")
            z.writestr(
                "calendar_dates.txt", "service_id,date,exception_type\nS,20261224,1\nS,20261226,1\n"
            )
            z.writestr(
                "stop_times.txt",
                "trip_id,stop_id,pickup_type,drop_off_type\n1,13100,0,0\n2,10010,1,0\n3,10010,0,1\n2,10007,0,0\n3,10007,0,0\n4,13100,1,1\n"
                + extra,
            )
        return hashlib.sha256(self.source.read_bytes()).hexdigest()

    def test_con_excepciones_y_paso_sin_parada(self):
        data = referencias.verify(self.source, self.sample())["referencias"]
        self.assertEqual(data["10010"]["paradas"], {"C7": 2, "C10": 2})
        self.assertEqual(data["13100"]["paradas"], {"C3": 2})
        self.assertEqual(data["13100"]["días"], 2)

    def test_cambios_exigen_revision(self):
        for extra, network in [("4,10007,0,1\n", "C3"), ("", "C1")]:
            with self.assertRaisesRegex(ValueError, "Revisar servicio"):
                referencias.verify(self.source, self.sample(extra, network))
        with self.assertRaisesRegex(ValueError, "edición"):
            referencias.verify(self.source, "old")

    def test_historico_con_parada_bloquea(self):
        self.sample()
        (self.root / "curated").mkdir()
        (self.root / "curated" / "sources.json").write_text(
            json.dumps({"feeds": [{"file": self.source.name}]})
        )
        with self.assertRaisesRegex(ValueError, "13100"):
            referencias.check_oniel(self.root)
