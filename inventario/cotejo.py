"""Contraste de las referencias con la copia descargada de producción.

Ninguna de las entradas de Oniel se emplea para construir los ejes esperados.
"""

from __future__ import annotations

import hashlib
import itertools
import json
import re
import subprocess
from collections import defaultdict
from pathlib import Path

import numpy as np
import shapely
from shapely import LineString, Point, STRtree
from shapely.ops import substring

import altsasu
import anden_antequera
import clot
import eje_atlantico
import extremadura
import granada
import llamaquique as ast
import olmedo
import orihuela
import pinar
import principe_pio
import romanos
import sagunt
import salida_avila as avila
import travesia_madrid as madrid
from agujas import EXTREMOS, comunes_publicados
from albacete import ALACANT, BIFURCACION, CONVENCIONAL
from albacete import LINEAS as LINEAS_ALBACETE
from atocha import ESTE, SUR
from ejes import read_table
from guadarrama import LLEGADA, SALIDA, TUNEL, continuacion
from horarios import ROOT
from levante import CHAMARTIN, TORREJON
from levante import LINEA as LINEA_LEVANTE
from levante import TRAMOS as TRAMOS_LEVANTE
from red import TO_GRID, project
from torralba import HACIA_CASETAS, HACIA_MIRAFLORES, anden


def verify_release(path):
    archived = path.is_file()
    report = json.loads((path if archived else path / "acta.json").read_text())
    if (
        not re.fullmatch(r"[a-f0-9]{40}", report["commit"])
        or report["base"] != "https://oniel.vercel.app/data/"
    ):
        raise ValueError("Acta sin publicación identificable")
    manifest = {}
    for entry in report["ficheros"]:
        name = entry["ruta"]
        file = Path(name)
        if file.is_absolute() or ".." in file.parts or name in manifest:
            raise ValueError(f"Ruta de producción inválida o duplicada {name}")
        content = (
            subprocess.check_output(
                ["git", "show", f"{report['commit']}:frontend/public/data/{name}"], cwd=ROOT
            )
            if archived
            else (path / file).read_bytes()
        )
        if not entry["coincide"] or hashlib.sha256(content).hexdigest() != entry["sha256"]:
            raise ValueError(f"Fichero distinto al publicado {name}")
        manifest[name] = json.loads(content)
    ids = [line["id"] for line in manifest["index.json"]["lines"]]
    expected = {
        "coverage.json",
        "index.json",
        "alternatives.json",
        *(f"lines/{i}.json" for i in ids),
    }
    if not expected.issubset(manifest) or len(set(ids)) != len(ids):
        raise ValueError("Instantánea incompleta o con líneas repetidas")
    return report["commit"], manifest


def local_snapshot(data):
    """Prueba de una instantánea aún sin acta. Nunca le atribuye un SHA publicado."""

    def read(name):
        return json.loads((data / name).read_bytes())

    index = read("index.json")
    docs = {"index.json": index}
    for key in ["coverage.json", "alternatives.json"]:
        docs[key] = read(key)
    for line in index["lines"]:
        key = line["id"]
        if not re.fullmatch(r"[a-z0-9-]+", key) or f"lines/{key}.json" in docs:
            raise ValueError(f"Identificador repetido o inválido {key}")
        name = f"lines/{key}.json"
        docs[name] = read(name)
        if docs[name]["line"]["id"] != key:
            raise ValueError(f"Ficha ajena a la línea {key}")
    return docs


def matches(base=ROOT):
    result = {}
    for row in read_table("correspondencias", base):
        key = row["eje"]
        if key in result:
            raise ValueError(f"Correspondencia repetida de {key}")
        ids = row["línea_oniel"].split()
        if (
            not ids
            or len(ids) != len(set(ids))
            or any(not re.fullmatch(r"[a-z0-9-]+", line) for line in ids)
        ):
            raise ValueError(f"Referencia de línea vacía, repetida o inválida para el eje {key}")
        result[key] = ids
    return result


def segment_lines(data):
    segments = {s["seq"]: s for s in data["segments"]}
    if len(segments) != len(data["segments"]):
        raise ValueError("Secuencia de tramo duplicada")
    pieces = {}
    for f in data["segment_features"]["features"]:
        props = f["properties"]
        entry = segments[props["seq"]]
        key = entry["id"]
        if key in pieces or any(
            props[c] != entry[c] for c in ("from_node_id", "to_node_id", "line_id")
        ):
            raise ValueError(f"Tramo duplicado o con extremos inconsistentes {key}")
        pieces[key] = project(f)
    if len(pieces) != len(segments):
        raise ValueError(f"Falta la geometría de algún tramo de {data['line']['id']}")
    return pieces


def continuity(data):
    pieces = segment_lines(data)
    segments = sorted(data["segments"], key=lambda s: s["seq"])
    errors = []
    # Los extremos y la geometría vienen en el sentido del titular. Solo se
    # orientan para recorrer esta ficha. La firma de la arista no se modifica.
    nodes = {n["id"]: n for n in data["nodes"]}
    shared = set(data["line"].get("shared_segment_ids") or ())
    oriented = []
    for segment in segments:
        key = segment["id"]
        start, end = segment["from_node_id"], segment["to_node_id"]
        if start not in nodes or end not in nodes:
            errors.append(("extremo desconocido", key))
            continue
        a, b = nodes[start], nodes[end]
        before, after = sorted((a["seq"], b["seq"]))
        if before != segment["seq"] or after != before + 1:
            errors.append(("orden local", key))
        coords = pieces[key].coords
        if a["seq"] > b["seq"]:
            if key not in shared or segment["line_id"] == data["line"]["id"]:
                errors.append(("sentido inverso sin titular externo", key))
            if not (segment["km_from"] == a["km"] > b["km"] == segment["km_to"]):
                errors.append(("kilómetros invertidos sin correspondencia", key))
            oriented.append((b["id"], a["id"], coords[-1], coords[0]))
        else:
            oriented.append((start, end, coords[0], coords[-1]))
    for (a, b), (first, second) in zip(
        itertools.pairwise(segments), itertools.pairwise(oriented), strict=True
    ):
        if first[1] != second[0] or b["seq"] != a["seq"] + 1:
            errors.append(("secuencia", a["id"], b["id"]))
        else:
            last = shapely.Point(first[3])
            initial = shapely.Point(second[2])
            if last.distance(initial) > 2:
                errors.append(
                    ("salto de la polilínea", a["id"], b["id"], round(last.distance(initial), 1))
                )
    return errors


class LineGeometry:
    """Índice espacial de piezas cortas del trazado completo, sin simplificar."""

    def __init__(self, data, only=None, continuation=None, comunes=()):
        lines = []
        keys = []
        for key, part in comunes:
            lines.append(part)
            keys.append(key)
        if continuation is not None:
            key, part = continuation
            lines.append(part)
            keys.append(key)
        for line in data:
            for key, geometry in segment_lines(line).items():
                if only is not None and key != only:
                    continue
                if geometry.geom_type != "LineString":
                    raise ValueError(f"Geometría inesperada de {key}")
                pts = list(geometry.coords)
                for i in range(0, len(pts) - 1, 12):
                    lines.append(LineString(pts[i : i + 13]))
                    keys.append(key)
        self.index = STRtree(lines)
        self.keys = np.array(keys)

    def distances(self, geometry, centres):
        points = shapely.line_interpolate_point(geometry, centres, normalized=True)
        pair, distances = self.index.query_nearest(points, return_distance=True, all_matches=False)
        if len(pair[0]) != len(points) or len(set(pair[0])) != len(points):
            raise ValueError("Celdas sin referencia única")
        order = np.argsort(pair[0])
        return distances[order], self.keys[pair[1][order]]


def intervals(geometry, length, line, tolerance=40):
    """Tramos completos de hasta 25 m cuyo eje queda dentro del margen.

    La distancia del punto medio más la mitad de la longitud geométrica acota
    la distancia de cualquier punto de la celda al trazado. Los metros se
    calculan en la referencia del gestor y los huecos no se interpolan.
    """
    if geometry is None or line is None:
        return [], [], None
    n = max(1, int(np.ceil(geometry.length / 25)))
    distances, keys = line.distances(geometry, (np.arange(n) + 0.5) / n)
    radius = geometry.length / (2 * n)
    within = (distances + radius) <= tolerance
    identifiers = set(keys[within].tolist())
    deviation = float(distances.max())
    # Una celda ambigua puede estar íntegramente dentro del margen o
    # contener un hueco. Se comprueba cada parte sin relajar la cota.
    uncertain = np.flatnonzero(~within & (distances - radius <= tolerance))
    if len(uncertain):
        parts = 32
        indexes = (uncertain[:, None] * parts + np.arange(parts)).ravel()
        n *= parts
        distances, keys = line.distances(geometry, (indexes + 0.5) / n)
        deviation = max(deviation, float(distances.max()))
        accepted = (distances + radius / parts) <= tolerance
        identifiers.update(keys[accepted].tolist())
        within = np.repeat(within, parts)
        within[indexes] = accepted
    spans = whole_metres(within, length)
    return spans, sorted(identifiers) if spans else [], round(deviation, 1)


def por_pitis(part, manifest):
    """Sustituye solo el andén y la parte en que se separan las dos vías."""
    clave = part.section.key
    eje = part.section.contraste_ign
    datos = manifest.get(f"lines/{pinar.LINEA}.json")
    if eje is None or datos is None or datos["line"]["gauge_mm"] != 1668:
        return None
    vias = segment_lines(datos)
    dobles = {s["id"] for s in datos["segments"] if s["tracks"] == 2}
    via_10 = clave == pinar.CHA
    if via_10:
        if part.start:
            return None
        if (part.a, part.b, part.end, part.section.length) != ("17000", "97201", 2446, 6208):
            raise ValueError("Revisar el límite de Ramón y Cajal")
        tramo = pinar.SALIDA
        tunel = manifest.get(f"lines/{madrid.TUNEL}.json")
        if tramo not in dobles or not tunel or tunel["line"]["gauge_mm"] != 1668:
            return None
        previa = segment_lines(tunel).get(madrid.CHAMARTIN)
        salida = vias[tramo]
        if (
            previa is None
            or previa.coords[-1] != salida.coords[0]
            or Point(salida.coords[0]).distance(Point(eje.coords[0])) > 0.3
            or madrid.desvio(eje, salida) > 1
        ):
            return None
        corte = 1078
        patron = [
            (eje, corte),
            (
                substring(part.geometry, corte / part.length, 1, normalized=True),
                part.length - corte,
            ),
        ]
        fuente = {
            "tramo": tramo,
            "fuente": "ign-100-cha",
            "andén": madrid.CHAMARTIN,
            "vía": "osm-900-reg-1132590446",
            "aguja": 10560524312,
        }
    else:
        tramo = pinar.ENTRADA
        if not {tramo, pinar.CONTINUA} <= dobles:
            return None
        llegada, salida = vias[tramo], vias[pinar.CONTINUA]
        if (
            llegada.coords[-1] != salida.coords[0]
            or salida.distance(pinar.AGUJA) > 0.2
            or not 303 < salida.project(pinar.AGUJA) < 305
            or madrid.desvio(eje, llegada) > 6
        ):
            return None
        if (part.a, part.b, part.start, part.end) == ("97100", "B9701", 0, 12992):
            corte = 11650
            patron = [
                (substring(part.geometry, 0, corte / part.length, normalized=True), corte),
                (eje, part.length - corte),
            ]
        elif (part.a, part.b, part.start, part.end) == ("B9701", "10100", 0, 1971):
            patron = [(eje, part.length)]
        else:
            raise ValueError("Revisar los límites de la bifurcación de Pinar")
        fuente = {
            "tramo": tramo,
            "fuente": "ign-100-pin",
            "continuación": pinar.CONTINUA,
            "aguja": 2131478198,
        }
    modelo = LineGeometry([datos])
    ids = set()
    maximo = 0
    for via, metros in patron:
        intervalos, claves, distancia = intervals(via, metros, modelo)
        if intervalos != [(0, metros)] or tramo not in claves:
            return None
        ids.update(claves)
        maximo = max(maximo, distancia)
    return [(0, part.length)], sorted(ids), maximo, fuente


def por_llamaquique(part, manifest):
    """Mantiene V68 hasta el solape con el eje auxiliar comprobado en Asturias."""
    clave = part.section.key
    eje = part.section.contraste_ign
    datos = manifest.get(f"lines/{ast.LINEA}.json")
    if eje is None or datos is None or datos["line"]["gauge_mm"] != 1668:
        return None
    origen, destino, inicio, fin, tramo = ast.SECCIONES[clave]
    if clave == ast.GIJON and (part.a, part.b, part.start, part.end) == (
        "15400",
        "15401",
        0,
        inicio,
    ):
        # La primera parte conserva el contraste ordinario con Adif hasta La Calzada.
        return None
    if (part.a, part.b, part.start, part.end, part.section.length) != (
        origen,
        destino,
        inicio,
        fin,
        fin,
    ):
        raise ValueError(f"Ha cambiado la sección de Asturias {clave}")
    vias = segment_lines(datos)
    dobles = {
        s["id"] for s in datos["segments"] if s["tracks"] == 2 and s["status"] == "disponible"
    }
    if tramo not in dobles:
        return None
    pieza = vias[tramo]
    if clave == ast.GIJON:
        if (
            Point(pieza.coords[-1]).distance(ast.PARADA_GIJON) > 0.2
            or not 1908 < pieza.length < 1910
            or madrid.desvio(eje, pieza) > 5.6
        ):
            return None
        fuente = {
            "tramo": tramo,
            "fuente": "ign-130-sanzcrespo",
            "parada": 3246986211,
            "arcos": [833, 462, 1365],
        }
    else:
        if (
            not {ast.PADRUN, ast.OVIEDO} <= dobles
            or vias[ast.PADRUN].coords[-1] != vias[ast.OVIEDO].coords[0]
            or Point(pieza.coords[-1]).distance(Point(eje.coords[-1])) > 1.1
            or madrid.desvio(eje, pieza) > 0.25
        ):
            return None
        fuente = {
            "tramo": tramo,
            "fuente": "ign-130-llamaquique",
            "parada": 30547241,
            "túnel": 65820026,
        }
    modelo = LineGeometry([datos], only=tramo)
    piezas = [eje]
    if clave != ast.NORTE:
        anterior = part.geometry
        punto = Point(eje.coords[0])
        solape = anterior.project(punto)
        minimo, maximo = (4451, 4453) if clave == ast.SUR else (65, 69)
        if not minimo < solape < maximo or anterior.distance(punto) > 2.6:
            raise ValueError("Revisar el encuentro con el eje de Adif en Asturias")
        piezas.insert(0, substring(anterior, 0, solape))
    maximo = 0
    for via in piezas:
        longitud = round(via.length)
        margenes, ids, distancia = intervals(via, longitud, modelo)
        if margenes != [(0, longitud)] or ids != [tramo]:
            return None
        maximo = max(maximo, distancia)
    return [(0, part.length)], [tramo], maximo, fuente


def por_avila(part, manifest):
    """Sigue el escape a Cardeñosa y la vía única que sale de Salamanca."""
    eje = part.section.contraste_ign
    datos = manifest.get(f"lines/{avila.LINEA}.json")
    if part.start or eje is None or datos is None or datos["line"]["gauge_mm"] != 1668:
        return None
    vias = segment_lines(datos)
    simples = {
        s["id"] for s in datos["segments"] if s["tracks"] == 1 and s["status"] == "disponible"
    }
    comunes = []
    if part.section.key == avila.AVILA:
        if (part.a, part.b, part.end, part.section.length) != ("10400", "34002", 15725, 36100):
            raise ValueError("Ha cambiado la sección de Ávila a Cardeñosa")
        cien = manifest.get(f"lines/{avila.TRONCO}.json")
        if (
            not cien
            or cien["line"]["gauge_mm"] != 1668
            or not any(
                t["id"] == avila.COMUN and t["tracks"] == 2 and t["status"] == "disponible"
                for t in cien["segments"]
            )
        ):
            return None
        if not {avila.ESCAPE, avila.RAMA} <= simples:
            return None
        comun = segment_lines(cien)[avila.COMUN]
        escape, rama = vias[avila.ESCAPE], vias[avila.RAMA]
        if (
            comun.coords[-1] != escape.coords[0]
            or escape.coords[-1] != rama.coords[0]
            or not 61 < escape.length < 62
            or madrid.desvio(eje, avila.union([comun, escape, rama])) > 0.2
        ):
            return None
        fuente = {
            "tramo": avila.ESCAPE,
            "fuente": "ign-122-avi",
            "aguja": 2055712107,
            "común": avila.COMUN,
        }
        comunes.append((avila.COMUN, comun))
        revisadas = {avila.COMUN, avila.ESCAPE, avila.RAMA}
    elif part.section.key == avila.ALAMEDILLA:
        if (part.a, part.b, part.end, part.section.length) != ("30100", "30110", 900, 900):
            raise ValueError("Ha cambiado la sección hasta La Alamedilla")
        medina = manifest.get("lines/medina-del-campo-salamanca.json")
        if (
            not medina
            or medina["line"]["gauge_mm"] != 1668
            or not any(
                t["id"] == avila.MEDINA and t["tracks"] == 1 and t["status"] == "disponible"
                for t in medina["segments"]
            )
            or not {avila.DESVIO, avila.ACCESO, avila.FINAL} <= simples
        ):
            return None
        llegada = segment_lines(medina)[avila.MEDINA]
        desvio, acceso, final = (vias[k] for k in (avila.DESVIO, avila.ACCESO, avila.FINAL))
        if (
            desvio.coords[-1] != acceso.coords[0]
            or llegada.coords[-1] != acceso.coords[0]
            or acceso.coords[-1] != final.coords[0]
            or not 87 < desvio.length < 88
            or madrid.desvio(avila.union([acceso, final]), eje) > 0.2
        ):
            return None
        fuente = {
            "tramo": avila.FINAL,
            "fuente": "ign-122-sal",
            "acceso": avila.ACCESO,
            "desde_medina": avila.MEDINA,
        }
        revisadas = {avila.ACCESO, avila.FINAL}
    else:
        return None
    spans, ids, distancia = intervals(
        part.geometry, part.length, LineGeometry([datos], comunes=comunes)
    )
    if spans != [(0, part.length)] or set(ids) != revisadas:
        return None
    return spans, ids, distancia, fuente


def pasillo_verde(part, manifest):
    """La 910 se mide en PK decrecientes. En Atocha se sigue la vía que llega."""
    clave = part.section.key
    eje = part.section.contraste_ign
    if clave not in {madrid.PIO, madrid.ATOCHA} or eje is None:
        return None
    pasillo = manifest.get(f"lines/{madrid.PASILLO}.json")
    if pasillo is None:
        return None
    tramo = madrid.PIRAMIDES if clave == madrid.PIO else madrid.LLEGADA
    via = segment_lines(pasillo).get(tramo)
    if via is None or pasillo["line"]["gauge_mm"] != 1668:
        return None
    auxiliares = []
    origen = Point(via.coords[0])
    destino = Point(via.coords[-1])
    if clave == madrid.PIO:
        # El punto de parada está al sur de la división 019100030/040 de V68.
        # Los 107 m de andén están ya dibujados en la línea hacia Pinar.
        norte = manifest.get(f"lines/{principe_pio.LINEA}.json")
        if not norte or norte["line"]["gauge_mm"] != 1668:
            return None
        salida = segment_lines(norte).get(principe_pio.SALIDA)
        if salida is None or salida.coords[0] != via.coords[0]:
            return None
        limite = Point(eje.coords[0])
        anden = substring(salida, 0, salida.project(limite))
        if (
            not 107 < anden.length < 108
            or salida.distance(limite) > 0.3
            or anden.hausdorff_distance(substring(eje, 0, eje.project(origen))) > 3
            or via.hausdorff_distance(substring(eje, eje.project(origen), eje.length)) > 22
            or destino.distance(Point(eje.coords[-1])) > 22
        ):
            return None
        auxiliares.append((principe_pio.SALIDA, anden))
        fuente = {"tramo": tramo, "fuente": "ign-900-sur", "andén": principe_pio.SALIDA}
    else:
        tunel = manifest.get(f"lines/{madrid.TUNEL}.json")
        if not tunel or tunel["line"]["gauge_mm"] != 1668:
            return None
        salida = segment_lines(tunel).get(madrid.SALIDA)
        if (
            salida is None
            or salida.coords[0] != via.coords[-1]
            or via.hausdorff_distance(eje) > 8
            or origen.distance(Point(eje.coords[0])) > 8
            or destino.distance(Point(eje.coords[-1])) > 5
        ):
            return None
        fuente = {"tramo": tramo, "fuente": "ign-900-ato", "continuación": madrid.SALIDA}
    if part.start or part.end != part.section.length:
        raise ValueError(f"Se ha dividido la sección de la 910 en {clave}")
    modelo = LineGeometry([pasillo], only=tramo, comunes=auxiliares)
    spans, ids, desvio = intervals(eje.reverse(), part.length, modelo)
    if spans != [(0, part.length)] or set(ids) != {tramo, *(k for k, _ in auxiliares)}:
        return None
    return spans, ids, desvio, fuente


def via_de_paso(part, entry):
    """Tramos homólogos a cada lado de la estación. Conserva la longitud de Adif."""
    if (part.a, part.b, part.start, part.end, part.section.length) != (
        "10000",
        "10001",
        0,
        6755,
        8060,
    ):
        raise ValueError("Revisar el límite de la 910 en Aravaca")
    tramos = [r for r in entry["segments"] if r["id"] == principe_pio.SALIDA]
    if not tramos:
        return None
    if entry["line"]["gauge_mm"] != 1668 or len(tramos) != 1 or tramos[0]["tracks"] != 2:
        raise ValueError("Comprobar el ancho y la doble vía en Príncipe Pío")
    tramo = principe_pio.SALIDA
    eje = part.section.contraste_ign
    if not principe_pio.representada(segment_lines(entry).get(tramo), eje):
        return None
    fin = Point(eje.coords[-1])
    path = part.section.path
    hasta = round(part.section.length * path.project(fin) / path.length)
    if hasta != 784:
        raise ValueError("Revisar el final de la doble vía separada en Príncipe Pío")
    modelo = LineGeometry([entry], only=tramo)
    a, ids, desvio = intervals(eje, hasta, modelo)
    resto = substring(part.geometry, part.geometry.project(fin), part.geometry.length)
    b, ids2, desvio2 = intervals(resto, part.length - hasta, modelo)
    if a != [(0, hasta)] or b != [(0, part.length - hasta)] or ids != [tramo] or ids2 != [tramo]:
        return None
    fuente = {"tramo": tramo, "fuente": "ign-910-principe-pio", "hasta_m": hasta, "vía": 1}
    return [(0, part.length)], ids, max(desvio, desvio2), fuente


def whole_metres(within, length):
    n = len(within)
    bounds = np.flatnonzero(np.diff(np.r_[False, within, False])).tolist()
    spans = []
    for a, b in zip(bounds[::2], bounds[1::2], strict=True):
        # Solo metros completos, con redondeo hacia el interior.
        start, end = (a * length + n - 1) // n, b * length // n
        if start < end:
            spans.append((start, end))
    return spans


def total(spans):
    """Unión de intervalos en metros de la referencia. Ignora el sentido de marcha."""
    by_key = defaultdict(list)
    for key, start, end in spans:
        if start < 0 or end <= start:
            raise ValueError(f"Intervalo no válido en {key}")
        by_key[key].append((start, end))
    result = 0
    for intervals in by_key.values():
        covered = 0
        for start, end in sorted(intervals):
            result += max(0, end - max(covered, start))
            covered = max(end, covered)
    return result


def parallel_intervals(geometry, length, line, other, tolerance=40, *, fine=False):
    """Solo acepta las celdas que se distinguen también del trazado vecino.

    Para cada celda, P es el punto del visor más próximo al
    centro de la celda. La distancia a P desde cualquier punto de la celda se
    acota por la distancia central más el semilargo. Se exige que la otra
    plataforma quede al menos tres metros más lejos de P que esa cota.
    """
    if geometry is None or line is None or other is None:
        return [], [], None, None
    # Las dos entradas de Santander apenas superan los tres metros de
    # separación. Las celdas de 10 cm acotan mejor la distancia sin cambiar
    # el margen exigido ni el redondeo hacia dentro a metros completos.
    n = max(1, int(np.ceil(geometry.length * (10 if fine else 1))))
    centers = shapely.line_interpolate_point(geometry, (np.arange(n) + 0.5) / n, normalized=True)
    pair, ds = line.index.query_nearest(centers, return_distance=True, all_matches=False)
    if len(pair[0]) != n or len(set(pair[0])) != n:
        raise ValueError("Celda del paralelo sin trazado")
    order = np.argsort(pair[0])
    near = pair[1][order]
    links = shapely.shortest_line(centers, line.index.geometries[near])
    published = shapely.get_point(links, -1)
    # Partir la otra plataforma evita recorrer la línea entera por cada punto.
    piezas = []
    for via in getattr(other, "geoms", (other,)):
        coords = list(via.coords)
        piezas.extend(LineString(coords[i : i + 13]) for i in range(0, len(coords) - 1, 12))
    tree = STRtree(piezas)
    ix, dist = tree.query_nearest(published, return_distance=True, all_matches=False)
    if len(ix[0]) != n or len(set(ix[0])) != n:
        raise ValueError("Celda del paralelo sin referencia alternativa")
    bound = ds[order] + geometry.length / (2 * n)
    margin = dist[np.argsort(ix[0])] - bound
    accepted = (bound <= tolerance) & (margin >= 3)
    spans = whole_metres(accepted, length)
    ids = sorted(set(line.keys[near[accepted]].tolist())) if spans else []
    if not ids:
        return [], [], round(float(ds.max()), 1), None
    return (
        spans,
        ids,
        round(float(ds.max()), 1),
        {
            "línea": ids[0].split(":")[0],
            "tramos": ids,
            "cota_de_distancia_m": round(float(bound[accepted].max()), 2),
            "ventaja_mínima_sobre_la_alternativa_m": round(float(margin[accepted].min()), 2),
        },
    )


def parallel_rules(sections, same_ends, links):
    allowed = {"U": 1435, "I": 1668, "ME": 1000}
    rules = {}
    for row in read_table("paralelas"):
        k, other = row["sección"], row["alternativa"]
        section = sections[k]
        route = row["línea_oniel"]
        if (
            set(same_ends.get(k, [])) != {k, other}
            or k == other
            or allowed.get(section.gauge) != int(row["ancho_mm"])
            or not row["contraste"]
        ):
            raise ValueError(f"Revisar el par de tramos de {k}")
        for axis in row["ejes"].split():
            if (axis, k) in rules or route not in links.get(axis, []):
                raise ValueError(f"Contraste de {axis} sin correspondencia exclusiva en {route}")
            rules[axis, k] = row
    return rules


def platform(entry, previous, start, incoming, outgoing, coords, limit, *, reverse=False):
    """Solo el trozo común entre el origen de Adif y el nodo donde cambia la línea."""
    if not entry or not previous:
        return None
    a = segment_lines(previous).get(incoming)
    b = segment_lines(entry).get(outgoing)
    if a is None or b is None:
        return None
    if reverse:
        a = a.reverse()
    stop = Point(TO_GRID(*coords))
    if (
        Point(a.coords[-1]).distance(stop) > 1
        or Point(b.coords[0]).distance(stop) > 1
        or Point(a.coords[-1]).distance(Point(b.coords[0])) > 1
    ):
        return None
    projected = a.project(start)
    if a.distance(start) > 40 or not 0 < a.length - projected < limit:
        return None
    return incoming, substring(a, projected, a.length)


def comprobar_tunel(part, entry, spans, ids):
    """Solo acepta ventanas completas con el mismo tramo a ambos lados de C0809."""
    track = part.section.contraste_ign
    if not entry or track is None or part.start or part.end != part.section.length:
        return spans, ids, None
    if TUNEL not in ids or TUNEL not in segment_lines(entry):
        return spans, ids, None
    # El corte se fija sobre la longitud del gestor. No se asignan metros
    # cruzando el límite de sección ni se unen huecos fuera de la ventana.
    if part.section.key == "110800020":
        metres = int(1500 * part.length / part.geometry.length)
        left, right = part.length - metres, part.length
    elif part.section.key == "110800030":
        metres = int(2500 * part.length / part.geometry.length)
        left, right = 0, metres
    else:
        return spans, ids, None
    confirmed, _, deviation = intervals(track, metres, LineGeometry([entry], TUNEL))
    if confirmed != [(0, metres)]:
        return spans, ids, None
    if not any(a <= (left if left else right) <= b for a, b in spans):
        return spans, ids, None
    result = []
    for a, b in sorted([*spans, (left, right)]):
        if result and result[-1][1] >= a:
            result[-1] = (result[-1][0], max(result[-1][1], b))
        else:
            result.append((a, b))
    return (
        result,
        ids,
        dict(
            fuente="ign-080-guadarrama",
            tramo=TUNEL,
            desde=left,
            hasta=right,
            desvío_ign_m=deviation,
            intervalos_adif=spans,
        ),
    )


def chamartin_platform(entry, previous, start):
    # El origen de la 040 está 61 m al norte de la parada de la vía 18.
    return platform(
        entry,
        previous,
        start,
        "lav-madrid-valladolid:madrid-chamartin:soto-del-real",
        LINEA_LEVANTE + ":madrid-chamartin:paso-bajo-atocha",
        (-3.680956, 40.47354),
        63,
        reverse=True,
    )


def verificar_levante(part, entry, spans, ids):
    """En las dos ventanas el IGN tiene una traza completa de 1.435 mm."""
    track = part.section.contraste_ign
    tramo = TRAMOS_LEVANTE[part.section.key]
    if not entry or track is None or part.start or part.end != part.section.length:
        return spans, None
    if tramo not in ids or tramo not in segment_lines(entry):
        return spans, None
    if entry["line"]["gauge_mm"] != 1435:
        raise ValueError("Ancho inesperado en la línea de Levante")
    via = part.geometry
    escala = part.length / via.length
    left = int(np.ceil(via.project(Point(track.coords[0])) * escala))
    right = int(np.floor(via.project(Point(track.coords[-1])) * escala))
    if not 0 < left < right < part.length:
        raise ValueError("La ventana de la 040 sale de la sección de Adif")
    # Solo se utiliza entre dos coincidencias directas con V68, sobre el
    # mismo segmento del visor y sin admitir huecos en la prueba del IGN.
    if not all(any(a <= p < b for a, b in spans) for p in (left, right)):
        return spans, None
    confirmed, _, deviation = intervals(track, right - left, LineGeometry([entry], tramo))
    if confirmed != [(0, right - left)]:
        return spans, None
    result = []
    for a, b in sorted([*spans, (left, right)]):
        if result and result[-1][1] >= a:
            result[-1] = (result[-1][0], max(result[-1][1], b))
        else:
            result.append((a, b))
    if result == spans:
        return spans, None
    fuentes = (
        ["torrejon"] if part.section.key == TORREJON else ["tarancon1", "tarancon2", "tarancon3"]
    )
    return result, dict(
        fuente="ign-040-" + fuentes[0],
        ventanas=["ign-040-" + f for f in fuentes],
        contraste="ign-040-anchos",
        tramo=tramo,
        desde=left,
        hasta=right,
        ancho_mm=1435,
        desvío_ign_m=deviation,
        intervalos_adif=spans,
    )


def sants_platform(entry, previous, start):
    # Nodo de parada 1305698373 en las relaciones de la R11 y la R16.
    return platform(
        entry,
        previous,
        start,
        "tarragona-barcelona:vilanova-i-la-geltru:barcelona-sants",
        "barcelona-girona-portbou:barcelona-sants:barcelona-passeig-de-gracia",
        (2.1406683, 41.3788044),
        60,
    )


def calders_platform(entry, previous, start):
    # La proyección de la parada de Sant Vicenç sobre la R16 queda 93 m
    # después del origen de la 240 de Adif. Exigir geometrías contiguas.
    return platform(
        entry,
        previous,
        start,
        "tarragona-barcelona:torredembarra:sant-vicenc-de-calders",
        "sant-vicenc-vilafranca:sant-vicenc-de-calders:vilafranca-del-penedes-convencional",
        (1.525808924972836, 41.18601696499857),
        95,
    )


def utrera_junction(entry, previous, start):
    # B5103 es el extremo de 044000280 y el origen de 044220010.
    # El aparato 2408908457 está 54 m más allá. La 400 de doble vía se
    # dibuja por la otra vía, a 5,23 m de la aguja. Comprobar los dos
    # extremos por separado. Solo se admite la geometría real de la 400.
    if not entry or not previous:
        return None
    incoming = "sevilla-cadiz:dos-hermanas:bif-utrera"
    branch = "utrera-osuna-bobadilla:bif-utrera:el-sorbito"
    a = segment_lines(previous).get(incoming)
    b = segment_lines(entry).get(branch)
    if a is None or b is None:
        return None
    tip = Point(TO_GRID(-5.8182891, 37.2097853))
    foot = Point(TO_GRID(-5.818331, 37.209752))
    if (
        Point(b.coords[0]).distance(tip) > 1
        or Point(a.coords[-1]).distance(foot) > 1
        or abs(Point(a.coords[-1]).distance(Point(b.coords[0])) - 5.23) > 0.2
        or start.distance(Point(TO_GRID(-5.8187387, 37.2101185))) > 1
        or a.distance(start) > 3
    ):
        return None
    projected = a.project(start)
    if not 53 < a.length - projected < 56:
        return None
    return incoming, substring(a, projected, a.length)


def vallecas_junction(entry, previous, start):
    # B6001 es el origen común de 120500020 y 120680010. Desde Guadalajara
    # se recorre la 050 en sentido decreciente hasta la aguja de la 068.
    return platform(
        entry,
        previous,
        start,
        "lav-madrid-barcelona:bif-vallecas-av:guadalajara-yebes",
        "enlace-perales-del-rio:bif-vallecas-av:bif-los-gavilanes",
        (-3.618553, 40.338091),
        80,
        reverse=True,
    )


# Los extremos de las fichas pueden quedar dentro del margen de una vía vecina.
# El trazado de La Feredat se acerca a la 210 antes de la bifurcación, y la
# estación de Reus queda a menos de 40 m del comienzo del tramo de Móra.
# En Miraflores el final del túnel tampoco acredita el primer tramo hacia Tardienta.
RAMAS_DE_EMPALME = {
    # Entre Orihuela y El Reguerón la vía de ancho estándar de la 046
    # discurre junto a la ibérica de la 336. Solo se comparte la 354.
    "033360004": "alicante-elx-murcia",
    "033360010": "alicante-elx-murcia",
    "033360020": "alicante-elx-murcia",
    "033360030": "alicante-elx-murcia",
    "033360040": "alicante-elx-murcia",
    "033360045": "alicante-elx-murcia",
    "033360055": "alicante-elx-murcia",
    # Las dos plataformas se aproximan en Toro y Coreses, pero solo comparten
    # la vía mixta entre la aguja de Zamora y Valorio. La ficha de la LAV ya
    # existía en la primera captura y no acredita los demás tramos del regional.
    "068200005": "medina-zamora-sanabria",
    "068200015": "medina-zamora-sanabria",
    "068200025": "medina-zamora-sanabria",
    "169820020": "lav-olmedo-ourense",
    "161900010": "enlace-medina-av-salamanca",
    "011880010": "enlace-medina-av-salamanca",
    "169820065": "lav-olmedo-ourense",
    "068220015": "medina-zamora-sanabria",
    "068220020": "medina-zamora-sanabria",
    # Cerca de León caben hasta tres vías en el margen cartográfico. La alta
    # velocidad por sí sola no acredita ni la 130 ni ninguno de los cambiadores.
    "110840090": "lav-valladolid-leon",
    "111800010": "enlace-cambiador-clasificacion",
    "061820010": "enlace-cambiador-clasificacion",
    "111860010": "enlace-cambiador-vilecha",
    "061840010": "enlace-cambiador-vilecha",
    "061300070": "palencia-leon",
    "061300080": "palencia-leon",
    "061300093": "palencia-leon",
    "520-LI": "la-isla-san-nicolas",
    "061300097": "palencia-leon",
    "san-nicolas-comun": "lav-plasencia-badajoz",
    "068380010": "enlace-quintana-raneros",
    "068360020": "enlace-quintana-raneros",
    "068000040": "enlace-quintana-raneros",
    "022000280": "miraflores-tardienta-lleida",
    "022100120": "miraflores-caspe-reus",
    "022100125": "reus-bif-vila-seca",
    "022100135": "tarragona-barcelona",
    # Las secciones de la 822 entre Coto da Torre y A Grandeira no
    # incluyen la vía directa, aunque las bocas de las agujas se toquen.
    "068220083": "conv-ourense-santiago",
    "068220111": "conv-ourense-santiago",
}

# Los dos accesos comunes son propiedad de la ficha de alta velocidad.
# La vía de la 082 se separa en un extremo de cada sección.
ACCESOS_OURENSE = {
    "068220081": "lav-ourense-santiago:ourense:bif-coto-da-torre",
    "068220114": "lav-ourense-santiago:bif-a-grandeira:bif-conxo",
}


def geometria_de_rama(section, lines, manifest, default):
    if section in ACCESOS_OURENSE:
        tramo = ACCESOS_OURENSE[section]
        name = tramo.split(":")[0]
        if name not in lines:
            return None
        return LineGeometry([manifest[f"lines/{name}.json"]], only=tramo)
    name = RAMAS_DE_EMPALME.get(section)
    if name is None:
        return default
    if name not in lines:
        return None
    return LineGeometry([manifest[f"lines/{name}.json"]])


def contrast(axes, manifest, links, identified=None, pairs=None, sections=None):
    pinned = identified or {}
    unknown = set(links) - set(axes)
    if unknown:
        raise ValueError(f"Correspondencias sin eje {sorted(unknown)}")
    output = []
    for key, axis in axes.items():
        # La primera captura puede ser anterior a la publicación de una ficha.
        # Una correspondencia sin documento no aporta ningún metro a esa captura.
        lines = [line for line in links.get(key, []) if f"lines/{line}.json" in manifest]
        geo = LineGeometry([manifest[f"lines/{line}.json"] for line in lines]) if lines else None
        for step in axis.steps:
            part = step.part
            local = geometria_de_rama(part.section.key, lines, manifest, geo)
            if part.section.key in EXTREMOS and local is not None:
                nombre = EXTREMOS[part.section.key][0]
                ramales = manifest.get("lines/lav-madrid-barcelona.json")
                if nombre in lines and ramales:
                    directa = manifest[f"lines/{nombre}.json"]
                    comunes = comunes_publicados(
                        part.section.key,
                        part.section.path,
                        segment_lines(directa),
                        segment_lines(ramales),
                    )
                    local = LineGeometry([directa], comunes=comunes)
            comunes_712 = []
            if part.section.key == altsasu.CLAVE and altsasu.LINEA in lines:
                entrada = manifest[f"lines/{altsasu.LINEA}.json"]
                if entrada["line"]["gauge_mm"] != 1668 or part.start or part.end != 1940:
                    raise ValueError("Revisar el ancho o los límites de la 712")
                tramos = segment_lines(entrada)
                for nombre in ("vitoria-irun", "pamplona-altsasu"):
                    otro = manifest.get(f"lines/{nombre}.json")
                    if otro and otro["line"]["gauge_mm"] == 1668:
                        tramos.update(segment_lines(otro))
                comunes_712 = altsasu.extremos(tramos, part.section.via_712, part.geometry)
                local = (
                    LineGeometry([entrada], only=altsasu.ENLACE, comunes=comunes_712)
                    if altsasu.ENLACE in tramos
                    else None
                )
            platforms = {
                CHAMARTIN: (chamartin_platform, LINEA_LEVANTE, "lav-madrid-valladolid"),
                "022000570": (sants_platform, "barcelona-girona-portbou", "tarragona-barcelona"),
                "022400010": (calders_platform, "sant-vicenc-vilafranca", "tarragona-barcelona"),
                "120680010": (vallecas_junction, "enlace-perales-del-rio", "lav-madrid-barcelona"),
                "044220010": (utrera_junction, "utrera-osuna-bobadilla", "sevilla-cadiz"),
            }
            if part.section.key in platforms and not part.start and local is not None:
                # La referencia de Adif cae antes del nodo común.
                # No se extiende el umbral ni se crea una vía entre extremos inconexos.
                check, exit_line, approach = platforms[part.section.key]
                common = check(
                    manifest.get(f"lines/{exit_line}.json"),
                    manifest.get(f"lines/{approach}.json"),
                    Point(part.geometry.coords[0]),
                )
                if common:
                    local = LineGeometry(
                        [manifest[f"lines/{line}.json"] for line in lines],
                        continuation=common,
                    )
            if (
                part.section.key == "110800080"
                and part.end == part.section.length
                and "lav-madrid-valladolid" in lines
                and "lines/lav-valladolid-leon.json" in manifest
            ):
                entry = manifest["lines/lav-madrid-valladolid.json"]
                continuation = continuacion(
                    segment_lines(entry).get(LLEGADA),
                    segment_lines(manifest["lines/lav-valladolid-leon.json"]).get(SALIDA),
                    part.section.contraste_ign,
                    Point(part.geometry.coords[-1]),
                )
                if continuation:
                    local = LineGeometry([entry], continuation=continuation)
            if (
                part.section.key == "022000260"
                and part.end == part.section.length
                and "zaragoza-castejon-logrono" in lines
                and "lines/zaragoza-delicias-miraflores.json" in manifest
            ):
                entry = manifest["lines/zaragoza-castejon-logrono.json"]
                continuation = anden(
                    segment_lines(entry).get(HACIA_CASETAS),
                    segment_lines(manifest["lines/zaragoza-delicias-miraflores.json"]).get(
                        HACIA_MIRAFLORES
                    ),
                    part.section.contraste_ign,
                    Point(part.geometry.coords[-1]),
                )
                if continuation:
                    local = LineGeometry([entry], continuation=continuation)
            if (
                part.section.key == orihuela.CARMEN
                and part.end == part.section.length
                and orihuela.LAV in lines
                and "lines/chinchilla-murcia.json" in manifest
            ):
                entry = manifest[f"lines/{orihuela.LAV}.json"]
                continuation = orihuela.anden(
                    segment_lines(entry).get(orihuela.FINAL),
                    segment_lines(manifest["lines/chinchilla-murcia.json"]).get(
                        orihuela.CHINCHILLA
                    ),
                    part.section.path,
                )
                if continuation:
                    local = LineGeometry([entry], continuation=continuation)
            reference = pinned.get(part.section.key)
            if reference:
                # Dos ejes muy cercanos no pueden compartir el mejor ajuste.
                # La comprobación de la 500 solo admite la ficha de la 500.
                name = reference["tramo"].split(":")[0]
                local = (
                    LineGeometry([manifest[f"lines/{name}.json"]], reference["tramo"])
                    if name in lines
                    else None
                )
            rule = (pairs or {}).get((key, part.section.key))
            if part.section.key == "045200157" and part.a == "san-nicolas-comun":
                # Hasta B3760, la referencia de la 026 sigue una vía en obras.
                # Ambas ofertas usan la 520 desde la aguja en servicio.
                rule = None
                local = geometria_de_rama("san-nicolas-comun", lines, manifest, None)
            if rule and rule["línea_oniel"] not in lines:
                # Una edición anterior puede contener solo la vía vecina.
                # El contraste ordinario con el conjunto del eje no la distingue.
                local = None
            control036 = part.section.granada
            if control036 is not None and granada.LINEA in lines:
                if part.start or part.end != part.section.length or reference:
                    raise ValueError(
                        f"Se necesita una sección completa de la 036 en {part.section.key}"
                    )
                modelo = manifest[f"lines/{granada.LINEA}.json"]
                if modelo["line"]["gauge_mm"] != 1435:
                    raise ValueError("Ancho de línea distinto en la 036")
                tramos = segment_lines(modelo)
                enlace = None
                if part.section.key == granada.TOCON:
                    if (
                        not rule
                        or rule["alternativa"] != "044640010"
                        or rule["línea_oniel"] != granada.LINEA
                    ):
                        raise ValueError("Falta el contraste con la 464")
                    paralelo = parallel_intervals(
                        control036.recorrido,
                        part.length,
                        LineGeometry([modelo]),
                        control036.alternativa,
                    )
                    spans, ids, max_d, reference = granada.verificar_confluencia(
                        paralelo, tramos, control036, part.length
                    )
                    if reference:
                        reference.update(
                            alternativa="044640010",
                            ancho_mm=1435,
                            fuente="ign-036-tocon",
                            contraste="ign-036-anchos",
                        )
                else:
                    if rule:
                        raise ValueError("Revisar vías paralelas en la 036")
                    if part.section.key == granada.SANTA:
                        previa = manifest.get("lines/lav-cordoba-malaga.json")
                        if previa:
                            enlace = granada.salida_santa_ana(
                                modelo, previa, tramos, segment_lines(previa), control036
                            )
                    spans, ids, max_d = intervals(
                        control036.recorrido,
                        part.length,
                        LineGeometry([modelo], continuation=enlace),
                    )
                    if spans:
                        zona = {
                            granada.SANTA: "santa-ana",
                            granada.QUEJIGARES: "archidona",
                            granada.RIOFRIO: "riofrio",
                        }[part.section.key]
                        reference = {
                            "fuente": "ign-036-" + zona,
                            "contraste": "ign-036-estados",
                            "línea": granada.LINEA,
                        }
                        if enlace:
                            reference["estación_compartida"] = "02003"
            elif part.section.key in LINEAS_ALBACETE:
                clave = part.section.key
                if (
                    rule
                    or reference
                    or (clave != ALACANT and (part.start or part.end != part.section.length))
                ):
                    raise ValueError(
                        f"Se necesita una sección completa y única de Albacete en {clave}"
                    )
                nombre = LINEAS_ALBACETE[clave]
                solo = None
                if clave == ALACANT and key == "336":
                    # La 336 sale por el mismo tramo de la vía 5 que la 330,
                    # con la numeración de la 330 y en sentido contrario.
                    nombre = "alicante-elx-murcia"
                    solo = "valencia-xativa-alicante:aguja-alicante-iberica:alicante-terminal"
                if nombre not in lines:
                    spans, ids, max_d = [], [], None
                else:
                    model = manifest[f"lines/{nombre}.json"]
                    if model["line"]["gauge_mm"] != (
                        1668 if clave in (CONVENCIONAL, ALACANT) else 1435
                    ):
                        raise ValueError(f"Ancho de línea distinto en {nombre}")
                    if part.section.contraste_ign is None:
                        raise ValueError(f"Falta la vía de contraste en {clave}")
                    # El tramo B6406–60911 se divide en la aguja de la 336.
                    via = part.geometry if clave == ALACANT else part.section.contraste_ign
                    # Una ficha anterior que aún no identifica la aguja no
                    # permite atribuirle la vía común por mera proximidad.
                    traza = None
                    if solo is None or solo in segment_lines(model):
                        traza = LineGeometry([model], only=solo)
                    spans, ids, max_d = intervals(via, part.length, traza)
                    if clave == BIFURCACION:
                        # Se coteja una vía completa, sin sumar las dos ni unir
                        # coberturas parciales de ramas distintas del paso elevado.
                        otra = intervals(part.geometry, part.length, LineGeometry([model]))
                        if sum(b - a for a, b in otra[0]) > sum(b - a for a, b in spans):
                            spans, ids, max_d = otra
                    if spans:
                        reference = {
                            "fuente": ("ign-alacant-" if clave == ALACANT else "ign-albacete-")
                            + clave,
                            "contraste": "ign-alacant-anchos"
                            if clave == ALACANT
                            else "ign-albacete-anchos",
                            "ancho_mm": model["line"]["gauge_mm"],
                            "línea": nombre,
                        }
                        if clave == ALACANT:
                            reference["tope"] = "osm-alacant-via-5"
            elif part.section.key in clot.SECCIONES and clot.LINEA in lines:
                model = manifest[f"lines/{clot.LINEA}.json"]
                if (
                    reference
                    or model["line"]["gauge_mm"] != 1668
                    or rule
                    and rule["línea_oniel"] != clot.LINEA
                ):
                    raise ValueError(f"Revisar el paso ibérico de la 270 por {part.section.key}")
                spans, ids, max_d, reference = clot.comparar(
                    part,
                    segment_lines(model).get(clot.TRAMO),
                    rule["alternativa"] if rule else None,
                )
            elif rule and rule["línea_oniel"] in lines:
                if reference or sections is None:
                    raise ValueError(f"Se necesita una referencia única para {part.section.key}")
                name = rule["línea_oniel"]
                model = manifest[f"lines/{name}.json"]
                if model["line"]["gauge_mm"] != int(rule["ancho_mm"]):
                    raise ValueError(f"Ancho de línea distinto en {name}")
                alt = sections[rule["alternativa"]]
                path, neighbor = part.geometry, alt.path
                atocha = part.section.key in (*SUR, *ESTE)
                beniel = part.section.key in (orihuela.ESTANDAR, orihuela.IBERICO)
                if beniel and {part.section.key, alt.key} != {orihuela.ESTANDAR, orihuela.IBERICO}:
                    raise ValueError("Revisar el cruce entre la 046 y la 336")
                if atocha or beniel:
                    if (
                        part.start
                        or part.end != part.section.length
                        or part.section.contraste_ign is None
                        or alt.contraste_ign is None
                    ):
                        raise ValueError(
                            "Revisar el reparto por secciones de las plataformas paralelas"
                        )
                    path, neighbor = part.section.contraste_ign, alt.contraste_ign
                spans, ids, max_d, reference = parallel_intervals(
                    path,
                    part.length,
                    LineGeometry([model]),
                    neighbor,
                    tolerance=3 if atocha or beniel else 40,
                    fine=part.section.gauge == "ME" or beniel,
                )
                if part.section.key == romanos.DIRECTA:
                    spans, ids, max_d, reference = romanos.comparar(part, alt, segment_lines(model))
                if (
                    part.section.key == extremadura.GUADIANA
                    and part.b == "san-nicolas-comun"
                    and "lav-plasencia-badajoz" in lines
                ):
                    spans, ids, max_d, reference = extremadura.llegada_san_nicolas(
                        part,
                        (spans, ids, max_d, reference),
                        segment_lines(model).get(extremadura.VIA_520),
                        segment_lines(manifest["lines/lav-plasencia-badajoz.json"]).get(
                            extremadura.VIA_026
                        ),
                    )
                if reference and part.section.key in olmedo.ACCESOS:
                    spans, ids, max_d, reference = olmedo.acceso_a_zamora(
                        (spans, ids, max_d, reference), part, segment_lines(model)
                    )
                if reference and part.section.key in eje_atlantico.TRAMOS:
                    spans, ids, max_d, reference = eje_atlantico.extremos(
                        (spans, ids, max_d, reference), part, segment_lines(model)
                    )
                if reference and part.section.key == sagunt.VIAJEROS:
                    spans, ids, max_d, reference = sagunt.ampliar(
                        (spans, ids, max_d, reference),
                        part,
                        alt,
                        segment_lines(model).get(sagunt.TRAMO),
                    )
                if reference and beniel:
                    reference.update(
                        fuente="ign-046-orihuela",
                        continuación="ign-046-beniel",
                        contraste="ign-046-reg-anchos",
                        estado="ign-046-reg-estados",
                    )
                if reference and atocha:
                    reference.update(fuente="osm-atocha-ways", contraste="IGN IGR-RT y Adif V68")
                if reference:
                    reference.update(alternativa=alt.key, ancho_mm=int(rule["ancho_mm"]))
            else:
                spans, ids, max_d = intervals(part.geometry, part.length, local)
                if (
                    part.section.extremo_468 is not None
                    and part.start == 0
                    and part.end == part.section.length
                    and spans == [(0, part.length)]
                ):
                    modelo = manifest[f"lines/{anden_antequera.LINEA}.json"]
                    anden_antequera.comprobar_extremo(
                        part.section.extremo_468, segment_lines(modelo)
                    )
                if (
                    part.section.key == orihuela.MONFORTE
                    and orihuela.LAV in lines
                    and not reference
                    and not part.start
                    and part.end == part.section.length
                    and orihuela.SALIDA in ids
                ):
                    modelo = manifest[f"lines/{orihuela.LAV}.json"]
                    reasignado = orihuela.bifurcacion(
                        spans,
                        segment_lines(modelo).get(orihuela.SALIDA),
                        part.section.contraste_ign,
                        part.section,
                    )
                    if reasignado:
                        spans = [(0, part.length)]
                        reference = reasignado
                if (
                    part.section.key == principe_pio.CLAVE
                    and not part.start
                    and principe_pio.LINEA in lines
                    and not reference
                ):
                    via = via_de_paso(part, manifest[f"lines/{principe_pio.LINEA}.json"])
                    if via:
                        spans, ids, max_d, reference = via
                if (
                    part.section.key in {madrid.PIO, madrid.ATOCHA}
                    and madrid.PASILLO in lines
                    and not reference
                ):
                    via = pasillo_verde(part, manifest)
                    if via:
                        spans, ids, max_d, reference = via
                if (
                    part.section.key in {pinar.CHA, pinar.PITIS, pinar.PINAR}
                    and pinar.LINEA in lines
                    and not reference
                ):
                    via = por_pitis(part, manifest)
                    if via:
                        spans, ids, max_d, reference = via
                if (
                    part.section.key in {avila.AVILA, avila.ALAMEDILLA}
                    and avila.LINEA in lines
                    and not reference
                ):
                    via = por_avila(part, manifest)
                    if via:
                        spans, ids, max_d, reference = via
                if part.section.key in ast.SECCIONES and ast.LINEA in lines and not reference:
                    via = por_llamaquique(part, manifest)
                    if via:
                        spans, ids, max_d, reference = via
                if part.section.key in TRAMOS_LEVANTE and LINEA_LEVANTE in lines and not reference:
                    spans, reference = verificar_levante(
                        part, manifest[f"lines/{LINEA_LEVANTE}.json"], spans, ids
                    )
                if (
                    part.section.key in {"110800020", "110800030"}
                    and "lav-madrid-valladolid" in lines
                    and not reference
                ):
                    spans, ids, reference = comprobar_tunel(
                        part, manifest["lines/lav-madrid-valladolid.json"], spans, ids
                    )
                if reference and reference["tramo"] not in ids:
                    reference = None
                if part.section.key == "045200157" and part.a == "san-nicolas-comun" and spans:
                    # La sección gemela termina en la aguja. La otra vía hasta
                    # B3760 está en obras. Se contrasta el único tramo común.
                    shared = "lav-plasencia-badajoz:bif-san-nicolas:badajoz"
                    if ids == [shared]:
                        reference = {
                            "tramo": shared,
                            "fuente": "osm-san-nicolas",
                            "aguja": 5481366964,
                        }
            if comunes_712 and altsasu.ENLACE in ids:
                reference = {
                    "tramo": altsasu.ENLACE,
                    "fuente": "ign-712-altsasu",
                    "aguja": altsasu.B1120,
                    "aguja_de_la_710": altsasu.B8000,
                    "extremos_comunes": [k for k, _ in comunes_712 if k in ids],
                }
            ranges = [(part.section.key, part.start + a, part.start + b) for a, b in spans]
            output.append(
                dict(
                    eje=key,
                    sección=part.section.key,
                    origen=step.origin,
                    destino=step.destination,
                    desde=part.start,
                    hasta=part.end,
                    metros=part.length,
                    medidos=total(ranges),
                    intervalos=ranges,
                    desvío_m=max_d,
                    referencias=ids,
                    identificación=reference,
                )
            )
    return output
