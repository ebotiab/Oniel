"""Fija qué kilómetros y recorridos entran en el objetivo y por qué queda fuera lo demás."""

from __future__ import annotations

import argparse
import csv
import json
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path

from agujas import sin_repetir
from contraste_horario import VIA_POR_CONFIRMAR
from control import CATEGORIES
from cotejo import total
from horarios import ROOT
from red import features

CRITERIOS = ROOT / "criterios/fuera-de-alcance.tsv"
CLASES = {
    "cambiador",
    "cercanías",
    "extranjero",
    "extremo",
    "instalación",
    "mercancías",
    "sin servicio",
}
# Hay trenes acreditados por estas vías en días sueltos, o falta decidir si el 02384 las usa.
# Cuentan en el objetivo aunque ningún patrón las tenga asignadas.
PENDIENTES = {"130-I": "Villallana", "132": "Olloniego", "454": "Majarabique, #311"}
# Ejes estudiados que no recorre ningún tren de alta velocidad ni de Media Distancia.
SIN_USO = {
    "204-directa": "Directa de Huesca. Los seis regionales de Canfranc paran en la estación.",
    "416": "Punta de la línea en Moreda, fuera del recorrido de los trenes.",
    "420": "De Las Maravillas a Bobadilla. Los trenes pasan por Antequera-Santa Ana.",
    "930": "De Atocha a San Fernando por Vallecas. Los regionales van por O’Donnell. "
    "Durante las obras del Henares se usa Cercanías.",
}


def leer(ruta):
    with ruta.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f, delimiter="\t"))


def descubierto(tramos, secciones):
    """Metros de Adif que ningún eje recoge. Mercancías y Cercanías las clasifica el gestor."""
    resto, gestor = Counter(), Counter()
    for t in tramos:
        if t["catálogo"] != "tramos" or t["eje"]:
            continue
        p = secciones[t["id"].split(":")[0]]
        tipo = p["TIPO_RED"]
        if tipo == "Uso mercancías" or tipo.startswith("N.Cerc"):
            gestor["mercancías" if tipo == "Uso mercancías" else "cercanías"] += int(
                t["longitud_m"]
            )
        else:
            resto[p["COD_LINEA"][:3]] += int(t["longitud_m"])
    return resto, gestor


def comprobar_exclusiones(resto, filas):
    """Una vía nueva sin motivo, o un motivo que ya no hace falta, detienen el cálculo."""
    motivos = {f["línea"]: f for f in filas}
    if len(motivos) != len(filas):
        raise ValueError("Hay líneas repetidas en las exclusiones")
    if malas := sorted(
        k for k, f in motivos.items() if f["clase"] not in CLASES or not f["motivo"]
    ):
        raise ValueError(f"Exclusiones sin clase o sin motivo {malas}")
    medidos = {k: int(f["metros"]) for k, f in motivos.items()}
    if medidos != dict(resto):
        distintas = sorted(k for k in {*medidos, *resto} if medidos.get(k) != resto.get(k))
        raise ValueError(f"Revisar las exclusiones de las líneas {distintas}")
    clases = Counter()
    for f in filas:
        clases[f["clase"]] += int(f["metros"])
    return clases


def usados(patrones):
    """Secciones que recorre cada red, con los movimientos para cambiar de sentido."""
    r = defaultdict(set)
    for p in patrones.values():
        for red in p["ámbito"].split("+"):
            for camino in (p, *p.get("movimientos", ())):
                r[red].update(t for t, _ in camino["tramos"])
    return r


def objetivo(geometria, uso):
    """Kilómetros únicos que hacen falta y cuántos están contrastados."""
    partes, vistas = defaultdict(list), defaultdict(list)
    pendientes, sobrantes = defaultdict(list), defaultdict(list)
    for x in geometria:
        parte = (x["sección"], x["desde"], x["hasta"])
        clave = f"{parte[0]}:{parte[1]}-{parte[2]}"
        redes = {r for r in ("AV", "MD") if clave in uso[r] or r in x["suspendido"]}
        if not redes and x["eje"] in PENDIENTES:
            redes = {"AV", *(["MD"] if x["eje"] == "130-I" else [])}
            pendientes[x["eje"]].append(parte)
        if not redes:
            sobrantes[x["eje"]].append(parte)
            continue
        for r in redes:
            partes[r].append(parte)
            if r in x["contrastado"]:
                vistas[r].append(parte)
        partes["total"].append(parte)
        if x["contrastado"]:
            vistas["total"].append(parte)
    en_uso = sin_repetir(partes["total"])
    medida = total(en_uso)
    # Un eje puede compartir vía con otro que sí se usa. Solo sobra lo que añadiría metros.
    fuera = {
        eje: m
        for eje, ps in sorted(sobrantes.items())
        if (m := total(sin_repetir(partes["total"] + ps)) - medida)
    }
    if set(fuera) != set(SIN_USO):
        raise ValueError(f"Revisar los ejes sin trenes {sorted(set(fuera) ^ set(SIN_USO))}")
    if set(pendientes) != set(PENDIENTES):
        raise ValueError("Una vía pendiente ya tiene trenes asignados o ha dejado de estudiarse")
    return {
        "redes": {
            r: {
                "objetivo_m": total(sin_repetir(partes[r])),
                "verificados_m": total(sin_repetir(vistas[r])),
            }
            for r in CATEGORIES
        },
        "pendientes_m": {k: total(sin_repetir(v)) for k, v in sorted(pendientes.items())},
        "sin_uso_m": fuera,
    }


def recorridos(servicios, cotejo, geografia, corte, hoy):
    """Recorridos que hay que tener, los completos y los que siguen circulando."""
    estado = {x["patrón"]: x["estado"] for x in cotejo}
    camino = {x["patrón"]: x["estado"] for x in geografia}
    c = defaultdict(Counter)
    for s in servicios:
        k = s["patrón"]
        if s["ámbito"] == "otra LD en estudio":
            c["fuera"]["Intercity sin alta velocidad"] += 1
            continue
        if s["hasta"] < corte.isoformat():
            c["fuera"]["terminados antes del corte"] += 1
            continue
        # Los dos Madrid–Huelva esperan la vía de Majarabique. Son de alta velocidad.
        redes = ["AV"] if s["ámbito"] == "por determinar" else s["ámbito"].split("+")
        completo = camino[k] == "pendiente de revisión"
        for r in (*redes, "total"):
            c[r]["esperados"] += 1
            c[r]["completos"] += completo
            if s["hasta"] >= hoy.isoformat():
                c[r]["en_vigor"] += 1
                c[r]["en_vigor_completos"] += completo
                c[r]["en_vigor_sin_diferencias"] += (
                    completo and estado[k] == "pendiente de comprobar en producción"
                )
                c[r]["en_vigor_con_la_vía_por_confirmar"] += (
                    completo and estado[k] == VIA_POR_CONFIRMAR
                )
    return {k: dict(v) for k, v in c.items()}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("version", type=Path, help="Carpeta de salida de la versión contrastada")
    p.add_argument("--esperado", type=Path, default=ROOT / "salida/esperado")
    p.add_argument("--cotejo", type=Path, default=ROOT / "salida/local/cotejo-local.tsv")
    p.add_argument("--corte", type=date.fromisoformat, default=date(2026, 12, 16))
    p.add_argument("--hoy", type=date.fromisoformat, required=True)
    p.add_argument("--destino", type=Path)
    a = p.parse_args()
    fuentes = json.loads((ROOT / "fuentes.json").read_text())
    catalogo = features(fuentes, "tramos", "CODTRAMO")
    secciones = {k: f["properties"] for k, f in catalogo.items()}
    resto, gestor = descubierto(leer(a.esperado / "tramos.tsv"), secciones)
    clases = comprobar_exclusiones(resto, leer(CRITERIOS))
    patrones = json.loads((a.esperado / "patrones.json").read_text())
    geometria = json.loads((a.version / "geometría.json").read_text())
    r = {
        "corte": a.corte.isoformat(),
        "vigencia": a.hoy.isoformat(),
        **objetivo(geometria, usados(patrones)),
        "recorridos": recorridos(
            leer(a.esperado / "servicios.tsv"),
            leer(a.cotejo),
            leer(a.version / "recorridos.tsv"),
            a.corte,
            a.hoy,
        ),
        "excluidos_por_motivo_m": dict(sorted(clases.items())),
        "clasificados_por_adif_m": dict(sorted(gestor.items())),
    }
    texto = json.dumps(r, indent=2, ensure_ascii=False) + "\n"
    if a.destino:
        a.destino.write_text(texto, encoding="utf-8")
    print(texto, end="")


if __name__ == "__main__":
    main()
