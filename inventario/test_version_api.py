"""La API tiene que corresponder al último servidor publicado con el visor."""

import os
import subprocess
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from verificar_servicio import published_api


class TestDeployment(unittest.TestCase):
    def test_solo_visor_preserva_servidor_y_datos(self):
        # Los ensayos se pueden lanzar con el repositorio de referencia en GIT_DIR.
        # El historial de prueba tiene que vivir solo en el directorio temporal.
        with TemporaryDirectory() as work, patch.dict(os.environ):
            for key in tuple(os.environ):
                if key.startswith("GIT_"):
                    del os.environ[key]
            root = Path(work)

            def git(*args):
                return subprocess.check_output(
                    [
                        "git",
                        "-c",
                        "user.name=Pruebas",
                        "-c",
                        "user.email=pruebas@example.invalid",
                        "-c",
                        "commit.gpgsign=false",
                        *args,
                    ],
                    text=True,
                    cwd=root,
                ).strip()

            def save(path, contents):
                f = root / path
                f.parent.mkdir(parents=True, exist_ok=True)
                f.write_text(contents)
                git("add", path)
                git("commit", "-qm", path)
                return git("rev-parse", "HEAD")

            git("init", "-q")
            first = save("backend/fichas.py", "uno")
            current = save("backend/fichas.py", "dos")
            frontend = save("frontend/src/mapa.ts", "visor")
            other = save("frontend/src/mapa.ts", "visor con selección")
            self.assertEqual(published_api(current, current, root), current)
            self.assertEqual(published_api(frontend, current, root), current)
            self.assertEqual(published_api(other, current, root), current)
            for received in (first, frontend, None, current[:7], "", "-h"):
                with self.subTest(api=received), self.assertRaises(ValueError):
                    published_api(other, received, root)
            modified = save("frontend/public/data/index.json", "{}")
            with self.assertRaises(ValueError):
                published_api(modified, current, root)
            new = save("backend/fichas.py", "tres")
            with self.assertRaises(ValueError):
                published_api(new, current, root)
