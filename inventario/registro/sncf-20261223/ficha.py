"""Validar las columnas de la ficha 23 de liO. La copia del PDF no se redistribuye."""

import hashlib
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

HUELLA = "ff50aa1bfec5168021a090d7b8f7ae1290117adc55b537afc09e51f5e1084a68"
PASOS = {
    "86967": ("7.55", "8.40", "8.44"),
    "86969": ("8.54", "9.40", "9.44"),
    "86983": ("12.56", "13.42", "13.46"),
}


def comprobar(pdf):
    assert hashlib.sha256(pdf.read_bytes()).hexdigest() == HUELLA
    xml = subprocess.check_output(["pdftotext", "-f", "2", "-l", "2", "-bbox", pdf, "-"])
    palabras = [
        (w.text, float(w.get("xMin")), float(w.get("yMin")))
        for w in ET.fromstring(xml).findall(".//{*}word")
    ]
    for numero, horas in PASOS.items():
        [(x, y)] = [(x, y) for t, x, y in palabras if t == numero]
        assert abs(y - 323) < 1
        for fila, esperado in zip(
            [184, 196, 215, 260, 306, 314], ["Lun", "Ven*", "Train", *horas], strict=True
        ):
            valores = [t for t, u, v in palabras if abs(u - x) < 6 and abs(v - fila) < 1]
            assert valores == [esperado], (numero, fila, valores)
        print(numero, *horas)


if __name__ == "__main__":
    comprobar(Path(sys.argv[1]))
