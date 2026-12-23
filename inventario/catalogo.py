"""Cruce del catálogo ministerial y la tramificación técnica con el inventario de viajes."""

import csv
import json
import re
from collections import defaultdict

from horarios import ROOT
from red import checked_path


def legal_lines(base=ROOT):
    records = json.loads((base / "fuentes.json").read_text())
    with checked_path(records, "rfig", base).open(encoding="utf-8", newline="") as src:
        for record in csv.DictReader(src, delimiter="\t"):
            label = record["línea"]
            code = re.match(r"^\d{2}-(\d{3})-", label)
            if code:
                yield code[1], record
            elif label.startswith("I001."):
                yield "I001", record
            elif record["tipo"] == "puerto" or record["km"]:
                yield "", record


def compare_catalogue(network, members, parts, base=ROOT):
    """Los códigos sirven de índice. Los extremos de ambas ediciones pueden diferir."""
    lines = defaultdict(set)
    references = defaultdict(set)
    routes = defaultdict(set)
    found = set()
    for key, section in network.sections.items():
        lines[section.line].add(key)
    for part in network.parts.values():
        references[part.section.line].update(members.get(part.key, ()))
        if parts.get(part.key):
            routes[part.section.line].add(part.key)

    def row(code, record, status):
        sections = sorted(lines.get(code, ()))
        return (
            code,
            record.get("línea", ""),
            record.get("km", ""),
            " ".join(sections),
            sum(network.sections[key].length for key in sections),
            " ".join(sorted(references.get(code, ()))),
            len(routes.get(code, ())),
            status,
        )

    for code, record in legal_lines(base):
        if not code:
            status = (
                "puerto, sin servicio de viajeros acreditado"
                if record["tipo"] == "puerto"
                else "agrupación sin detalle, revisar enlaces por separado"
            )
        elif code not in lines:
            status = "sin correspondencia por código en la edición de los gestores"
        elif not routes[code]:
            status = "sin patrones asignados del periodo, revisar el uso"
        else:
            status = "con patrón asignado, contrastar límites y longitud"
        found.add(code)
        yield row(code, record, status)

    for code in sorted(set(lines) - found):
        status = (
            "red autonómica"
            if code in {"RL2", "E1", "BID"}
            else "sin entrada propia con ese código en el catálogo, revisar"
        )
        if code == "677000":
            status = "sección internacional de ancho estándar de Portbou según SNCF Réseau"
        yield row(code, {}, status)
