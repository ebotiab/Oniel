"""Extrae las tablas del catálogo legal. Mantiene también los puertos para justificar el descarte."""

from __future__ import annotations

import csv
import hashlib
import json
import sys
from html.parser import HTMLParser
from pathlib import Path


class Catalog(HTMLParser):
    def __init__(self):
        super().__init__()
        self.section = 0
        self.records = []
        self.cells = []
        self.value = None

    def handle_starttag(self, tag, attrs):
        if tag == "table":
            self.section += 1
        if tag == "tr":
            self.cells = []
        if tag == "td":
            self.value = []

    def handle_data(self, data):
        if self.value is not None:
            self.value.append(data)

    def handle_endtag(self, tag):
        if tag == "td" and self.value is not None:
            self.cells.append(" ".join(" ".join(self.value).split()))
            self.value = None
        if tag != "tr" or not self.cells:
            return
        if self.section == 1 and len(self.cells) == 6:
            title, gauge, zone, power, tracks, length = self.cells
            self.records.append(
                ("línea o agrupación", title, "", gauge, zone, power, tracks, length)
            )
        elif self.section == 2 and len(self.cells) == 3:
            title, manager, zone = self.cells
            self.records.append(("puerto", title, manager, "", zone, "", "", ""))
        elif self.section == 3 and len(self.cells) == 7:
            self.records.append(("internacional", *self.cells))
        else:
            raise ValueError(f"Ha cambiado el catálogo, revisar {self.cells}")


def extract(original, target):
    parser = Catalog()
    parser.feed(original.read_text(encoding="utf-8"))
    parser.close()
    if not parser.records or parser.section != 3:
        raise ValueError("El BOE no contiene las tres tablas esperadas")
    with target.open("w", encoding="utf8", newline="") as out:
        writer = csv.writer(out, delimiter="\t", lineterminator="\n", quoting=csv.QUOTE_ALL)
        writer.writerow(
            ["tipo", "línea", "gestor", "ancho_mm", "ámbito", "electrificación", "vías", "km"]
        )
        writer.writerows(parser.records)
    return {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in (original, target)}


if __name__ == "__main__":
    print(json.dumps(extract(Path(sys.argv[1]), Path(sys.argv[2]))))
