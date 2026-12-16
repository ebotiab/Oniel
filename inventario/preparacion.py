"""Prueba previa por familia de trenes. Nunca asigna un viaje ni modifica el visor."""

from __future__ import annotations

import argparse
import csv
import json
from collections import Counter, defaultdict
from itertools import groupby, pairwise
from pathlib import Path

from pyproj import Transformer

from control import dump, parallels, table
from ejes import corridors, read_table
from expedientes import dossiers
from horarios import ROOT
from red import Network, checked_path

INVERSE = Transformer.from_crs(25830, 4326, always_xy=True).transform


def groups(proposals, axes, pending):
    """Los ejes de referencia son obligatorios aunque aún no estén repartidos."""
    assigned = set()
    seen = set()
    for row in proposals:
        name = row["familia"]
        if not name or not row["control"] or name in seen:
            raise ValueError(f"Familia sin identificar o repetida {name}")
        seen.add(name)
        keys = []
        for feature in row["ejes"].split():
            if feature not in axes or feature in assigned:
                raise ValueError(f"Eje desconocido o repetido {feature}")
            assigned.add(feature)
            if feature in pending:
                keys.append(feature)
        if keys:
            yield name, keys, row["control"]
    for key in sorted(pending - assigned):
        yield "Sin agrupar " + key, [key], "Definir el control del nuevo eje."


def point(leg, code):
    part = leg.part
    if part.geometry is None:
        raise ValueError(f"Falta geometría {part.key}")
    i = 0 if code == part.a else -1
    return tuple(round(x, 8) for x in INVERSE(*part.geometry.coords[i]))


def geometry(axis, file):
    """Prueba el lector real con las referencias del gestor en ambos sentidos."""
    from oniel.geo import haversine_km
    from oniel.network.adif import trace_sections

    if any(leg.part.section.source != "tramos" for leg in axis.steps):
        raise ValueError("Requiere geometría adicional de otro gestor")
    chain = [k for k, _ in groupby(step.part.section.key for step in axis.steps)]
    start = point(axis.steps[0], axis.steps[0].origin)
    end = point(axis.steps[-1], axis.steps[-1].destination)
    forward = trace_sections(file, chain, start, end, trim=True)
    backward = trace_sections(file, chain[::-1], end, start, trim=True)
    if len(forward) != len(backward) or len(chain) != len(forward):
        raise ValueError("El número de secciones cambia")
    for a, b in zip(forward, reversed(backward), strict=True):
        if abs(a.length_km - b.length_km) > 1e-5 or len(a.coords) != len(b.coords):
            raise ValueError("Cambian la longitud o los vértices al invertir el sentido")
        if any(
            haversine_km(c, d) * 1000 > 0.01
            for c, d in zip(a.coords, reversed(b.coords), strict=True)
        ):
            raise ValueError("Cambia el recorrido al invertir el sentido")
    joins = [haversine_km(a.coords[-1], b.coords[0]) for a, b in pairwise(forward)]
    return {
        "secciones": chain,
        "desde": start,
        "hasta": end,
        "longitud_en_planta_m": round(1000 * (sum(p.length_km for p in forward) + sum(joins))),
        "mayor_empalme_m": round(1000 * max(joins, default=0), 2),
    }


def classify(axes, expected, ambiguous, source):
    users = defaultdict(lambda: defaultdict(set))
    for k, service in expected.items():
        for code, direction in service["tramos"]:
            users[code][direction].add(k)
    for k, axis in axes.items():
        parts = {s.part.key for s in axis.steps}
        directions = {}
        for step in axis.steps:
            key = step.part.key
            forward = 1 if step.origin == step.part.a else -1
            directions[key] = (len(users[key][forward]), len(users[key][-forward]))
        parallel = sorted({s.part.section.key for s in axis.steps} & set(ambiguous))
        result = {
            "eje": k,
            "referencia_m": axis.length,
            "recorridos_por_sentido": directions,
            "tramos_con_iguales_extremos": parallel,
        }
        try:
            result["lector"] = geometry(axis, source)
        except ValueError as exc:
            result["revisar"] = str(exc)
        yield (
            k,
            result,
            parts,
            {p for x in parts for patterns in users[x].values() for p in patterns},
        )


def summary(groups_in, tested, model):
    for name, keys, check in groups_in:
        issues = []
        for key in keys:
            data = tested[key][0]
            if "revisar" in data:
                issues.append(f"{key} geometría")
            if data["tramos_con_iguales_extremos"]:
                issues.append(f"{key} paralelas")
            if any(min(pair) == 0 for pair in data["recorridos_por_sentido"].values()):
                issues.append(f"{key} sin ambos sentidos en todo el eje")
        parts = set().union(*(tested[key][1] for key in keys))
        services = set().union(*(tested[key][2] for key in keys))
        yield (
            name,
            " ".join(keys),
            len(parts),
            sum(model.parts[p].length for p in parts),
            len(services),
            " · ".join(issues) or "comprobar atributos, accesos y paradas",
            check,
        )


def prepare(survey, expected, output):
    with survey.open(encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f, delimiter="\t"))
    model = Network.read({s for service in expected.values() for s in service["paradas"]})
    axes = corridors(model)
    if set(axes) != {x["id"] for x in rows} or len(axes) != len(rows):
        raise ValueError("El corte y los criterios usan distintos ejes")
    if any(axes[x["id"]].length != int(x["referencia_m"]) for x in rows):
        raise ValueError("Se necesita un nuevo contraste de longitudes")
    pending = {x["id"] for x in rows if int(x["coincidencia_m"]) == 0}
    source = checked_path(json.loads((ROOT / "fuentes.json").read_text()), "tramos", ROOT)
    tested = {
        k: (r, parts, pats)
        for k, r, parts, pats in classify(axes, expected, parallels(model), source)
    }
    batches = list(groups(read_table("familias"), axes, pending))
    table(
        output,
        "familias",
        "propuesta ejes tramos metros_del_grupo patrones controles_previos comprobación",
        summary(batches, tested, model),
    )
    dump(output, "ensayo-por-eje", {k: d[0] for k, d in tested.items()})
    return {
        **dossiers(survey, output, axes, pending, tested, model, expected),
        "ejes_sin_coincidencia": len(pending),
        "familias_de_trabajo": len(batches),
        "ejes_con_lectura_en_ambos_sentidos": sum("lector" in tested[k][0] for k in pending),
        "requieren_revisión_del_trazado": {
            k: str(tested[k][0]["revisar"]) for k in sorted(pending) if "revisar" in tested[k][0]
        },
        "ejes_por_grupo": dict(Counter(len(keys) for name, keys, check in batches)),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--ejes", required=True, type=Path, help="ejes.tsv del corte ya contrastado"
    )
    parser.add_argument("--patrones", type=Path, default=ROOT / "salida/esperado/patrones.json")
    parser.add_argument("--salida", type=Path, default=ROOT / "salida/preparacion")
    args = parser.parse_args()
    print(
        json.dumps(
            prepare(args.ejes, json.loads(args.patrones.read_text()), args.salida),
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
