"""Límites físicos y administrativos al norte de Sevilla."""

from shapely import Point
from shapely.ops import substring

from lugo import elements, point, way

MAJA = "separacion-016"
CAMBIO = "37805"
CRUCE = "desvio-454"
AGUJA = "aguja-442"
EXTREMOS = {
    "140160010": ("37803", CAMBIO),
    "044420010": (CAMBIO, "B5101"),
    "044540010": (CAMBIO, "B5073"),
}


def acceso(file, lines, project):
    """Fijar dónde se separan físicamente las vías, con independencia del visor."""
    d = elements(file)
    separacion, cambio, desvio, aguja, jeronimo = (
        2255625112,
        243997912,
        244072650,
        2665811209,
        2665799588,
    )
    for key in [separacion, desvio, aguja, jeronimo]:
        if d["node", key]["tags"].get("railway") != "switch":
            raise ValueError(f"Revisar el desvío de Majarabique {key}")
    if d["node", cambio]["tags"].get("railway") != "gauge_conversion":
        raise ValueError("Revisar el cambiador de Majarabique")
    # OSM rotula 442 también en el brazo de 1.435 mm. Adif lo cataloga como 016.
    for key, ref in [(216212284, "010"), (216210349, "442"), (1049891841, "442")]:
        tags = d["way", key]["tags"]
        if (tags.get("railway"), tags.get("gauge"), tags.get("ref")) != ("rail", "1435", ref):
            raise ValueError(f"Revisar la vía de ancho estándar de Majarabique {key}")
    u1, u2 = (d["way", key]["nodes"] for key in (216210349, 1049891841))
    i1, i2 = (way(d, key, "442")[::-1] for key in (1049891840, 22742083))
    if (
        separacion not in d["way", 216212284]["nodes"]
        or u1[0] != separacion
        or u1[-1] != u2[0]
        or u2[-1] != cambio
        or i1[0] != cambio
        or i1[-1] != i2[0]
        or desvio not in i2
        or i2[-1] != aguja
        or aguja not in way(d, 118924559, "400")
        or way(d, 22747879, "454")[0] != desvio
        or jeronimo not in way(d, 57722441, "440")
    ):
        raise ValueError("Revisar la continuidad entre Majarabique y Los Naranjos")
    a, c, f, b, k = (point(d, x, project) for x in (separacion, cambio, desvio, aguja, jeronimo))
    u, i, h = (lines[key] for key in EXTREMOS)
    inicio = u.project(a)
    fin = i.project(b)
    empieza = h.project(f)
    if (
        max(
            u.distance(a),
            i.distance(b),
            h.distance(f),
            lines["140100180"].distance(a),
            lines["044000210"].distance(b),
        )
        > 8
        or max(
            Point(u.coords[-1]).distance(c),
            Point(i.coords[0]).distance(c),
            Point(h.coords[0]).distance(c),
        )
        > 4
        or not 1500 < inicio < 1530
        or not 1000 < fin < 1025
        or not 155 < empieza < 170
        or not 45 < Point(h.coords[-1]).distance(k) < 60
    ):
        raise ValueError("Revisar los extremos de la V68 en Majarabique")
    # Medir el brazo exclusivo cuando su polilínea incluye una parte de la
    # vía principal. La diferencia es especialmente grande en la 442, donde
    # LONGITUD da 1.800 m para una geometría de 1.342 m con la parte común.
    for corta, tronco in [
        (substring(u, 0, inicio), lines["140100180"]),
        (substring(i, fin, i.length), lines["044000210"]),
        (substring(h, 0, empieza), i),
    ]:
        if (
            max(tronco.distance(corta.interpolate(x)) for x in range(0, round(corta.length) + 1, 4))
            > 15
        ):
            raise ValueError("Las vías de Majarabique ya no coinciden antes de la aguja")
    return {MAJA: a, AGUJA: b, CRUCE: f}, {
        "140160010": (MAJA, CAMBIO, substring(u, inicio, u.length)),
        "044420010": (CAMBIO, AGUJA, substring(i, 0, fin)),
        "044540010": (CRUCE, "B5073", substring(h, empieza, h.length)),
    }
