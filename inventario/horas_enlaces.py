"""Conciliar los relojes de las líneas que se unen sin inventar horas de paso.

Exportar la misma base de prueba con psql -XAtq -v ON_ERROR_STOP=1 -v con_horas=1
-f horarios_cargados.sql. La unidad es el viaje de la edición efectiva, no cada
día que se vende ni cada operador que utiliza la infraestructura. Las paradas
comerciales justifican la espera si coinciden estación, llegada y salida.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path

# El itinerario por Recoletos se representa en el nodo común de Atocha.
# Véanse la tabla de paradas de enlace-atocha-chamartin y el código 60000.
CODIGOS = {"madrid-puerta-de-atocha": {"60000", "18000"}}


def codigo_por_nodo(indice):
    codigos = defaultdict(set)
    for n in indice["nodes"]:
        if n.get("adif_code"):
            codigos[n["id"]].add(n["adif_code"])
    for nodo, equivalentes in CODIGOS.items():
        if nodo in codigos:
            codigos[nodo].update(equivalentes)
    return codigos


def cruces(viaje, codigos):
    """Solo se comparan una llegada y una salida inequívocas, en sentido de marcha."""
    by_node = defaultdict(list)
    for paso in viaje["pasos"] or []:
        if len(paso) != 5:
            raise ValueError("Faltan horas de paso. Exportar con -v con_horas=1")
        tramo, ascendente, clase, entrada, salida = paso
        linea, a, b = tramo.split(":")
        if ascendente is False:
            a, b = b, a
        if entrada is not None and salida is not None and entrada > salida:
            raise ValueError(f"Intervalo negativo en {tramo}")
        for nodo, llega, hora in [(a, False, entrada), (b, True, salida)]:
            by_node[nodo].append(
                (linea, tramo, llega if ascendente is not None else None, hora, clase)
            )
    for nodo, extremos in sorted(by_node.items()):
        if len({a[0] for a in extremos}) < 2:
            continue
        entrada = [a for a in extremos if a[2] is True]
        salida = [a for a in extremos if a[2] is False]
        base = {"nodo": nodo, "tramos": sorted(x[1] for x in extremos)}
        if len(extremos) > 2:
            yield base | {"estado": "varias visitas"}
            continue
        if len(entrada) != 1 or len(salida) != 1:
            yield base | {"estado": "sentido por revisar"}
            continue
        antes, despues = entrada[0], salida[0]
        llega, parte = antes[3], despues[3]
        base["tramos"] = [antes[1], despues[1]]
        if llega is None or parte is None:
            yield base | {"estado": "sin hora en el enlace"}
            continue
        diferencia = round(parte - llega, 3)
        # Se exige también la coincidencia de horas. Puede haber dos visitas a una estación.
        paradas = [p for p in viaje["paradas"] if p[0] in codigos.get(nodo, ())]
        if diferencia < 0:
            estado = "solape"
        elif any(p[1:3] == [llega, parte] for p in paradas):
            estado = "parada coincidente"
        elif diferencia > 0:
            estado = "intervalo por justificar"
        elif paradas:
            estado = "parada por contrastar"
        else:
            estado = "paso continuo"
        yield base | {
            "estado": estado,
            "diferencia_s": diferencia,
            "llegada_s": llega,
            "salida_s": parte,
            "tipo": [antes[4], despues[4]],
        }


def revisar(viajes, indice, desde):
    codigos = codigo_por_nodo(indice)
    resumen, por_nodo = Counter(), defaultdict(Counter)
    incidencias = []
    vistos = set()
    for viaje in viajes:
        dias = sorted(d for d in (viaje["días"] or []) if d >= desde)
        if not dias:
            continue
        clave = (viaje["edición"], viaje["viaje"])
        if clave in vistos or len(dias) != len(set(dias)):
            raise ValueError(f"Viaje o día repetido en {clave}")
        vistos.add(clave)
        for cruce in cruces(viaje, codigos):
            estado = cruce["estado"]
            resumen[estado] += 1
            por_nodo[cruce["nodo"]][estado] += 1
            if estado in ("parada coincidente", "paso continuo"):
                continue
            incidencias.append(
                {
                    **{k: viaje[k] for k in ("edición", "operador", "viaje", "número")},
                    "días": len(dias),
                    "primero": dias[0],
                    "último": dias[-1],
                    **cruce,
                }
            )
    if not vistos or not resumen:
        raise ValueError("Sin cruces de líneas para el periodo solicitado")
    return {
        "desde": desde,
        "viajes": len(vistos),
        "cruces": sum(resumen.values()),
        "resultados": dict(sorted(resumen.items())),
        "por_nodo": {k: dict(sorted(v.items())) for k, v in sorted(por_nodo.items())},
        "pendientes": sorted(
            incidencias, key=lambda p: (p["nodo"], p["número"], p["edición"], p["viaje"])
        ),
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--desde", type=date.fromisoformat, required=True)
    p.add_argument("--viajes", type=Path, required=True)
    p.add_argument("--indice", type=Path, required=True)
    p.add_argument("--salida", type=Path, required=True)
    p.add_argument("--exigir-continuidad", action="store_true")
    args = p.parse_args()
    with args.viajes.open(encoding="utf-8") as fp:
        informe = revisar(
            map(json.loads, fp), json.loads(args.indice.read_bytes()), args.desde.isoformat()
        )
    informe["huellas"] = {
        k: hashlib.sha256(f.read_bytes()).hexdigest()
        for k, f in (("viajes", args.viajes), ("índice", args.indice))
    }
    args.salida.mkdir(exist_ok=True, parents=True)
    pendientes = informe.pop("pendientes")
    for nombre, objeto in [("resumen", informe), ("pendientes", pendientes)]:
        (args.salida / f"{nombre}.json").write_text(
            json.dumps(objeto, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
    print(json.dumps(informe["resultados"], ensure_ascii=False))
    if args.exigir_continuidad and pendientes:
        raise SystemExit("Quedan cruces de líneas por conciliar")


if __name__ == "__main__":
    main()
