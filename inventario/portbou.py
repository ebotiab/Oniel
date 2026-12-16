"""Dos recorridos ferroviarios entre Portbou y el límite de Estado."""

import gzip
import json

import shapely
from pyproj import Transformer
from shapely import LineString, Point
from shapely.ops import substring

from pertus import TO_GRID, border

TO_LOCAL = Transformer.from_crs(25830, 25831, always_xy=True).transform
TER = (168520802, 168520797, 987175164)
R11 = (391819044, 723527563, 1173826609, 723527566)


def load(path):
    with gzip.open(path) as src:
        return json.load(src)


def route(nodes, ways, keys, start, limit, gauge, voltage):
    vertex = []
    for key in keys:
        w = ways[key]
        attrs = w["tags"]
        if tuple(attrs[code] for code in ("gauge", "voltage", "maxspeed", "railway")) != (
            gauge,
            voltage,
            "40",
            "rail",
        ):
            raise ValueError(f"La vía {key} no corresponde al recorrido")
        seq = w["nodes"]
        if not vertex:
            vertex = seq[seq.index(start) :]
            continue
        if seq[-1] == vertex[-1]:
            seq = seq[::-1]
        if seq[0] != vertex[-1]:
            raise ValueError(f"Vía sin continuidad en Portbou, {key}")
        vertex.extend(seq[1:])
    axis = LineString(nodes[k] for k in vertex)
    cut = limit.intersection(axis)
    if not axis.is_simple or cut.is_empty or not isinstance(cut, Point):
        raise ValueError("Se necesita un cruce único con la frontera")
    tunnel = Point(nodes[ways[keys[-2]]["nodes"][0]])
    if axis.project(tunnel) >= axis.project(cut):
        raise ValueError("La boca sur ha quedado fuera del recorrido")
    return substring(axis, 0, axis.project(cut))


def approaches(paths):
    elements = load(paths["osm-portbou"])["elements"]
    nodes = {n["id"]: TO_GRID(n["lon"], n["lat"]) for n in elements if n["type"] == "node"}
    ways = {w["id"]: w for w in elements if w["type"] == "way"}
    directions = []
    seen = set()
    for rel in elements:
        if rel["type"] != "relation":
            continue
        if rel["id"] in seen:
            raise ValueError("Relación repetida en Portbou")
        seen.add(rel["id"])
        section = tuple(r["ref"] for r in rel["members"] if r["type"] == "way")
        if rel["id"] == 11087891:
            if section != R11:
                raise ValueError("Ha cambiado el recorrido de la 270")
        elif rel["id"] == 15098789:
            if section != TER:
                raise ValueError("Ha cambiado el recorrido de la 677000")
        else:
            if 8036345988 not in {
                r["ref"] for r in rel["members"] if r["role"] == "stop"
            } or section not in (TER, TER[::-1]):
                raise ValueError("Revisar el recorrido de los TER en Portbou")
            directions.append(section)
    if not {11087891, 15098789}.issubset(seen) or set(directions) != {TER, TER[::-1]}:
        raise ValueError("Falta alguno de los dos sentidos del TER")
    limit = border(paths["ign-frontera-portbou"])
    normal = route(nodes, ways, TER, 8036345988, limit, "1435", "1500")
    iberian = route(nodes, ways, R11, 1005027347, limit, "1668", "3000")
    if not 3 < normal.distance(iberian) < 10:
        raise ValueError("Revisar la separación de los dos anchos")
    for line, track in [(normal, "UNIQUE"), (iberian, "E")]:
        (v,) = (
            f
            for f in load(paths["sncf-portbou-voies"])["results"]
            if f["nom_voie"] == track and f["pk_fin_r"] in {"510+536", "509+635"}
        )
        x, y = v["geo_shape"]["geometry"]["coordinates"][-1]
        if line.distance(Point(*TO_GRID(x, y))) > 30:
            raise ValueError("La vía se aparta de la referencia francesa")
    for key, field, text in [
        ("sncf-portbou-vitesse", "v_max", "40"),
        ("sncf-portbou-ancho", "catlig", "Ligne du réseau conventionnel à écartement normal"),
        ("sncf-portbou-electrification", "elect", "1500 volts continu"),
    ]:
        (r,) = (
            f
            for f in load(paths[key])["results"]
            if f["code_ligne"] == "677000" and f["pkf"] == "510+536"
        )
        if r[field] != text:
            raise ValueError("Revisar los atributos de la 677000")
    return normal, iberian


def metres(line):
    return round(shapely.transform(line, TO_LOCAL, interleaved=False).length)
