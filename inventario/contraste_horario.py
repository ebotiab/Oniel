"""Compara el inventario contra una importación aislada, sin atribuirla al visor."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
from collections import Counter, defaultdict
from datetime import date, timedelta
from pathlib import Path

import networkx as nx

import irun
from control import FORBIDDEN, dump, table
from horarios import FRANCE, ROOT
from itinerarios import ordered
from programa import commuter, oferta_rl3_1917, time_fingerprint
from red import ALIASES


def expand(text):
    """También detecta un solape accidental en los calendarios resumidos."""
    days = set()
    for entry in text.split():
        limits = entry.split("/")
        if len(limits) not in (1, 2):
            raise ValueError(f"Fecha no válida {entry}")
        a, b = date.fromisoformat(limits[0]), date.fromisoformat(limits[-1])
        if b < a:
            raise ValueError(f"Intervalo invertido {entry}")
        for offset in range((b - a).days + 1):
            day = (a + timedelta(days=offset)).isoformat()
            if day in days:
                raise ValueError(f"Día repetido {day}")
            days.add(day)
    return days


def read_tsv(path, key):
    values = {}
    with path.open(encoding="utf-8") as f:
        for record in csv.DictReader(f, delimiter="\t"):
            if record[key] in values:
                raise ValueError(f"Identificador repetido en {path.name}")
            values[record[key]] = record
    return values


# Códigos franceses del extracto de SNCF que no comparten identificador con
# Renfe. Se enumeran para que una parada sin revisar no se elimine por prefijo.
FRENCH_STATIONS = FRANCE | {
    "ETS-2582",  # Hendaia
    "87686006",
    "87688887",
    "87703975",
    "87773200",
    "87781005",
    "87781278",
    "87761007",
    "79316",
    "87785006",
    *"87611004 87611707 87611723 87612002 87612010 87615013 87615039 87615054 87615112 87615286 87616011 87618215 87765008 87765354 87773408 87773457 87773556 87775023 87775114 87781062 87781088 87784157 87784173 87784207 87784231 87784256 87784264 87784298".split(),
}


def public_calls(stops):
    calls = [
        (ALIASES.get(code, code), arr, dep, pickup, drop)
        for code, arr, dep, pickup, drop in stops
        if pickup or drop
    ]
    codes = [item[0] for item in calls]
    if codes in (["94_34009", "94_57497", "37606"], ["37606", "94_57497", "94_34009"]):
        # La cabecera de Entroncamento evita presentar Elvas como término del tren.
        calls = [item for item in calls if item[0] != "94_34009"]
        codes = [item[0] for item in calls]
    if codes in (["94_57497", "37606"], ["37606", "94_57497"]):
        # Elvas da la hora de contraste del lado portugués. La red termina en la 37610.
        return [("37610" if s[0] == "94_57497" else s[0], *s[1:]) for s in calls]
    if "ETS-2582" in codes:
        # La hora cotejada es la de Hendaia. No hay parada en el puente.
        if codes[-2:] != ["ETS-2649", "ETS-2582"] or codes.count("ETS-2582") != 1:
            raise ValueError("Revisar la continuidad entre Ficoba y Hendaia")
        return [*calls[:-1], ("ETS-Bidasoa", *calls[-1][1:])]
    if "79315" in codes and "87785006" in codes:
        if codes[:2] == ["79315", "87785006"] and all(c in FRENCH_STATIONS for c in codes[2:]):
            return [calls[0], ("SNCF-portbou", *calls[1][1:])]
        if codes[-2:] == ["87785006", "79315"] and all(c in FRENCH_STATIONS for c in codes[:-2]):
            return [("SNCF-portbou", *calls[-2][1:]), calls[-1]]
        return calls
    if "87374" not in codes or "04307" not in codes:
        return calls
    # Comparar la hora de la estación contigua a la sección española, en
    # ambos sentidos. La hora no procede de un punto ficticio en el túnel.
    i, j = codes.index("87374"), codes.index("04307")
    if abs(i - j) != 1 or codes.count("87374") != 1:
        return calls
    if i < j and all(c in FRENCH_STATIONS for c in codes[:i]):
        return [("LFP-frontera", *calls[i][1:]), *calls[j:]]
    if i > j and all(c in FRENCH_STATIONS for c in codes[i + 1 :]):
        return [*calls[:i], ("LFP-frontera", *calls[i][1:])]
    return calls


def canonical_path(passes):
    """Los identificadores de Oniel codifican la orientación de la ficha titular."""
    # Los pasos estimados pueden carecer de hora de entrada. El orden de las
    # filas no sirve para encadenarlos. Se exige una única cadena dirigida.
    edges = {}
    ends = set()
    for segment, direction, kind in passes:
        if direction is None or kind == "indeterminado":
            return ()
        _, origin, destination = segment.split(":")
        a, b = (origin, destination) if direction else (destination, origin)
        if a in edges or b in ends or a == b:
            return ()
        edges[a] = b
        ends.add(b)
    starts = set(edges) - ends
    if len(starts) != 1:
        return ()
    result = [starts.pop()]
    while result[-1] in edges:
        result.append(edges.pop(result[-1]))
    return () if edges else tuple(result)


def station_path(segments, stops):
    """Descarta prolongaciones de la polilínea próximas al punto de parada.

    La posición oficial y la del nodo dibujado pueden diferir unos metros.
    Solo se recorta una prolongación de un árbol continuo que ya enlaza, sin
    alternativa posible, todas las paradas. No se crean enlaces nuevos.
    """
    if not segments or not stops or not all(stops) or len(set(stops)) != len(stops):
        return None
    graph = nx.Graph()
    for key in segments:
        _, a, b = key.split(":")
        if graph.has_edge(a, b):
            return None
        graph.add_edge(a, b, key=key)
    if not nx.is_tree(graph) or any(stop not in graph for stop in stops):
        return None
    path = nx.shortest_path(graph, stops[0], stops[-1])
    if not ordered(stops, path):
        return None
    return {graph[a][b]["key"] for a, b in zip(path[:-1], path[1:], strict=True)}


def enlaces_del_cim(segments, stops, parts):
    """La 200 termina en A7080 para el tren que entra en Delicias por la 290.

    La celda geográfica de la aguja también toca el acceso de la 200 a
    Delicias. Solo se descarta esa prolongación si la sucesión independiente
    de secciones exige usar el cambiador y el tren no recorre la 022000260.
    """
    acceso = "zaragoza-castejon-logrono:zaragoza-delicias:aguja-cim-zaragoza"
    entrada = "zaragoza-castejon-logrono:aguja-cim-zaragoza:utebo"
    cambio = "enlace-cambiador-zaragoza:cambiador-zaragoza-delicias:aguja-cim-zaragoza"
    salida = "enlace-cambiador-zaragoza:bif-cambiador-zaragoza:cambiador-zaragoza-delicias"
    delicias = "lav-madrid-barcelona:bif-cambiador-zaragoza:zaragoza-delicias"
    if acceso not in segments or not any(k.startswith("022900010:") for k, _ in parts):
        return segments
    if any(k.startswith("022000260:") for k, _ in parts):
        return segments
    if not {entrada, cambio, salida, delicias} <= segments or "zaragoza-delicias" not in stops:
        return None
    secuencia = [
        ("022000250:0-1480", 1),  # 70803 → A7080
        ("022900010:0-300", 1),  # A7080 → 70899
        ("120600010:0-442", -1),  # 70899 → 04031
        ("120540020:0-1395", 1),  # 04031 → 04040
    ]
    retorno = [(k, -sentido) for k, sentido in reversed(secuencia)]
    traza = [(k, sentido) for k, sentido in parts]
    if sum(k.startswith("022900010:") for k, _ in traza) != 1:
        return None
    i = next(i for i, (k, _) in enumerate(traza) if k.startswith("022900010:"))
    if traza[max(0, i - 1) : i + 3] == secuencia:
        hacia_delicias = True
    elif traza[max(0, i - 2) : i + 2] == retorno:
        hacia_delicias = False
    else:
        return None
    # El camino comercial tiene que usar los cuatro enlaces en el sentido
    # indicado por Adif. Un segundo ciclo o una parada fuera de orden
    # siguen impidiendo la asignación.
    candidatos = segments - {acceso}
    ruta = station_path(candidatos, stops)
    if ruta is None:
        # El Intercity de Vigo invierte en León. Solo vale el retroceso
        # documentado por la secuencia de secciones y la parada comercial.
        proof = expected_reversal(candidatos, stops, parts)
        if proof is not None:
            ruta = {tramo for tramo, _ in proof[1]}
    if not ruta or not {entrada, cambio, salida, delicias} <= ruta:
        return None
    grafo = nx.Graph()
    grafo.add_edges_from(k.split(":")[1:] for k in ruta)
    camino = nx.shortest_path(grafo, stops[0], stops[-1])
    if (camino.index("utebo") < camino.index("zaragoza-delicias")) != hacia_delicias:
        return None
    return candidatos


def enlace_de_gobantes(segments, stops, parts):
    """B0201 y B0105 separan la 014 de los dos accesos a Santa Ana.

    Los extremos de las celdas del gestor alcanzan ambos accesos en el
    dibujo. Solo se prescinde de esas dos prolongaciones si el itinerario
    independiente exige la 014 y excluye las dos secciones por la estación.
    """
    if not segments or not any(k.startswith("140140100:") for k, _ in parts):
        return segments
    if "antequera-santa-ana" in stops or any(
        k.startswith(("140300065:", "140360010:")) for k, _ in parts
    ):
        return None
    secuencia = [
        ("140300075:0-46425", -1),  # 02005 → B0201
        ("140140100:0-8585", 1),  # B0201 → B0105
        ("140360020:0-7669", 1),  # B0105 → 02030
    ]
    retorno = [(k, -sentido) for k, sentido in reversed(secuencia)]
    traza = [(k, sentido) for k, sentido in parts]
    indices = [i for i, (k, _) in enumerate(traza) if k.startswith("140140100:")]
    if len(indices) != 1 or not 0 < indices[0] < len(parts) - 1:
        return None
    i = indices[0]
    paso = traza[i - 1 : i + 2]
    if paso not in (secuencia, retorno):
        return None
    candidatos = segments - {
        "lav-cordoba-malaga:antequera-santa-ana:bif-gobantes",
        "lav-antequera-granada:antequera-santa-ana:bif-bobadilla",
    }
    ruta = station_path(candidatos, stops)
    if (
        not ruta
        or not {
            "lav-cordoba-malaga:bif-gobantes:pb-alora",
            "enlace-gobantes-bobadilla:bif-gobantes:bif-bobadilla",
            "lav-antequera-granada:bif-bobadilla:antequera-av",
        }
        <= ruta
    ):
        return None
    grafo = nx.Graph()
    grafo.add_edges_from(k.split(":")[1:] for k in ruta)
    camino = nx.shortest_path(grafo, stops[0], stops[-1])
    if (camino.index("bif-gobantes") < camino.index("bif-bobadilla")) != (paso == secuencia):
        return None
    return candidatos


def enlaces_de_montijo(segments, stops, parts):
    """Reconoce el paso por la 520 entre las dos agujas de Montijo.

    La celda geográfica de cada junta alcanza también la vía que no se
    recorre. Se requieren los tres enlaces y la secuencia completa de
    secciones hasta Badajoz antes de separar las ramas. Las paradas por
    sí solas no bastan. Los trenes de La Garrovilla siguen otro recorrido.
    """
    if not segments:
        return segments
    directa = "lav-plasencia-badajoz:bif-granja-las-encinas:bif-la-isla-026"
    if not any(k.startswith("520-ME:") for k, _ in parts):
        return enlace_de_la_isla(segments, stops, parts, directa)
    variante = "lav-plasencia-badajoz:bif-montijo-este-026:bif-montijo-oeste-026"
    granja = "ramal-merida:bif-granja-las-encinas:aljucen"
    comunes = {
        "ramal-merida:aljucen:merida",
        "enlace-aljucen-la-garrovilla:aljucen:bif-la-isla",
        "enlace-bif-la-isla:bif-la-isla:bif-la-isla-026",
        "lav-plasencia-badajoz:bif-la-isla-026:bif-montijo-este-026",
        "enlace-montijo-este:bif-montijo-este-026:bif-montijo-este",
        "la-isla-san-nicolas:bif-montijo-este:montijo",
        "la-isla-san-nicolas:montijo:montijo-el-molino",
        "la-isla-san-nicolas:montijo-el-molino:bif-montijo-oeste",
        "enlace-montijo-oeste:bif-montijo-oeste:bif-montijo-oeste-026",
        "lav-plasencia-badajoz:bif-montijo-oeste-026:bif-san-nicolas",
    }
    if not comunes <= segments or not stops or not all(stops):
        return None
    via = [(k, d) for k, d in parts]
    llamadas = list(stops)
    if llamadas[0] == "badajoz":
        via = [(k, -d) for k, d in reversed(via)]
        llamadas.reverse()
    if llamadas[-3:] != ["merida", "montijo", "badajoz"]:
        return None
    paso = [
        "045200130:0-6067",
        "045200145:0-4560",
        "045200145:4560-5483",
        "150260110:0-9027",
        "520-ME:0-415",
        "045200147:9497-12059",
        "045200148:0-610",
        "045200148:610-1208",
        "520-MO:0-432",
        "150260120:1992-2802",
        "150260130:0-16034",
        "045200157:16052-17177",
        "045200160:0-15710",
    ]
    n = len(paso)
    if via[-n:] != [(k, 1) for k in paso] or any(k in paso[1:] for k, _ in via[:-n]):
        return None
    # Desde Cáceres se baja a Mérida y se vuelve a Aljucén por la misma vía.
    # Desde Ciudad Real se pasa una sola vez, sin entrar en el ramal de Granja.
    if via[:-n][-2:] == [("055100005:0-1487", 1), (paso[0], -1)]:
        if (
            granja not in segments
            or llamadas[-4:-3] != ["caceres"]
            or any(k.startswith(("055100005:", "045200130:")) for k, _ in via[: -n - 2])
        ):
            return None
        return segments - {directa, variante}
    if (
        via[:-n][-1:] == [("045200120:3213-31332", 1)]
        and llamadas[-4:-3] == ["guarena"]
        and not any(k.startswith(("055100005:", "045200130:")) for k, _ in via[:-n])
    ):
        return segments - {directa, variante, granja}
    return None


def enlace_de_la_isla(segments, stops, parts, directa):
    """Desde Mérida, los trenes que no paran en Montijo pasan de la 520 a la 026 en La Isla.

    La celda de la junta alcanza la vía directa desde Granja, que no recorren.
    """
    paso = [
        ("055100005:0-1487", 1),
        ("045200130:0-6067", -1),
        ("045200130:0-6067", 1),
        ("045200145:0-4560", 1),
        ("045200145:4560-5483", 1),
        ("150260110:0-9027", 1),
        ("150260110:9027-10889", 1),
        ("150260120:0-1992", 1),
        ("150260120:1992-2802", 1),
    ]
    via, llamadas = [(k, d) for k, d in parts], list(stops or ())
    if llamadas and llamadas[0] == "badajoz":
        via = [(k, -d) for k, d in reversed(via)]
        llamadas.reverse()
    if directa not in segments or llamadas[-3:] != ["caceres", "merida", "badajoz"]:
        return segments
    if not any(via[i : i + len(paso)] == paso for i in range(len(via))):
        return segments
    enlaces = {
        "ramal-merida:bif-granja-las-encinas:aljucen",
        "ramal-merida:aljucen:merida",
        "enlace-aljucen-la-garrovilla:aljucen:bif-la-isla",
        "enlace-bif-la-isla:bif-la-isla:bif-la-isla-026",
        "lav-plasencia-badajoz:bif-la-isla-026:bif-montijo-este-026",
        "lav-plasencia-badajoz:bif-montijo-este-026:bif-montijo-oeste-026",
    }
    return segments - {directa} if enlaces <= segments else None


def expected_reversal(segments, stops, parts):
    """Retrocesos por un ramal que constan antes de consultar la importación.

    Solo se admiten si el inventario exige salir por el mismo tramo y cada
    cambio de sentido en el árbol del visor coincide con una parada comercial.
    """
    turns = sum(a == b and f == -g for (a, f), (b, g) in zip(parts[:-1], parts[1:], strict=True))
    if (
        not turns
        or not segments
        or not stops
        or not all(stops)
        or any(a == b for a, b in zip(stops, stops[1:], strict=False))
    ):
        return None
    graph = nx.Graph()
    for key in segments:
        _, a, b = key.split(":")
        if graph.has_edge(a, b):
            return None
        graph.add_edge(a, b, key=key)
    if not nx.is_tree(graph) or any(stop not in graph for stop in stops):
        return None
    walk = [stops[0]]
    for target in stops[1:]:
        walk.extend(nx.shortest_path(graph, walk[-1], target)[1:])
    changes = [b for a, b, c in zip(walk[:-2], walk[1:-1], walk[2:], strict=True) if a == c]
    if len(changes) != turns or not set(changes) <= set(stops):
        return None
    expected = []
    for a, b in zip(walk[:-1], walk[1:], strict=True):
        key = graph[a][b]["key"]
        expected.append((key, key.split(":")[1] == a))
    return tuple(walk), expected


def with_reversal(item, proof):
    """Cada sentido debe tener un paso y respetar el orden de las dos pasadas."""
    nodes, expected = proof
    actual = item["pasos"] or []
    if any(d is None or k == "indeterminado" for _, d, k in actual):
        return item | {"nodos": ()}
    by_segment = defaultdict(list)
    for key, direction, _ in actual:
        by_segment[key].append(direction)
    wanted = defaultdict(list)
    for key, direction in expected:
        wanted[key].append(direction)
    return item | {"nodos": nodes if by_segment == wanted else ()}


def declared(coverage):
    editions = {}
    for e in coverage["datasets"] + coverage.get("unavailable_datasets", []):
        previous = editions.get(e["source_id"])
        if previous is None or (e["retrieved_on"], e["id"]) > (
            previous["retrieved_on"],
            previous["id"],
        ):
            editions[e["source_id"]] = e
    result = {entry["id"]: entry["sha256"] for entry in editions.values()}
    renfe = editions.get("renfe-gtfs-av-ld-md")
    if renfe and renfe["retrieved_on"] > "2026-12-16":
        # El visor solo lista la última edición. Para reconocer la anterior
        # se exige la huella del original registrada independientemente.
        records = json.loads((ROOT / "fuentes.json").read_text())
        if (
            records["renfe"]["sha256"] != renfe["sha256"]
            or renfe["valid_from"] != records["renfe"]["desde"]
        ):
            raise ValueError("Revisar la vigencia de la edición de Renfe")
        for label, record in records.items():
            if label.startswith("renfe-") and len(label) == 14 and label[-8:].isdigit():
                edition_date = date.fromisoformat(label[-8:]).isoformat()
                if edition_date >= renfe["retrieved_on"]:
                    raise ValueError(f"Fecha de relevo incorrecta en {label}")
                result[f"renfe-gtfs-av-ld-md-{edition_date}"] = record["sha256"]
    ets = editions.get("euskotren-e1-gtfs")
    if ets and ets["retrieved_on"] > "2026-12-21":
        refs = json.loads((ROOT / "fuentes.json").read_text())
        if (
            ets["id"] != "euskotren-e1-gtfs-2026-12-24"
            or ets["valid_from"] != refs["euskotren"]["desde"]
            or ets["sha256"] != refs["euskotren"]["sha256"]
        ):
            raise ValueError("Revisar la vigencia de Euskotren")
        # La primera descarga conserva la clave del 20, pero el extracto es el ampliado.
        result["euskotren-e1-gtfs-2026-12-20"] = refs["euskotren-20261221"]["sha256"]
        result["euskotren-e1-gtfs-2026-12-22"] = refs["euskotren-20261222"]["sha256"]
        result["euskotren-e1-gtfs-2026-12-23"] = refs["euskotren-20261223"]["sha256"]
    ouigo = editions.get("ouigo-gtfs-nap")
    if ouigo and ouigo["retrieved_on"] > "2026-11-12":
        # La edición histórica no llega al comienzo de la nueva.
        refs = json.loads((ROOT / "fuentes.json").read_text())
        if (
            ouigo["id"] != "ouigo-gtfs-nap-2026-12-22"
            or ouigo["retrieved_on"] != refs["ouigo"]["consulta"]
            or ouigo["valid_from"] != refs["ouigo"]["desde"]
            or ouigo["sha256"] != refs["ouigo"]["sha256"]
        ):
            raise ValueError("Revisar el relevo de Ouigo")
        result["ouigo-gtfs-nap-2026-11-12"] = refs["ouigo-20261112"]["sha256"]
    cp = editions.get("cp-raiano")
    if cp and cp["retrieved_on"] > "2026-12-16":
        # El GTFS portugués no trae Badajoz. Las huellas identifican los extractos
        # hechos con el cuadro español. No confundirlos con el ZIP de partida.
        refs = json.loads((ROOT / "fuentes.json").read_text())
        current = refs["cp"]["consulta"][:10]
        if (
            cp["retrieved_on"] != current
            or cp["valid_from"] != current
            or cp["id"] != f"cp-raiano-{current}"
            or cp["sha256"] != refs["cp"]["selección"]
        ):
            raise ValueError("Revisar el relevo de CP en Badajoz")
        for key, entry in refs.items():
            if key.startswith("cp-") and len(key) == 11 and key[-8:].isdigit():
                day = date.fromisoformat(key[-8:]).isoformat()
                if day >= current:
                    raise ValueError("Fecha de relevo incorrecta para CP")
                result[f"cp-raiano-{day}"] = entry["selección"]
    sncf = editions.get("sncf-horarios-abiertos")
    if sncf and sncf["retrieved_on"] > "2026-12-16":
        # Los dos recortes de cada original de SNCF son independientes.
        # Se exige el mismo original, aunque difieran los ZIP derivados.
        records = json.loads((ROOT / "fuentes.json").read_text())
        copies = json.loads((ROOT / "ediciones_visor_sncf.json").read_text())
        # La edición consultada el 22 ya incluye el día 21. El identificador
        # lleva la fecha de consulta. La vigencia determina el relevo.
        current = records["sncf"]["consulta"][:10]
        if (
            sncf["valid_from"] != records["sncf"]["desde"]
            or sncf["retrieved_on"] != current
            or copies[current]["extracto_visor"] != sncf["sha256"]
            or sncf["id"] != f"sncf-horarios-abiertos-{current}"
        ):
            raise ValueError("Revisar la vigencia de la edición de SNCF")
        editions_by_day = {
            date.fromisoformat(label[-8:]).isoformat(): record
            for label, record in records.items()
            if label.startswith("sncf-") and len(label) == 13 and label[-8:].isdigit()
        }
        if any(day >= current for day in editions_by_day):
            raise ValueError("Fecha de relevo incorrecta para SNCF")
        editions_by_day[current] = records["sncf"]
        if set(copies) != set(editions_by_day):
            raise ValueError("Revisar la lista de originales de SNCF")
        for day, record in editions_by_day.items():
            if copies[day].get("desde", day) != record.get("desde", day):
                raise ValueError("Fecha de efecto incorrecta para SNCF")
            if copies[day]["original"] != record["original_sha256"]:
                raise ValueError("El visor y el inventario parten de distintos originales de SNCF")
            result[f"sncf-horarios-abiertos-{day}"] = copies[day]["extracto_visor"]
    return result


def load_services(path, latest):
    by_key = defaultdict(list)
    ids = set()
    source_days = {}
    editions = {}
    issues = Counter()
    shared = {"renfe-gtfs-av-ld-md": "renfe", "sncf-horarios-abiertos": "sncf", "cp-raiano": "cp"}
    windows = {}
    for family in shared:
        days = sorted(e.removeprefix(family + "-") for e in latest if e.startswith(family + "-"))
        if len(days) < 2:
            continue
        starts = days
        if family == "sncf-horarios-abiertos":
            copies = json.loads((ROOT / "ediciones_visor_sncf.json").read_text())
            starts = [copies.get(day, {}).get("desde", day) for day in days]
            if starts != sorted(set(starts)):
                raise ValueError("Vigencias de SNCF desordenadas o repetidas")
        for i, day in enumerate(days):
            # Se incluye todo el histórico de la primera edición. El día de
            # un relevo ya pertenece por completo al fichero nuevo.
            windows[family + "-" + day] = (
                family,
                starts[i] if i else None,
                starts[i + 1] if i + 1 < len(starts) else None,
            )
    if "euskotren-e1-gtfs-2026-12-24" in latest:
        shared["euskotren-e1-gtfs"] = "euskotren"
        windows["euskotren-e1-gtfs-2026-12-20"] = ("euskotren-e1-gtfs", None, "2026-12-22")
        windows["euskotren-e1-gtfs-2026-12-22"] = ("euskotren-e1-gtfs", "2026-12-22", "2026-12-23")
        windows["euskotren-e1-gtfs-2026-12-23"] = ("euskotren-e1-gtfs", "2026-12-23", "2026-12-24")
        windows["euskotren-e1-gtfs-2026-12-24"] = ("euskotren-e1-gtfs", "2026-12-24", None)
    if "ouigo-gtfs-nap-2026-12-22" in latest:
        # Intervalos disjuntos. El histórico no se extiende hasta el relevo.
        shared["ouigo-gtfs-nap"] = "ouigo"
        windows["ouigo-gtfs-nap-2026-11-12"] = ("ouigo-gtfs-nap", None, "2026-12-13")
        windows["ouigo-gtfs-nap-2026-12-22"] = ("ouigo-gtfs-nap", "2026-12-15", None)
    for line in path.read_text().splitlines():
        obj = json.loads(line)
        operator = obj["operador"]
        number = obj["número"]
        edition = obj["edición"]
        editions[edition] = obj["sha256"]
        if latest.get(edition) != obj["sha256"]:
            raise ValueError(f"Fichero ajeno a la versión que se coteja {edition}")
        key = (edition, obj["viaje"])
        if key in ids or not obj["días"] or not obj["paradas"]:
            raise ValueError(f"Viaje repetido o incompleto {key}")
        ids.add(key)
        if len(set(obj["días"])) != len(obj["días"]):
            raise ValueError(f"Fechas duplicadas en {key}")
        whole = obj.get("días_originales")
        if whole is not None:
            if len(set(whole)) != len(whole) or not set(obj["días"]) <= set(whole):
                raise ValueError(f"Calendario original incoherente {key}")
        if edition in windows:
            family, start, end = windows[edition]
            if obj.get("fuente") != family or operator != shared[family]:
                raise ValueError(f"Fuente errónea en el relevo {key}")
            if end and not whole:
                raise ValueError(f"Falta el calendario original {key}")
            if start and min(obj["días"]) < start:
                raise ValueError(f"Edición anticipada {key}")
            if whole is not None:
                expected = [d for d in whole if (not start or d >= start) and (not end or d < end)]
                if expected != obj["días"]:
                    raise ValueError(f"Fechas mal asignadas al relevo {key}")
        if operator == "euskotren":
            from recorte_e1 import DIRECTO, PARADAS

            producto = "FCC" if obj["viaje"] == DIRECTO else "E1"
            if producto == "FCC" and (
                obj["días"] != ["2027-01-02"]
                or [p[0] for p in obj["paradas"]] != PARADAS
                or obj["paradas"][0][2] != 64320
            ):
                raise ValueError("Revisar el directo de Matiko a Hendaia")
            departure = obj["paradas"][0][2]
            hour, minute = divmod(departure // 60, 60)
            if (
                number != f"{producto} de las {hour:02}:{minute:02}"
                or departure % 60
                or obj["producto"] != "Regional"
                or not all(p[0].startswith("ETS-") for p in obj["paradas"])
            ):
                raise ValueError(f"Salida ajena a la E1 o mal identificada {key}")
            number = obj["viaje"]
        if operator == "fgc":
            # La RL2 publica un identificador técnico, no un número de tren.
            # El visor rotula por salida. El cotejo exige los dos identificadores.
            departure = obj["paradas"][0][2]
            hour, minute = divmod(departure // 60, 60)
            if (
                number != f"RL2 de las {hour:02}:{minute:02}"
                or departure % 60
                or obj["producto"] != "Regional"
                or {obj["paradas"][0][0], obj["paradas"][-1][0]} != {"FGC-PS", "78400"}
            ):
                raise ValueError(f"Salida ajena a la RL2 o mal identificada {key}")
            number = obj["viaje"]
        calls = public_calls(obj["paradas"])
        sequence = [c[0] for c in calls]
        obj["paradas_comerciales"] = sequence
        obj["firma"] = time_fingerprint(calls)
        obj["nodos"] = canonical_path(obj["pasos"] or [])
        if obj["producto"].upper() in FORBIDDEN or (
            operator == "renfe"
            and (
                commuter(number, sequence)
                or oferta_rl3_1917(
                    number, sequence, (c[2] if i < 8 else c[1] for i, c in enumerate(calls))
                )
            )
        ):
            issues["servicio de Cercanías importado", operator, number, obj["viaje"]] += len(
                obj["días"]
            )
        missing = obj["sin_paso"] or {}
        if set(missing) - set(obj["días"]):
            raise ValueError(f"Itinerario fuera del calendario {key}")
        variants = {}
        for day in obj["días"]:
            source = obj.get("fuente")
            if source and source_days.setdefault((source, day), edition) != edition:
                raise ValueError(f"Dos ediciones activas de {source} el {day}")
            if (link := missing.get(day)) is not None:
                if link not in variants:
                    valid = [p for p in (obj["pasos"] or []) if p[0].split(":")[0] != link]
                    variants[link] = obj | {"pasos": valid, "nodos": canonical_path(valid)}
                by_key[operator, number, day].append(variants[link])
            else:
                by_key[operator, number, day].append(obj)
    if editions != latest:
        raise ValueError(f"Falta una edición de la cobertura {sorted(set(latest) - set(editions))}")
    return by_key, issues


VIA_POR_CONFIRMAR = "horario por comprobar en producción, vía por confirmar"

# Parejas de vías de la 130 que el visor dibuja por separado. La de los trenes de larga
# distancia está en vias_habituales. La de los regionales en Villallana sigue sin observar.
VIAS_ASTURIAS = tuple(
    map(
        frozenset,
        (
            (
                "leon-oviedo-gijon:desvio-villallana:ujo-sur",
                "villallana-ujo:desvio-villallana:ujo-sur",
            ),
            (
                "leon-oviedo-gijon:padrun-sur:padrun-norte",
                "variante-olloniego:padrun-sur:padrun-norte",
            ),
        ),
    )
)


def solo_cambia_la_via(item, segments, errors):
    """El tren, el día, las paradas y las horas coinciden. Difiere una de las dos vías."""
    if errors != {"tramos"} or not segments:
        return False
    publicados = {x[0] for x in item["pasos"] or []}
    cambio = publicados ^ segments
    parejas = [v for v in VIAS_ASTURIAS if v & cambio]
    return (
        bool(parejas)
        and cambio == frozenset().union(*parejas)
        and all(len(v & publicados) == len(v & segments) == 1 for v in parejas)
    )


def check_run(item, seq, stops, signatures, segments):
    problems = set()
    if item["paradas_comerciales"] != seq:
        problems.add("paradas")
    if len(signatures) != 1:
        problems.add("horas ausentes o en conflicto")
    elif item["firma"] not in signatures:
        problems.add("horas o permisos")
    if segments is None or set(x[0] for x in item["pasos"] or []) != segments:
        problems.add("tramos")
    if not item["nodos"]:
        problems.add("pasos discontinuos o sin sentido")
    elif not all(stops) or not ordered(stops, item["nodos"]):
        problems.add("paradas sin paso asignado")
    elif stops[0] != item["nodos"][0] or stops[-1] != item["nodos"][-1]:
        problems.add("pasos fuera de los extremos")
    if item["resolución"] != "completa":
        problems.add("resolución parcial")
    return problems


def movements(pattern, trace, station_ids):
    expected = {}
    physical = json.loads(trace.get("movimientos") or "[]")
    for move, refs in zip(pattern.get("movimientos", []), physical, strict=True):
        stops = [station_ids.get(s, "") for s in move["secuencia"]]
        legs = station_path(refs, stops)
        for day in expand(move["fechas"]):
            key = move["tren"], day
            if key in expected:
                raise ValueError(f"Varias trazas técnicas para {key}")
            expected[key] = move["huella"], stops, legs
    return expected


def check_movement(item, movement, seq, stops, fingerprints, segments):
    """Comprueba la parte comercial y el movimiento íntegro, cada uno con sus extremos."""
    full_signature, full_stops, full_segments = movement
    problems = check_run(item, seq, full_stops, fingerprints, full_segments)
    raw = [(ALIASES.get(c, c), a, d, b, e) for c, a, d, b, e in item["paradas"]]
    if time_fingerprint(raw) != full_signature:
        problems.add("movimiento técnico distinto")
    if not full_segments or not segments or station_path(full_segments, stops) != segments:
        problems.add("trayecto comercial distinto")
    return problems


def checked_mino_train(pattern, days, segments):
    """Comprueba la parte ferroviaria del plan de Vigo, sin acreditar el autobús.

    Se aplica después del control por día de horas, permisos, paradas y pasos.
    El aviso de Renfe empieza el 7 de abril. Los calendarios cotejados hasta
    el 24 de enero terminan o empiezan en Guillarei. Si cambian las fechas,
    el extremo o el plan, el patrón queda de nuevo para revisión.
    """
    if (
        pattern["observaciones"]
        != ["autobús Vigo–Guillarei, solo se cuenta el tren desde Guillarei"]
        or pattern["operador"] != "renfe"
        or pattern["ámbito"] != "MD"
        or pattern.get("servicios") != ["Regional"]
        or len(pattern["calendario"]) != 1
        or not segments
        or not days
    ):
        return False
    terminals = {
        "12607": ("20200", "22200"),
        "12608": ("22200", "20200"),
        "12614": ("22200", "20200"),
        "12623": ("22100", "22200"),
    }
    stops = pattern["paradas"]
    if not stops or (stops[0], stops[-1]) != terminals.get(next(iter(pattern["calendario"]))):
        return False
    plan = read_tsv(ROOT / "criterios" / "suspensiones.tsv", "tramo")["22308 22200"]
    return (
        plan["referencia"] == "miño"
        and plan["operador"] == "renfe"
        and plan["inicio"] <= min(days) <= max(days) <= "2027-01-24"
        and "22100" in stops
        and set(stops).isdisjoint({"22308", "22300", "22201", "22202", "22203", "22401", "22402"})
        and "ourense-vigo-guixar:caldelas:guillarei" in segments
        and "ourense-vigo-guixar:ourense:barbantes" in segments
        and all(
            not s.startswith(("enlace-guillarei:", "guillarei-tui:"))
            and not {"aguja-guillarei-norte", "redondela", "vigo-guixar"}.intersection(s.split(":"))
            for s in segments
        )
    )


def checked_leon_train(pattern, days, segments):
    """La lanzadera de León termina en La Asunción. Solo se acredita el tren.

    Se llama tras comparar por día el recorrido, las paradas, el horario y los
    permisos de subida y bajada. Un cambio del plan obliga a revisar el caso.
    """
    if (
        pattern["observaciones"] != ["acceso de León sin tren hasta La Asunción"]
        or pattern["operador"] != "renfe"
        or pattern["ámbito"] != "MD"
        or pattern.get("servicios") != ["Regional"]
        or len(pattern["calendario"]) != 1
        or not segments
        or days != expand("2026-12-15/2027-01-24")
    ):
        return False
    numero = next(iter(pattern["calendario"]))
    if numero not in {"71876", "71891"}:
        return False
    # Orden de la oferta de Bilbao a La Asunción. A la vuelta se omiten
    # tres paradas en la 790 y seis desde Aranguren en la 780.
    paradas = (
        "05451 13206 05455 05457 05459 05460 05461 05463 05465 05467 05469 05470 05471 "
        "05473 05474 05475 05477 05479 05481 05483 05721 05722 05724 05727 05730 05731 "
        "05732 05733 05734 05735 05736 05737 05738 05739 05740 05741 05742 05743 05744 "
        "14200 05747 05748 05749 05750 05751 05752 05753 05754 05756 05757 05758 05799 "
        "05759 05755 05760 05790 05761 05763 05766 05767 05770 05776 05803"
    ).split()
    if numero == "71891":
        omitidas = {"05459", "05460", "05465", "05469", "05470", "05471", "05477", "05479", "05481"}
        paradas = [p for p in reversed(paradas) if p not in omitidas]
    if pattern["paradas"] != paradas:
        return False
    fuentes = json.loads((ROOT / "fuentes.json").read_bytes())
    plano = fuentes.get("renfe-lanzadera-asuncion", {})
    return (
        plano.get("sha256") == "2a5230fdfe3a6efec1eec02ce8779195a2c1198e653280de9bbbc1f338832ab3"
        and Counter(s.split(":")[0] for s in segments)
        == {"asuncion-aranguren": 50, "santander-bilbao-concordia": 13}
        and {
            "asuncion-aranguren:la-asuncion-universidad:san-feliz",
            "asuncion-aranguren:aranguren-apeadero:aranguren",
            "santander-bilbao-concordia:aranguren:guenes",
            "santander-bilbao-concordia:ametzola:bilbao-la-concordia",
        }
        <= segments
    )


def checked_irun_train(pattern, days, segments):
    """El plan de septiembre y los horarios desde el 16 de diciembre son periodos distintos."""
    ventana = "2026-12-16/2027-01-24"
    if (
        pattern["observaciones"] != ["contrastar el extremo de Irún con el aviso de septiembre"]
        or pattern["operador"] != "renfe"
        or pattern["ámbito"] != "AV"
        or pattern["servicios"] != ["Intercity"]
        or days != expand(ventana)
        or not segments
    ):
        return False

    seq = "71801 04104 78400 04040 81202 81200 80108 80100 11300 11400 11511 11600".split()
    if pattern["calendario"] == {"00530": ventana}:
        sentido = 1
    elif pattern["calendario"] == {"00533": ventana}:
        sentido = -1
    else:
        return False
    if pattern["paradas"] != seq[::sentido]:
        return False
    # El calendario y los pasos se han comprobado por fecha antes de llegar aquí.
    parte = [(s, d * sentido) for s, d in pattern["tramos"][::sentido]]
    if parte[-4:] != [
        ("011000425:0-6297", 1),
        ("011000430:0-5446", 1),
        ("011000430:5446-7092", 1),
        ("011000440:0-9780", 1),
    ]:
        return False
    if (
        Counter(s.split(":")[0] for s in segments)
        != {
            "vitoria-irun": 15,
            "lav-madrid-barcelona": 13,
            "zaragoza-castejon-logrono": 11,
            "castejon-pamplona": 5,
            "pamplona-altsasu": 5,
            "enlace-cambiador-zaragoza": 2,
        }
        or not {
            "vitoria-irun:san-sebastian-donostia:pasaia",
            "vitoria-irun:pasaia:lezo-renteria",
            "vitoria-irun:lezo-renteria:irun",
        }
        <= segments
    ):
        return False
    return irun.contraste_vigente()


def checked_zafra_train(pattern, days, proof):
    """El plan de Madrid no corta el paso de los regionales de Cáceres y Plasencia.

    Se aplica una vez cotejados horas, permisos, paradas y pasos en cada fecha.
    La 516 acaba aquí en 40100. La inversión del viaje es la de Plasencia.
    """
    ventana = "2026-12-15/2027-01-24"
    if (
        pattern["observaciones"] != ["carretera entre Zafra y Sevilla"]
        or pattern["operador"] != "renfe"
        or pattern["ámbito"] != "MD"
        or pattern["servicios"] != ["Regional"]
        or days != expand(ventana)
        or not proof
    ):
        return False

    codes = "18000 35001 35005 35105 35200 35203 35206 30000 30002 35400 37500 40002 40004 40005 40006 40008 40100".split()
    if pattern["calendario"] == {"17902": ventana}:
        direction = 1
    elif pattern["calendario"] == {"17907": ventana}:
        direction = -1
    else:
        return False
    if pattern["paradas"] != codes[::direction]:
        return False

    tramo = "045160010:"
    limites = (0, 6462, 29570, 43734, 56781, 63880, 65190)
    via = [tramo + f"{a}-{b}" for a, b in zip(limites[:-1], limites[1:], strict=True)]
    recorrido = [(s, sentido * direction) for s, sentido in pattern["tramos"][::direction]]
    if recorrido[-6:] != [(s, 1) for s in via] or any(
        s.startswith("04516") for s, _ in recorrido[:-6]
    ):
        return False

    nodos, pasos = proof
    final = "merida fin-catenaria-merida calamonte almendralejo villafranca-de-los-barros los-santos-de-maimona zafra-feria zafra".split()
    if list(nodos[::direction][-len(final) :]) != final:
        return False
    ramal = "lav-plasencia-badajoz:plasencia:bif-san-esteban"
    if (
        len(pasos) != 32
        or len({s for s, _ in pasos}) != 31
        or [crece for s, crece in pasos if s == ramal] != [False, True]
    ):
        return False
    aviso = json.loads((ROOT / "fuentes.json").read_bytes()).get("zafra", {})
    return aviso.get("sha256") == "c0690241f2d4ad9c3934219eda8da5fe53bb2e4f9f5e72bc7faccd5396ade24b"


def checked_sol_train(pattern, days, segments):
    """El plan prolongó por carretera dos regionales los días 15 y 16.

    Solo después de comprobar las horas, permisos, paradas y pasos de cada día.
    Se exige la misma parte en tren antes y después de terminar el plan.
    """
    ventana = "2026-12-15/2027-01-24"
    if (
        pattern["observaciones"] != ["sin tren Ciudad Real–Puertollano en el plan de refuerzo"]
        or pattern["operador"] != "renfe"
        or pattern["ámbito"] != "MD"
        or pattern.get("servicios") != ["Regional"]
        or len(pattern["calendario"]) != 1
        or days != expand(ventana)
        or not segments
    ):
        return False
    numero, periodo = next(iter(pattern["calendario"].items()))
    paradas = {
        "17041": "37200 94004 94002 50100 50002 60400 60301 60300 60203 60200 18000 17000",
        "18170": "17000 18000 60200 60300 60400 50002 50100 94002 94004 37200",
    }
    if periodo != ventana or numero not in paradas or pattern["paradas"] != paradas[numero].split():
        return False
    if len(pattern["huellas"]) != 2 or {
        (fuente, num, intervalo) for fuente, num, _, intervalo in pattern["huellas"]
    } != {
        ("renfe", numero, "2026-12-15/2026-12-16"),
        ("renfe", numero, "2026-12-17/2027-01-24"),
    }:
        return False
    fuentes = json.loads((ROOT / "fuentes.json").read_bytes())
    if (
        fuentes["refuerzo"]["sha256"]
        != "ff58d7e57b048e75d79a14e34a04953a3f6d333b7fadceebf4eb4180b3a82c80"
    ):
        return False
    # Los dos túneles pasan por Nuevos Ministerios. Solo la 300 vale para estos trenes.
    lineas = {
        "enlace-tunel-sol": "madrid-puerta-de-atocha paso-nuevos-ministerios-sol madrid-chamartin",
        "convencional-madrid-alcazar-cordoba": (
            "madrid-puerta-de-atocha bif-planetario aranjuez castillejo-anover villasequilla "
            "tembleque el-romeral villacanas quero alcazar-de-san-juan cinco-casas manzanares"
        ),
        "manzanares-ciudad-real": "manzanares daimiel almagro ciudad-real",
    }
    previstos = set()
    for linea, ruta in lineas.items():
        nodos = ruta.split()
        previstos.update(f"{linea}:{a}:{b}" for a, b in zip(nodos[:-1], nodos[1:], strict=True))
    return segments == previstos


def aviso_portbou(coverage, hoy=None):
    from horarios import SNCF_22

    if hoy and hoy > "2026-12-23":
        return {}
    if any(
        d.get("source_id") == "sncf-horarios-abiertos" and d.get("sha256") == SNCF_22
        for d in coverage["datasets"]
    ):
        return {
            "sncf:portbou": "El 23 de diciembre falta confirmar el horario de los TER de Portbou tras la anulación del 86983."
        }
    return {}


def avisos_e1(coverage):
    """El extracto reproduce la copia pública, también donde la copia está incompleta."""
    data = [d for d in coverage["datasets"] if d.get("source_id") == "euskotren-e1-gtfs"]
    if not data:
        return {}
    (ficha,) = data
    # La edición del 24 cubre todos los días y sus trenes llevan ya la parada de Arroa.
    if ficha["sha256"] == json.loads((ROOT / "recorte-euskotren.json").read_text())["extracto"]:
        if ficha.get("calendar_limits"):
            raise ValueError("Revisar las fechas sin horario de Euskotren")
        return {}
    oficial = json.loads((ROOT / "fuentes.json").read_text())["euskotren-20261223"]["sha256"]
    anterior = json.loads((ROOT / "fuentes.json").read_text())["euskotren-20261222"]["sha256"]
    inicial = json.loads((ROOT / "recorte-ets.json").read_text())["extracto"]
    if ficha["sha256"] not in {inicial, anterior, oficial}:
        raise ValueError("Volver a contrastar el extracto de Euskotren")
    sin_datos = [
        (r["start"], r["end"])
        for r in ficha.get("calendar_limits", [])
        if r["kind"] == "unavailable"
    ]
    periodos = [(4, 8), (11, 15), (18, 22)]
    aviso = ""
    if ficha["sha256"] != inicial:
        periodos.append((25, 29))
    if ficha["sha256"] == oficial:
        periodos[0] = (8, 8)
        aviso = " Falta confirmar el servicio del festivo del 6 de enero."
    if sin_datos != [(f"2027-01-{a:02}", f"2027-01-{b:02}") for a, b in periodos]:
        raise ValueError("Revisar las fechas sin horario de Euskotren")
    total = sum(b - a + 1 for a, b in periodos)
    return {
        "euskotren": f"{total} días sin horario de enero de 2027.{aviso} Revisar también la parada de Arroa en sentido Bilbao."
    }


def reconcile(patterns, imported, network, station_ids, asof, parciales=None, hoy=None):
    """Con «hoy», los días ya pasados se anotan y no condicionan el estado del recorrido."""
    expected = defaultdict(set)
    collisions = Counter()
    results = []
    variants = []
    for key, p in patterns.items():
        trace = network[key]
        extra = movements(p, trace, station_ids)
        problems = Counter()
        pasados = Counter()
        stops = [station_ids.get(s, "") for s in p["paradas"]]
        keys = set(trace["tramos_oniel"].split())
        keys = enlaces_del_cim(keys, stops, p.get("tramos", []))
        keys = enlace_de_gobantes(keys, stops, p.get("tramos", []))
        keys = enlaces_de_montijo(keys, stops, p.get("tramos", []))
        proof = expected_reversal(keys, stops, p.get("tramos", []))
        segments = {segment for segment, _ in proof[1]} if proof else station_path(keys, stops)
        matches = 0
        otra_via = 0
        count = 0
        dates = set()
        fingerprints = defaultdict(set)
        for _source, num, signature, intervals in p["huellas"]:
            for day in expand(intervals):
                fingerprints[num, day].add(signature)
        runs = defaultdict(set)
        for number, period in p["calendario"].items():
            for day in sorted(expand(period)):
                count += 1
                dates.add(day)
                k = (p["operador"], number, day)
                expected[k].add(key)
                items = imported.get(k, ())
                faltas = pasados if hoy and day < hoy else problems
                if len(items) != 1:
                    faltas["varias ofertas" if items else "sin viaje"] += 1
                    continue
                item = with_reversal(items[0], proof) if proof else items[0]
                if (number, day) in extra:
                    errors = check_movement(
                        item,
                        extra.pop((number, day)),
                        p["paradas"],
                        stops,
                        fingerprints[number, day],
                        segments,
                    )
                else:
                    errors = check_run(
                        item, p["paradas"], stops, fingerprints[number, day], segments
                    )
                    if solo_cambia_la_via(item, segments, errors):
                        errors = set()
                        otra_via += 1
                faltas.update(errors)
                if not errors:
                    runs[item["viaje"], number, item["edición"]].add(day)
                    matches += 1
        status = "pendiente de comprobar en producción"
        if not dates or max(dates) < asof:
            status = "anterior al corte"
        elif p["ámbito"] not in {"AV", "MD", "AV+MD"}:
            status = "ámbito por contrastar"
        elif trace["estado"] != "pendiente de revisión":
            status = "geografía pendiente"
        elif problems or (matches != count and not pasados):
            status = "discrepancias"
        elif (
            parciales
            and "sncf:portbou" in parciales
            and p["operador"] == "sncf"
            and "SNCF-portbou" in p["paradas"]
        ):
            status = "horario parcial"
            problems[parciales["sncf:portbou"]] += 1
        elif parciales and p["operador"] in parciales:
            status = "horario parcial"
            problems[parciales[p["operador"]]] += 1
        elif p["observaciones"] and not (
            checked_mino_train(p, dates, segments)
            or checked_leon_train(p, dates, segments)
            or checked_sol_train(p, dates, segments)
            or checked_zafra_train(p, dates, proof)
            or checked_irun_train(p, dates, segments)
        ):
            status = "revisar incidencias"
        elif matches:
            if otra_via:
                status = VIA_POR_CONFIRMAR
                problems["pasos con la vía estimada"] = otra_via
            for (service, number, _edition), days in runs.items():
                variants.append((key, p["operador"], number, service, sorted(days)))
        problems.update({f"{e}, antes de hoy": n for e, n in pasados.items()})
        results.append(
            (
                key,
                p["ámbito"],
                count,
                matches,
                status,
                " / ".join(f"{e} ({n})" for e, n in sorted(problems.items())),
            )
        )
    for k, items in imported.items():
        op, number, _ = k
        if k not in expected:
            for item in items:
                collisions["sin patrón esperado", op, number, item["viaje"]] += 1
        if len(items) > 1:
            collisions[
                "varios viajes para un número y día",
                op,
                number,
                " ".join(sorted(x["viaje"] for x in items)),
            ] += 1
        if len(expected[k]) > 1:
            collisions[
                "varios patrones de referencia", op, number, " ".join(sorted(expected[k]))
            ] += 1
    return results, collisions, variants


def compare_import(source, data, publication, coverage, out, hoy=None):
    ficha = json.loads(coverage.read_text())
    known = declared(ficha)
    actual, issues = load_services(source, known)
    patterns = json.loads((data / "patrones.json").read_text())
    routes = read_tsv(publication / "recorridos.tsv", "patrón")
    summary = json.loads((publication / "resumen.json").read_text())
    nodes = read_tsv(publication / "estaciones.tsv", "código")
    if set(patterns) != set(routes):
        raise ValueError("Volver a cotejar el mapa con los mismos patrones")
    mapping = {
        k: v["identificadores_oniel"]
        for k, v in nodes.items()
        if len(v["identificadores_oniel"].split()) == 1
    }
    matches, conflicts, checks = reconcile(
        patterns,
        actual,
        routes,
        mapping,
        summary["corte"],
        avisos_e1(ficha) | aviso_portbou(ficha, hoy),
        hoy,
    )
    conflicts.update(issues)
    table(out, "cotejo-local", "patrón ámbito trenes_día coincidencias estado alertas", matches)
    table(
        out,
        "excepciones-locales",
        "observación operador número viajes días",
        ((*k, v) for k, v in sorted(conflicts.items())),
    )
    dump(out, "candidatos", checks)
    summary = {
        "fase": "contraste con la importación aislada",
        "commit_del_mapa": summary["commit"],
        "sha256_importación": hashlib.sha256(source.read_bytes()).hexdigest(),
        "sha256_cobertura": hashlib.sha256(coverage.read_bytes()).hexdigest(),
        "sha256_inventario": hashlib.sha256((data / "patrones.json").read_bytes()).hexdigest(),
        "ediciones": known,
        "vigencia_desde": hoy,
        "patrones": dict(Counter(r[4] for r in matches)),
        "trenes_día": len(actual),
        "incidencias": dict(Counter(k[0] for k in conflicts)),
    }
    dump(out, "contraste-local", summary)
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--viajes", type=Path, required=True)
    parser.add_argument("--cobertura", type=Path, required=True)
    parser.add_argument("--mapa", type=Path, required=True)
    parser.add_argument("--inventario", type=Path, default=ROOT / "salida/esperado")
    parser.add_argument("--salida", type=Path, required=True)
    parser.add_argument("--hoy", help="AAAA-MM-DD. Los días anteriores no condicionan el estado")
    args = parser.parse_args()
    result = compare_import(
        args.viajes, args.inventario, args.mapa, args.cobertura, args.salida, args.hoy
    )
    print(json.dumps(result, ensure_ascii=False, indent=2))
    if result["incidencias"].get("servicio de Cercanías importado"):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
