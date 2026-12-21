"""Cruces de tramos que realmente recorre una misma circulación.

El inventario independiente delimita el objetivo en control.py. Este diagnóstico
lee la instantánea y la carga para señalar transiciones que merecen contraste.
No asigna kilómetros ni construye conexiones a partir de la proximidad.
"""

import argparse
import csv
import json
from collections import Counter, defaultdict
from functools import lru_cache
from itertools import pairwise
from pathlib import Path

from pyproj import Transformer

from contraste_horario import declared, load_services

proyectar = Transformer.from_crs(4258, 25830, always_xy=True).transform


def extremos(paso):
    clave, sentido = paso
    _, a, b = clave.split(":")
    if a == b or not isinstance(sentido, bool):
        raise ValueError(f"Orientación incorrecta de {clave}")
    return (a, b) if sentido else (b, a)


def conectado(pendientes, inicio):
    grafo = defaultdict(set)
    for paso in pendientes:
        a, b = extremos(paso)
        grafo[a].add(b)
        grafo[b].add(a)
    pila = [inicio]
    while pila:
        pila.extend(grafo.pop(pila.pop(), ()))
    return not grafo


@lru_cache(maxsize=8192)
def ordenar(pasos):
    """Solo acepta recorridos dirigidos únicos, también si retroceden.

    Consumir una salida conserva los grados que hacen posible un camino
    euleriano a partir de su destino. Si hay varias, se comprueba cuál
    permite alcanzar todas las aristas restantes. Si sobreviven dos,
    el orden no queda demostrado.
    """
    if not pasos:
        return "sin pasos", ()
    if len(set(pasos)) != len(pasos):
        return "paso repetido en el mismo sentido", ()
    grados = Counter()
    salen = defaultdict(set)
    for paso in pasos:
        a, b = extremos(paso)
        grados[a] += 1
        grados[b] -= 1
        salen[a].add(paso)
    inicio = [n for n, g in grados.items() if g == 1]
    if not any(grados.values()):
        return "circuito sin origen único", ()
    if sorted(g for g in grados.values() if g) != [-1, 1]:
        return "extremos incompatibles", ()
    actual = inicio[0]
    pendientes = set(pasos)
    cadena = []
    while pendientes:
        opciones = salen[actual]
        if len(opciones) > 1:
            opciones = {p for p in opciones if conectado(pendientes - {p}, extremos(p)[1])}
        if not opciones:
            return "desconectado", ()
        if len(opciones) != 1:
            return "más de un orden", ()
        paso = next(iter(opciones))
        salen[actual].remove(paso)
        pendientes.remove(paso)
        cadena.append(paso)
        actual = extremos(paso)[1]
    return "único", tuple(cadena)


def red(carpeta):
    anchos = {"iberico": 1668, "metrico": 1000, "estandar": 1435}
    tramos = {}
    referencias = set()
    for fichero in sorted((carpeta / "lines").glob("*.json")):
        ficha = json.loads(fichero.read_bytes())
        titular = ficha["line"]["id"]
        for feature in ficha["segment_features"]["features"]:
            clave = feature["id"]
            referencias.add(clave)
            linea, a, b = clave.split(":")
            if linea != titular:
                continue
            props = feature["properties"]
            if (a, b) != (props["from_node_id"], props["to_node_id"]) or clave in tramos:
                raise ValueError(f"Titular o sentido incoherente en {clave}")
            ancho = props["attributes"].get("gauge", {}).get("value", ficha["line"]["gauge_mm"])
            geo = feature["geometry"]
            if geo["type"] != "LineString" or len(geo["coordinates"]) < 2:
                raise ValueError(f"Geometría incompleta en {clave}")
            xy = geo["coordinates"]
            tramos[clave] = (str(anchos.get(ancho, ancho)), {a: xy[0], b: xy[-1]})
    if not referencias or set(tramos) != referencias:
        raise ValueError("Faltan tramos titulares")
    return tramos


def distancias(tramos, transiciones):
    for (nodo, a, b), conteo in sorted(transiciones.items()):
        g1, p1 = tramos[a]
        g2, p2 = tramos[b]
        x, y = proyectar(*p1[nodo])
        u, v = proyectar(*p2[nodo])
        yield (
            nodo,
            a,
            b,
            g1,
            g2,
            ((x - u) ** 2 + (y - v) ** 2) ** 0.5,
            conteo[True],
            conteo[False],
        )


PENDIENTES = {
    ("aguja-plasencia-de-jalon", "cabanas-de-ebro"): 310,
    ("majarabique", "bif-san-jeronimo"): 311,
    ("bif-conxo", "bif-rio-sar"): 660,
    ("bif-granja-las-encinas", "bif-montijo-oeste-026"): 607,
    ("barcelona-sants", "l-hospitalet-de-llobregat"): 365,
}


def localizar(pasos):
    """Deriva primero los extremos sueltos. La clasificación solo los etiqueta."""
    grados = Counter()
    for a, b in map(extremos, pasos):
        grados[a] += 1
        grados[b] -= 1
    puntos = " ".join(f"{n} ({v:+d})" for n, v in sorted(grados.items()) if v)
    notas = [f"#{num}" for (a, b), num in PENDIENTES.items() if grados[a] * grados[b] == -1]
    return puntos, " ".join(notas) or "sin asignar"


def auditar(tramos, viajes):
    transiciones = defaultdict(Counter)
    avisos = Counter()
    general = Counter()
    for (empresa, numero, _), ofertas in viajes.items():
        if len(ofertas) != 1:
            avisos[empresa, numero, "más de una oferta", "", "sin asignar"] += 1
            continue
        pasos = ofertas[0]["pasos"] or []
        if any(s not in tramos for s, _, _ in pasos):
            raise ValueError("Un paso de tren carece de geometría")
        if any(k is None or t == "indeterminado" for _, k, t in pasos):
            avisos[empresa, numero, "sin sentido inequívoco", "", "sin asignar"] += 1
            continue
        estado, camino = ordenar(tuple(sorted((s, k) for s, k, _ in pasos)))
        if not camino:
            avisos[empresa, numero, estado, *localizar((s, k) for s, k, _ in pasos)] += 1
            continue
        general["caminos_únicos"] += 1
        for antes, despues in pairwise(camino):
            if antes[0] == despues[0]:
                general["inversiones_sobre_el_mismo_tramo"] += 1
                continue
            nodo = extremos(antes)[1]
            if nodo != extremos(despues)[0]:
                raise ValueError("Extremos incompatibles")
            a, b = sorted((antes[0], despues[0]))
            transiciones[nodo, a, b][antes[0] == a] += 1
    general["combinaciones_de_operador_número_y_día"] = len(viajes)
    general["tramos_titulares"] = len(tramos)
    general["pendientes_de_ordenar"] = sum(avisos.values())
    general["transiciones_distintas"] = len(transiciones)
    general["transiciones_en_ambos_sentidos"] = sum(len(c) == 2 for c in transiciones.values())
    filas = sorted(distancias(tramos, transiciones), key=lambda r: (-r[5], r[:3]))
    general["extremos_coincidentes"] = sum(row[5] == 0 for row in filas)
    general["extremos_distintos"] = sum(row[5] > 0 for row in filas)
    general["nodos_con_extremos_distintos"] = len({row[0] for row in filas if row[5] > 0})
    for clave, cantidad in avisos.items():
        general["pendientes " + clave[-1]] += cantidad
    return general, filas, avisos


def tabla(destino, cabecera, filas):
    with destino.open("w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f, delimiter="\t", lineterminator="\n", quoting=csv.QUOTE_ALL)
        writer.writerow(cabecera.split())
        writer.writerows(filas)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--datos", type=Path, required=True)
    parser.add_argument("--viajes", type=Path, required=True)
    parser.add_argument("--salida", type=Path, required=True)
    args = parser.parse_args()
    cobertura = json.loads((args.datos / "coverage.json").read_bytes())
    viajes, errores = load_services(args.viajes, declared(cobertura))
    if errores:
        raise ValueError(f"Resolver {sum(errores.values())} incidencias de la carga")
    general, filas, avisos = auditar(red(args.datos), viajes)
    args.salida.mkdir(parents=True, exist_ok=True)
    tabla(
        args.salida / "transiciones.tsv",
        "nodo tramo_a tramo_b ancho_a ancho_b separación_m pasos_A_B pasos_B_A",
        ((*f[:5], f"{f[5]:.3f}", *f[6:]) for f in filas),
    )
    tabla(
        args.salida / "pendientes.tsv",
        "operador número motivo saldos incidencia días",
        ((*k, v) for k, v in sorted(avisos.items())),
    )
    print(json.dumps(general, ensure_ascii=False, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
