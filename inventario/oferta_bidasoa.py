"""Una única prolongación desde Matiko. La infraestructura permite la vuelta."""

from datetime import date
from itertools import pairwise

from cotejo import continuity
from recorte_e1 import DIA, DIRECTO, PARADAS

LINEA = "pasaia-frontera-bidasoa"
NODOS = (
    "pasaia-euskotren",
    "galtzaraborda",
    "cambio-galtzaraborda",
    "errenteria-euskotren",
    "cambio-fanderia",
    "fanderia",
    "oiartzun-euskotren",
    "cambio-oiartzun",
    "gaintxurizketa-euskotren",
    "cambio-araso",
    "bentak-irun",
    "cambio-bentak",
    "belaskoenea-irun",
    "irun-colon",
    "irun-ficoba",
    "frontera-bidasoa-ets",
)
VIAS = (2, 2, 1, 1, 2, 2, 2, 1, 1, 2, 2, 1, 1, 1, 1)
LIMITES = (0, 1098, 1756, 2613, 3427, 6214, 10047, 11371, 12235, 13405, 13516)
PARTES = [f"ETS-BID:{a}-{b}" for a, b in pairwise(LIMITES)]


def comprobar_oferta(esperados):
    """Exigir que no haya otro tren en este tramo, aunque no pare."""
    continuaciones = [
        p
        for p in esperados.values()
        if "ETS-Bidasoa" in p["paradas"] or any(t[0].startswith("ETS-BID:") for t in p["tramos"])
    ]
    if len(continuaciones) != 1:
        raise ValueError("Revisar el número de prolongaciones al Bidasoa")
    tren = continuaciones[0]
    recorrido = [[t, 1] for t in PARTES]
    if (
        tren["asignación"] != "asignado"
        or tren["operador"] != "euskotren"
        or tren["ámbito"] != "MD"
        or tren["servicios"] != ["FCC"]
        or tren["calendario"] != {DIRECTO: DIA.isoformat()}
        or tren["paradas"] != [*PARADAS[:-1], "ETS-Bidasoa"]
        or tren["tramos"][-len(recorrido) :] != recorrido
        or [t for t in tren["tramos"] if t[0].startswith("ETS-BID:")] != recorrido
    ):
        raise ValueError("Revisar el directo del 2 de enero a Hendaia")


def reviewed(asof, manifest, expected):
    entrada = manifest.get(f"lines/{LINEA}.json")
    if not entrada or not date(2026, 12, 16) <= asof <= DIA:
        return set()
    comprobar_oferta(expected)
    if (
        entrada["line"]["gauge_mm"] != 1000
        or tuple(n["id"] for n in entrada["nodes"]) != NODOS
        or tuple(t["tracks"] for t in entrada["segments"]) != VIAS
        or any(t["status"] != "disponible" for t in entrada["segments"])
        or any(
            t["id"] != f"{LINEA}:{a}:{b}"
            for t, a, b in zip(entrada["segments"], NODOS[:-1], NODOS[1:], strict=True)
        )
        or continuity(entrada)
    ):
        raise ValueError("Revisar las vías de Pasaia a la frontera del Bidasoa")
    return {("BID", t, "MD", 1) for t in PARTES}
