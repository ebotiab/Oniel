"""La vía común de acceso a Trubia y el emplazamiento del apeadero de Castropol."""

from lugo import elements, point

AGUJA = "aguja-trubia"
PASO = "paso-762-soto"


def contraste(path, line740, line762, line760, soto, to_grid):
    data = elements(path)
    rel = data["relation", 2063423]
    passage = [x["ref"] for x in rel["members"] if x["type"] == "way" and not x["role"]]
    via = [426999030, 16113482, 4775990]
    pos = passage.index(426999027)
    if passage[pos : pos + 8] != [426999027, *via, *reversed(via), 426999028]:
        raise ValueError("Revisar el doble paso de los regionales por Trubia")

    def metric(ref, line):
        w = data["way", ref]
        t = w["tags"]
        if (t.get("ref"), t.get("railway"), t.get("gauge")) != (line, "narrow_gauge", "1000"):
            raise ValueError(f"Revisar el ancho y la línea de la vía {ref}")
        return w["nodes"]

    switch = (
        set(metric(426999027, "762")) & set(metric(426999028, "760")) & set(metric(via[0], "760"))
    )
    if switch != {4262447685} or 30550974 not in metric(via[-1], "760"):
        raise ValueError("Revisar la aguja de acceso a Trubia")
    location = point(data, 4262447685, to_grid)
    distance = line762.project(location)
    # V68 termina las líneas en dos puntos del andén separados unos 19 m.
    # El acceso común se computa sobre la 760 hasta su extremo.
    if (
        location.distance(line762) > 5
        or location.distance(line760) > 3
        or not 310 < distance < 315
        or not 640 < line760.project(location) < 650
        or any(line760.distance(line762.interpolate(i)) > 4 for i in range(20, round(distance), 5))
    ):
        raise ValueError("Revisar las longitudes del acceso a Trubia")
    if 4962724343 not in metric(426999029, "762") or 2573284542 not in metric(251031733, "760"):
        raise ValueError("Revisar los dos pasos físicos por Soto Udrión")
    through = point(data, 4962724343, to_grid)
    if max(soto.distance(through), soto.distance(point(data, 2573284542, to_grid))) > 9:
        raise ValueError("Revisar las vías paralelas de Soto Udrión")

    castropol = point(data, 129612794, to_grid)
    if (
        data["node", 129612794]["tags"].get("name") != "Castropol"
        or line740.distance(castropol) > 12
    ):
        raise ValueError("Revisar Castropol y Las Campas de Castropol")
    return location, distance, through, castropol
