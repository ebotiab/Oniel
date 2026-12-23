"""Compone primero lo esperado y después compara cada versión acreditada de Oniel."""

from __future__ import annotations

import argparse
import csv
import json
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path

import alamedilla
import aldea
import navarra_710 as na
import oferta_bidasoa
import pasillo
import pasos_sin_parada
import valladolid_100
import vias_habituales
import vilecha
from accesos import REFERENCES, verify_pair
from agujas import sin_repetir
from catalogo import compare_catalogue
from cotejo import (
    continuity,
    contrast,
    local_snapshot,
    matches,
    parallel_rules,
    segment_lines,
    total,
    verify_release,
)
from ejes import corridors, read_table
from horarios import ROOT
from itinerarios import itinerary, read_rules
from posiciones import positions, supported
from programa import INITIAL_DATE, dates_as_ranges, patterns
from red import ALIASES, TO_GRID, Network, checked_path, features
from vilafranca import diversion, passages

CATEGORIES = ("AV", "MD", "total")
FORBIDDEN = {
    "CERCANIAS",
    "CERCANÍAS",
    "RODALIA",
    "RODALIES",
    "RG1",
    "RT1",
    "RT2",
    "RL1",
    "RL3",
    "RL4",
}


def table(path, name, header, rows):
    path.mkdir(parents=True, exist_ok=True)
    with (path / (name + ".tsv")).open("w", encoding="utf-8", newline="") as file:
        writer = csv.writer(file, delimiter="\t", lineterminator="\n", quoting=csv.QUOTE_ALL)
        writer.writerow(header.split())
        writer.writerows(rows)


def dump(path, name, data):
    path.mkdir(parents=True, exist_ok=True)
    (path / (name + ".json")).write_text(
        json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )


def official_key(code):
    return ALIASES.get(code, code)


# La marca Intercity del fichero incluye Alvia y servicios por red convencional.
# Solo se incorpora al grupo AV si la ruta declarada usa un tramo de alta velocidad.
FAST_LINES = frozenset("010 026 030 036 040 042 046 050 080 082 084 982 984".split())


def scope_for(group, path):
    if group != "IC":
        return group
    if not path:
        return "por determinar"
    if FAST_LINES.intersection(leg.part.section.line for leg in path):
        return "AV"
    return "otra LD en estudio"


def origin_data(asof, output, downloads=None):
    services, sources, duplicates = patterns(downloads)
    calls = {place for p in services for place in p.sequence}
    if len(services) != len({p.key for p in services}):
        raise ValueError("Patrones de servicio duplicados")
    g = Network.read(calls)
    observations = tuple(positions(g))
    confirmed = passages(observations)
    by_date = []
    table(
        output,
        "observaciones",
        "consulta cabecera fuente viaje estado tramo distancia_m otros_a_10_m",
        observations,
    )
    axes = corridors(g)
    rules = read_rules()
    parts = defaultdict(set)
    pending = []
    expected = {}
    members = defaultdict(list)
    for axis in axes.values():
        for leg in axis.steps:
            members[leg.part.key].append(axis.key)
    for p in services:
        if FORBIDDEN.intersection(label.upper() for label in p.labels):
            raise ValueError(f"Cercanías entre los servicios esperados {p.key}")
        legs, reason = itinerary(axes, rules, p.group, p.sequence, p.operator, p.via)
        legs = vias_habituales.habituales(axes, p.operator, p.trains, legs)
        if not supported(p):
            legs, reason = (), "desvío fuera del periodo o de los trenes confirmados"
        current = any(d >= asof for d in p.dates)
        if p.via == "Vilafranca":
            common, access, records, resolved = diversion(p, axes, rules, confirmed)
            by_date.extend(records)
            for portion in (common, access):
                if any(row[2] >= asof and (portion == common or row[5]) for row in records):
                    for leg in portion:
                        parts[leg.part.key].add(("MD", 1 if leg.origin == leg.part.a else -1))
            if resolved:
                legs, reason = resolved, "asignado"
        scope = scope_for(p.group, legs)
        expected[p.key] = {
            "operador": p.operator,
            "grupo": p.group,
            "ámbito": scope,
            "servicios": sorted(p.labels),
            "paradas": list(p.sequence),
            "fuentes": {k: dates_as_ranges(days) for k, days in p.days.items()},
            "calendario": {k: dates_as_ranges(days) for k, days in p.trains.items()},
            "huellas": [
                [source, num, signature, dates_as_ranges(days)]
                for (source, num, signature), days in sorted(p.schedules.items())
            ],
            "estado": "última fecha anterior al corte" if not current else "oferta registrada",
            "observaciones": sorted(p.notices),
            "asignación": reason,
            "tramos": [[leg.part.key, 1 if leg.origin == leg.part.a else -1] for leg in legs],
        }
        if p.movements:
            movements = []
            for (src, number, full, signature), days in sorted(p.movements.items()):
                journey, explanation = itinerary(axes, rules, p.group, full, p.operator, p.via)
                movements.append(
                    {
                        "fuente": src,
                        "tren": number,
                        "fechas": dates_as_ranges(days),
                        "secuencia": list(full),
                        "huella": signature,
                        "asignación": explanation,
                        "tramos": [
                            [leg.part.key, 1 if leg.origin == leg.part.a else -1] for leg in journey
                        ],
                    }
                )
            expected[p.key]["movimientos"] = movements
        if not current:
            pending.append(("calendario anterior al corte", p.key, max(p.dates)))
        if not legs:
            pending.append((reason, p.key, " ".join(p.sequence)))
        else:
            for leg in legs:
                if current:
                    parts[leg.part.key].add((scope, 1 if leg.origin == leg.part.a else -1))
    table(
        output,
        "catálogo",
        "línea referencia_legal km_publicados tramos_gestor metros_gestor ejes partes_con_viajes revisión",
        compare_catalogue(g, members, parts),
    )
    if len({(r[1], r[2]) for r in by_date}) != len(by_date):
        raise ValueError("Tren y fecha repetidos en el paso por Vilafranca")
    if set(confirmed) - {(r[1], r[2], r[3]) for r in by_date}:
        raise ValueError("Observación de L’Hospitalet sin viaje y sentido correspondientes")
    table(output, "vilafranca", "patrón número salida desde común acceso fuentes", sorted(by_date))
    dump(output, "patrones", expected)
    dump(output, "calendarios", sources)
    table(
        output,
        "tramos",
        "id catálogo línea eje origen destino ancho desde_m hasta_m longitud_m",
        (
            (
                k,
                t.section.source,
                t.section.line,
                " ".join(members[k]),
                t.a,
                t.b,
                t.section.gauge,
                t.start,
                t.end,
                t.length,
            )
            for k, t in sorted(g.parts.items())
        ),
    )
    table(
        output,
        "extremos-comunes",
        "tramo origen destino ancho candidatos",
        (
            (
                key,
                g.sections[key].origin,
                g.sections[key].destination,
                g.sections[key].gauge,
                " ".join(c for c in group if c != key),
            )
            for key, group in sorted(parallels(g).items())
        ),
    )
    table(output, "por-resolver", "tipo patrón detalle", sorted(pending))
    table(
        output,
        "coincidencias",
        "operador números motivo detalle días",
        ((*k, v) for k, v in sorted(duplicates.items())),
    )
    table(
        output,
        "incidencias-de-red",
        "motivo código referencia metros",
        ((*row, *[""] * (4 - len(row))) for row in sorted(g.issues)),
    )
    table(
        output,
        "servicios",
        "patrón operador ámbito origen destino productos fuentes desde hasta días estado itinerario observaciones",
        (
            (
                p.key,
                p.operator,
                expected[p.key]["ámbito"],
                p.sequence[0],
                p.sequence[-1],
                " ".join(sorted(p.labels)),
                " ".join(sorted(p.sources)),
                min(p.dates),
                max(p.dates),
                len(p.dates),
                expected[p.key]["estado"],
                expected[p.key]["asignación"],
                " / ".join(sorted(p.notices)),
            )
            for p in services
        ),
    )
    return g, axes, parts, services, expected


def regional_stops(model, manifest):
    """Códigos de otras redes. Contrasta la asignación con la coordenada del gestor."""
    result = {}
    # Una estación de enlace figura en cada línea, con un único código y nodo.
    por_codigo = {}
    por_nodo = {}
    for row in read_table("paradas"):
        line, node, code = row["línea_oniel"], row["nodo"], row["código"]
        if (
            por_codigo.setdefault(code, node) != node
            or por_nodo.setdefault(node, code) != code
            or (line, node) in result
            or code not in model.points
        ):
            raise ValueError(f"Correspondencia regional repetida o desconocida {code}")
        result[line, node] = code
    for (line, node), code in result.items():
        detail = manifest.get(f"lines/{line}.json")
        if detail is None:
            continue
        matches = [s for s in detail["nodes"] if s["id"] == node]
        if len(matches) != 1 or matches[0]["kind"] != "estacion" or matches[0]["adif_code"]:
            raise ValueError(f"Estación regional incorrecta {code} en {line}")
        x, y = TO_GRID(matches[0]["lon"], matches[0]["lat"])
        point = model.points[code]
        if (x - point.x) ** 2 + (y - point.y) ** 2 > 100**2:
            raise ValueError(f"Estación regional alejada más de 100 m {code}")
    return result


def deployment(manifest, regional):
    """No infiere la circulación de un tren a partir de la existencia de una línea."""
    problems = []
    stations = defaultdict(set)
    segments = {}
    owners = Counter()
    shapes = {}
    details = [v for k, v in manifest.items() if k.startswith("lines/")]
    day = manifest["coverage.json"]["reference_date"]
    for entry in details:
        problems.extend(continuity(entry))
        line = entry["line"]["id"]
        if entry["date"] != day:
            problems.append(("fecha distinta", line, entry["date"]))
        for station in entry["nodes"]:
            if station["kind"] == "estacion" and station["adif_code"]:
                stations[official_key(station["adif_code"])].add(station["id"])
            elif code := regional.get((line, station["id"])):
                stations[code].add(station["id"])
            elif (
                station["kind"] == "referencia"
                and station["id"] == "frontera-bidasoa-ets"
                and line == "pasaia-frontera-bidasoa"
            ):
                stations["ETS-Bidasoa"].add(station["id"])
            elif (
                station["kind"] == "referencia"
                and station["id"] == "frontera-pertus"
                and line == "llers-frontera-pertus"
            ):
                # Límite del recorrido español, sin estación, código comercial ni hora.
                stations["LFP-frontera"].add(station["id"])
            elif station["kind"] == "referencia" and station["id"] == "frontera-" + line:
                if line == "portbou-iberico":
                    stations["C7931"].add(station["id"])
                elif line == "portbou-estandar":
                    stations["SNCF-portbou"].add(station["id"])
                elif line == "badajoz-elvas":
                    stations["37610"].add(station["id"])
        features = {
            f["properties"]["seq"]: f["geometry"] for f in entry["segment_features"]["features"]
        }
        for segment in entry["segments"]:
            k = segment["id"]
            by_operator = entry["counts_by_operator"].get(k, {})
            # Dos fichas pueden recorrer la misma arista. Solo se admite si
            # conserva titular, geometría, extremos, atributos y recuentos.
            owner = segment["line_id"]
            owners[k] += int(owner == line)
            signature = (
                {name: v for name, v in segment.items() if name not in ("seq", "km_from", "km_to")},
                features[segment["seq"]],
                by_operator,
            )
            if k in shapes and shapes[k] != signature:
                problems.append(("arista compartida incoherente", k))
            shapes[k] = signature
            if entry["counts"].get(k, 0) != sum(by_operator.values()):
                problems.append(("suma por operador", k))
            if set(by_operator).intersection(entry.get("missing_operator_ids", ())):
                problems.append(("operador sin horario con pasos", k))
            segments[k] = (owner, by_operator)
    for k, n in owners.items():
        if n != 1:
            problems.append(("identificador sin titular único", k, n))
    seen = set()
    report = manifest["alternatives.json"]
    if report["date"] != day:
        problems.append(("alternativas de otra fecha", report["date"]))
    for s in report["segments"]:
        key = s["segment_id"]
        if key in seen or key not in segments or s["by_operator"] != segments[key][1]:
            problems.append(("alternativa repetida o sin correspondencia", key))
        seen.add(key)
    # La ficha convencional y la de alta velocidad de Atocha comparten un nodo del visor.
    # Esto solo concilia la parada. En la topología y en los horarios se mantienen separados
    # los accesos 18000 y 60000. No se convierte un servicio de Cercanías en un regional.
    if stations.get("60000") == {"madrid-puerta-de-atocha"} and "18000" not in stations:
        conventional = manifest.get("lines/convencional-madrid-alcazar-cordoba.json", {})
        if any(n["id"] == "madrid-puerta-de-atocha" for n in conventional.get("nodes", [])):
            stations["18000"].add("madrid-puerta-de-atocha")
    for code, ids in stations.items():
        if len(ids) > 1:
            problems.append(("varios nodos para el mismo código", code, sorted(ids)))
    return stations, segments, problems


def parallels(network):
    """Tramos de catálogo con los mismos extremos, aun si el orden es distinto."""
    groups = defaultdict(list)
    for code, section in network.sections.items():
        key = tuple(sorted([section.origin, section.destination]))
        groups[key].append(code)
    return {
        code: sorted(others) for others in groups.values() if len(others) > 1 for code in others
    }


def review_parts(axis, limit):
    """La cercanía al final de una ficha no acredita el tramo siguiente."""
    if limit == "-":
        return {s.part.key for s in axis.steps}
    keys = set()
    for interval in limit.split(","):
        a, b = interval.split(":")
        for leg in axis.cut(a, b):
            if leg.part.key in keys:
                raise ValueError(f"Se repite la zona revisada {interval} en {axis.key}")
            keys.add(leg.part.key)
    return keys


def suspended_parts(asof, axes, plans, intervals, sources):
    """Vía temporalmente sin el servicio en ambos sentidos, sin añadir trenes al calendario."""
    by_id = {item["tramo"]: item for item in plans}
    evidence = {}
    for row in intervals:
        plan = by_id[row["plan"]]
        start = date.fromisoformat(plan["inicio"])
        review = date.fromisoformat(plan["revisión"])
        refs = row["referencia"].split()
        if (
            review < start
            or not refs
            or not set(refs) <= set(plan["referencia"].split())
            or any(not sources.get(r, {}).get("origen") for r in refs)
        ):
            raise ValueError(f"Faltan fuentes para el plan de {row['plan']}")
        axis, scope = axes[row["eje"]], row["ámbito"]
        if scope not in axis.scope.split("+"):
            raise ValueError(f"Ámbito de suspensión ajeno al eje {axis.key}")
        if not start <= asof <= review:
            continue
        for leg in axis.cut(row["de"], row["a"]):
            key = axis.key, leg.part.key, scope
            if key in evidence:
                raise ValueError(f"Suspensión duplicada en {key}")
            evidence[key] = row
    return evidence


def reviewed_intervals(axes, reviews):
    """Una revisión por eje y categoría, incluso cuando comparten parte de la vía."""
    validated = {}
    for review in reviews:
        key = review["eje"]
        if key not in axes:
            raise ValueError(f"Eje desconocido {key}")
        intervals = review_parts(axes[key], review["intervalos"])
        for scope in review["ámbito"].split("+"):
            if scope not in axes[key].scope.split("+"):
                raise ValueError(f"Ámbito de revisión ajeno al eje {key}")
            if (key, scope) in validated:
                raise ValueError(f"Revisión duplicada en {key} {scope}")
            validated[key, scope] = intervals
    return validated


def measure(axes, compared, seen, ambiguous, suspended=None, one_way=frozenset()):
    suspended = suspended or {}
    validated = reviewed_intervals(axes, read_table("revisiones"))
    lengths = defaultdict(list)
    checked = defaultdict(list)
    for x in compared:
        key = x["eje"]
        part = f"{x['sección']}:{x['desde']}-{x['hasta']}"
        accounted = []
        x["suspendido"] = []
        # En un haz paralelo la proximidad por sí sola puede contar dos veces
        # la misma plataforma o atribuir una vía de otro ancho a este servicio.
        x["tramos_con_iguales_extremos"] = ambiguous.get(x["sección"], [])
        for scope in axes[key].scope.split("+"):
            lengths[scope].append((x["sección"], x["desde"], x["hasta"]))
            if part not in validated.get((key, scope), ()) or (
                x["tramos_con_iguales_extremos"]
                and (len(x["tramos_con_iguales_extremos"]) != 2 or not x.get("identificación"))
            ):
                continue
            directions = {d for group, d in seen[part] if scope in group.split("+")}
            held = (key, part, scope) in suspended
            if held and directions:
                raise ValueError(
                    f"Hay trenes en un tramo declarado sin servicio en {key} {part} {scope}"
                )
            one = len(directions) == 1 and (key, part, scope, next(iter(directions))) in one_way
            if one:
                x.setdefault("oferta_en_un_sentido", []).append(scope)
            if directions == {-1, 1} or held or one:
                if held:
                    x["suspendido"].append(scope)
                checked[scope].extend(x["intervalos"])
                accounted.append(scope)
        x["contrastado"] = accounted
    for series in (lengths, checked):
        series["total"] = series["AV"] + series["MD"]
    return {
        k: dict(
            metros_contrastados=total(sin_repetir(checked[k])),
            metros_de_ejes_en_estudio=total(sin_repetir(lengths[k])),
        )
        for k in CATEGORIES
    }


def without_rail(asof, plans, stops):
    """Identificar la infraestructura conservada solo durante el periodo acreditado."""
    by_path = {item["tramo"]: item for item in plans}
    result = {}
    for group in stops:
        row = by_path[group["tramo"]]
        start = date.fromisoformat(row["inicio"])
        review = date.fromisoformat(row["revisión"])
        if not row["referencia"] or review < start:
            raise ValueError(f"Revisar las fuentes de {group['tramo']}")
        if start <= asof <= review:
            for code in group["códigos"].split():
                if code in result:
                    raise ValueError(f"Duplicada la suspensión en {code}")
                result[code] = row["servicio"]
    return result


def compare(path, asof, output, material, *, local=False):
    g, axes, seen, services, expected = material
    if local:
        sha, manifest = None, local_snapshot(path)
        output = output / "prueba-local"
    else:
        sha, manifest = verify_release(path)
        output = output / sha[:12]
    coverage = manifest["coverage.json"]
    regional = regional_stops(g, manifest)
    stations, segments, problems = deployment(manifest, regional)
    links = matches()
    records = json.loads((ROOT / "fuentes.json").read_text())
    refs = {c: checked_path(records, "osm-planetario-" + c) for c in REFERENCES}
    data = {}
    for _, _, segment in REFERENCES.values():
        name = "lines/" + segment.split(":")[0] + ".json"
        if name in manifest:
            data.update(segment_lines(manifest[name]))
    identified = verify_pair(refs, g.sections, data)
    dump(output, "villaverde", identified)
    via, cota = valladolid_100.comprobar(
        lambda k: checked_path(records, k), g.sections["011000165"].path
    )
    accesos = {}
    for tramo in (valladolid_100.LLEGADA, valladolid_100.SALIDA):
        clave = "lines/" + tramo.split(":")[0] + ".json"
        if clave in manifest:
            accesos.update(segment_lines(manifest[clave]))
    paso = None
    mismatches_100 = []
    if {valladolid_100.LLEGADA, valladolid_100.SALIDA} <= accesos.keys():
        paso = valladolid_100.comparar(
            via, accesos[valladolid_100.LLEGADA], accesos[valladolid_100.SALIDA]
        )
        if not paso["continuo"]:
            mismatches_100 = [("paso por el andén", "10600", str(paso))]

    same_ends = parallels(g)
    pairs = parallel_rules(g.sections, same_ends, links)
    results = contrast(axes, manifest, links, identified, pairs, g.sections)
    held = suspended_parts(
        asof, axes, read_table("suspensiones"), read_table("infraestructura-suspendida"), records
    )
    reviewed = pasillo.reviewed(asof, manifest, expected)
    reviewed |= alamedilla.reviewed(asof, manifest, expected)
    reviewed |= oferta_bidasoa.reviewed(asof, manifest, expected)
    reviewed |= vilecha.reviewed(asof, expected)
    reviewed |= vias_habituales.reviewed(axes, expected)
    totals = measure(axes, results, seen, same_ends, held, reviewed)
    table(
        output,
        "suspendidos",
        "eje tramo ámbito servicio referencias metros_contrastados fichas",
        (
            (
                x["eje"],
                part,
                scope,
                notice["servicio"],
                notice["referencia"],
                x["medidos"] if scope in x["suspendido"] else 0,
                " ".join(sorted(x["referencias"])),
            )
            for x in results
            for part in [f"{x['sección']}:{x['desde']}-{x['hasta']}"]
            for scope in ("AV", "MD")
            if (notice := held.get((x["eje"], part, scope)))
        ),
    )
    dump(output, "paralelas", [x for x in results if (x["eje"], x["sección"]) in pairs])
    bypart = defaultdict(list)
    ids = set()
    for x in results:
        bypart[f"{x['sección']}:{x['desde']}-{x['hasta']}"].append(x)
        ids.update(x["referencias"])
    mismatches = list(mismatches_100)
    puntos = na.referencia(
        lambda k: checked_path(records, k),
        {k: g.sections[k].path for k in ("017100010", "017100030", "017100040", "011000380")},
    )
    tramos_navarra = {}
    control_navarra = None
    ids_navarra = (na.ENTRADA, na.SALIDA, na.NORTE, na.VITORIA, na.DONOSTIA)
    for nombre in {i.split(":")[0] for i in ids_navarra}:
        clave = f"lines/{nombre}.json"
        if clave in manifest:
            tramos_navarra.update(segment_lines(manifest[clave]))
    if set(ids_navarra) <= tramos_navarra.keys():
        control_navarra = na.contraste(puntos, tramos_navarra)
        if not control_navarra["coincide"]:
            mismatches.append(("Línea 710", "80100 y 11300", str(control_navarra)))
    centro = aldea.referencia(
        lambda k: checked_path(records, k),
        [g.sections[k].path for k in ("036000140", "036000145", "036200010")],
    )
    tramos_aldea = {}
    control_aldea = None
    ids_aldea = (aldea.LLEGADA, aldea.SALIDA, aldea.RAMAL)
    for nombre in {i.split(":")[0] for i in ids_aldea}:
        clave = f"lines/{nombre}.json"
        if clave in manifest:
            tramos_aldea.update(segment_lines(manifest[clave]))
    if set(ids_aldea) <= tramos_aldea.keys():
        control_aldea = aldea.contraste(centro, tramos_aldea)
        if not control_aldea["continuo"]:
            mismatches.append(("L’Aldea", "65402", str(control_aldea)))
    anchors = []
    for key, lines in links.items():
        axis = axes[key]
        sequence = [axis.steps[0].origin] + [leg.destination for leg in axis.steps]
        for line in lines:
            if f"lines/{line}.json" not in manifest:
                anchors.append((key, line, "", sequence[0], sequence[-1], "sin ficha", "", ""))
                continue
            entry = manifest[f"lines/{line}.json"]
            codes = [
                official_key(code)
                for n in entry["nodes"]
                if (code := n.get("adif_code") or regional.get((line, n["id"])))
            ]
            match = [code for code in codes if code in sequence]
            positions = [sequence.index(code) for code in match]
            direction = "sin dos referencias"
            if len(positions) >= 2:
                if positions == sorted(positions):
                    direction = "directo"
                elif positions == sorted(positions, reverse=True):
                    direction = "inverso"
                else:
                    problems.append(("orden de las estaciones", key, line))
                    direction = "incoherente"
            anchors.append(
                (
                    key,
                    line,
                    entry["line"]["short_name"],
                    sequence[0],
                    sequence[-1],
                    direction,
                    " ".join(match),
                    " ".join(c for c in codes if c not in sequence),
                )
            )
    table(
        output,
        "anclajes",
        "eje línea_oniel numeración origen destino orden códigos_comunes otros_códigos",
        anchors,
    )
    calls = {s for p in services for s in p.sequence}

    def station(code):
        return " ".join(sorted(stations.get(code, ())))

    suspended = without_rail(asof, read_table("suspensiones"), read_table("paradas-suspendidas"))
    secciones = {s.part.section.key for eje in axes.values() for s in eje.steps}
    referencias = pasos_sin_parada.pasos(
        features(records, "dependencias", "COD_DEPEND"),
        secciones,
        stations,
        segments,
        ids,
        calls,
        suspended,
    )
    recorridos = {
        tramo
        for ficha in expected.values()
        for trayecto in (ficha, *ficha.get("movimientos", ()))
        for tramo, _ in trayecto["tramos"]
    }
    acceso = pasos_sin_parada.acceso_guillarei(g.sections, axes, segments, ids, recorridos)
    for code in sorted(calls | stations.keys()):
        if not station(code):
            mismatches.append(
                ("parada o límite sin código en el visor", code, g.names.get(code, ""))
            )
        elif code not in calls and code in suspended:
            mismatches.append(
                (
                    "parada conservada durante el transbordo",
                    code,
                    station(code) + " · " + suspended[code],
                )
            )
        elif code in referencias:
            ficha_paso = referencias[code]
            mismatches.append(
                (
                    "punto de paso sin parada comercial",
                    code,
                    f"{ficha_paso.nodo} · {ficha_paso.tramo} · {ficha_paso.motivo}",
                )
            )
        elif code not in calls:
            mismatches.append(("parada del visor sin patrón esperado", code, station(code)))
    for k in sorted(segments.keys() - ids):
        if acceso and k == pasos_sin_parada.ACCESO:
            mismatches.append(
                (
                    "acceso conservado fuera del itinerario del Celta",
                    k,
                    "068140010 · 858 m entre 22200 y A2240. El Celta utiliza la 816.",
                )
            )
        else:
            mismatches.append(("tramo publicado sin correspondencia revisada", k, ""))
    for source in coverage.get("datasets", []) + coverage.get("unavailable_datasets", []):
        if date.fromisoformat(source["valid_to"]) < asof:
            mismatches.append(
                ("fuente caducada en la aplicación", source["id"], source["valid_to"])
            )
    cross = []
    for p in services:
        record = expected[p.key]
        keys = [key for key, direction in record["tramos"]]
        lacking = [
            k
            for k in keys
            if not any(
                set(record["ámbito"].split("+")).issubset(x["contrastado"])
                and x["medidos"] == x["metros"]
                for x in bypart[k]
            )
        ]
        unstopped = [s for s in p.sequence if not station(s)]
        route = "pendiente de revisión" if keys and not lacking and not unstopped else "incompleto"
        if not keys:
            route = record["asignación"]
        # Se comprueban aparte, sin sumar el movimiento sin venta a la oferta.
        physical = []
        for move in record.get("movimientos", []):
            full = [k for k, _ in move["tramos"]]
            complete = all(
                any(
                    set(record["ámbito"].split("+")).issubset(x["contrastado"])
                    and x["medidos"] == x["metros"]
                    for x in bypart[k]
                )
                for k in full
            )
            physical.append(
                sorted({ref for k in full for x in bypart[k] for ref in x["referencias"]})
                if complete
                else []
            )
        cross.append(
            (
                p.key,
                route,
                " ".join(unstopped),
                " ".join(lacking),
                " ".join(
                    sorted({ref for k in keys for x in bypart[k] for ref in x["referencias"]})
                ),
                json.dumps(physical, ensure_ascii=False) if physical else "",
            )
        )
    table(
        output,
        "estaciones",
        "código nombre identificadores_oniel",
        ((code, g.names.get(code, ""), station(code)) for code in sorted(calls | stations.keys())),
    )
    table(
        output,
        "recorridos",
        "patrón estado paradas_sin_correspondencia tramos_sin_verificar tramos_oniel movimientos",
        cross,
    )
    table(output, "diferencias", "incidencia identificador detalle", mismatches)
    dump(output, "geometría", results)
    dump(output, "integridad", problems)
    table(
        output,
        "ejes",
        "id ámbito nombre fuente fecha referencia_m coincidencia_m revisado_m",
        (
            (
                k,
                axis.scope,
                axis.name,
                axis.evidence,
                asof,
                axis.length,
                sum(x["medidos"] for x in results if x["eje"] == k),
                sum(x["medidos"] for x in results if x["eje"] == k and x["contrastado"]),
            )
            for k, axis in axes.items()
        ),
    )
    summary = {
        "commit": sha,
        "corte": str(asof),
        "día_del_visor": coverage["reference_date"],
        "patrones": len(services),
        "ámbitos": dict(Counter(x["ámbito"] for x in expected.values())),
        "ejes_con_algún_intervalo": len(
            {x["eje"] for x in results if x["contrastado"] and x["medidos"]}
        ),
        "con_última_fecha_anterior": sum(max(p.dates) < asof for p in services),
        "estado_de_la_asignación": dict(Counter(x["asignación"] for x in expected.values())),
        "diferencias": dict(Counter(i[0] for i in mismatches)),
        "catálogo_en_estudio": totals,
        "comprobaciones_de_integridad_fallidas": len(problems),
        "control_100": {"cota_ign_m": round(cota, 3), "valladolid": paso},
        "control_navarra": control_navarra,
        "control_aldea": control_aldea,
        "cobertura_nacional": None,
    }
    dump(output, "resumen", summary)
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--instantanea-local",
        type=Path,
        help="Carpeta generada por el exportador, sin atribuirla a producción.",
    )
    mode.add_argument(
        "--acta",
        type=Path,
        action="append",
        help="Fichero del registro o carpeta capturada con acta.json. Repetible.",
    )
    mode.add_argument(
        "--solo-esperado",
        action="store_true",
        help="Construir sin leer ninguna publicación de Oniel.",
    )
    parser.add_argument("--salida", type=Path, default=ROOT / "salida")
    parser.add_argument(
        "--originales",
        type=Path,
        help="Otra ubicación de los mismos ficheros, con las mismas huellas",
    )
    parser.add_argument("--fecha", type=date.fromisoformat, default=INITIAL_DATE)
    args = parser.parse_args()
    material = origin_data(args.fecha, args.salida / "esperado", args.originales)
    if args.solo_esperado:
        print(f"{len(material[-1])} patrones. No se ha leído ninguna publicación.")
        return
    errors = 0
    for path in args.acta or [args.instantanea_local or ROOT / "registro/inicio.json"]:
        report = compare(
            path, args.fecha, args.salida, material, local=args.instantanea_local is not None
        )
        print(json.dumps(report, indent=2, ensure_ascii=False))
        errors += report["comprobaciones_de_integridad_fallidas"]
    if errors:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
