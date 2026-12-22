"""Cotejar observaciones, tramos y billetes en el volcado local de horarios."""

import argparse
import csv
import gzip
import json
from collections import Counter
from pathlib import Path

ALTERNATIVAS = {
    "variante-olloniego": "padrun-sur:padrun-norte",
    "villallana-ujo": "desvio-villallana:ujo-sur",
}


def comprobar(observaciones, volcado):
    with observaciones.open(encoding="utf-8") as f:
        posiciones = list(csv.DictReader(f, delimiter="\t"))
    esperados = {}
    pendientes = []
    for r in posiciones:
        k = r["ficha"], r["fecha"], r["tren"]
        if r["control"] == "sin horario":
            pendientes.append(k)
            continue
        if k in esperados or r["control"] not in {"ya registrado", "candidato"}:
            raise ValueError(f"Revisar el paso {k}")
        esperados[k] = r
    if len(esperados) != 38 or len(pendientes) != 3 or len(set(pendientes)) != 3:
        raise ValueError("Revisar el inventario de posiciones")
    reales = {}
    billetes = {}
    with (
        gzip.open(volcado, "rt", encoding="utf-8")
        if volcado.suffix == ".gz"
        else volcado.open(encoding="utf-8")
    ) as f:
        for line in f:
            servicio = json.loads(line)
            if servicio["operador"] != "renfe":
                continue
            tramos = servicio["pasos"] or []
            for clave, sentido, _ in tramos:
                via, resto = clave.split(":", 1)
                if via not in ALTERNATIVAS:
                    continue
                if sentido or resto != ALTERNATIVAS[via]:
                    raise ValueError("Trazado o sentido distinto en " + clave)
                if any(t[0] == "leon-oviedo-gijon:" + resto for t in tramos):
                    raise ValueError("El tren también usa la vía directa")
                for dia in servicio["días"]:
                    if not "2026-12-15" <= dia <= "2026-12-20":
                        continue
                    numero = servicio["número"]
                    k = via, dia, "04190" if numero == "37190" else numero
                    destino = billetes if numero == "37190" else reales
                    if k in destino or k not in esperados:
                        raise ValueError(f"Paso repetido o sin respaldo {k}")
                    calls = [c[0] for c in servicio["paradas"]]
                    a, b = esperados[k]["entre_paradas"].split()
                    if (a, b) not in zip(calls, calls[1:], strict=False):
                        raise ValueError(f"No se localiza el paso entre paradas {k}")
                    destino[k] = servicio["edición"]
    if set(reales) != set(esperados):
        raise ValueError(f"Faltan {sorted(set(esperados) - set(reales))}")
    if set(billetes) != {("villallana-ujo", f"2026-12-{d}", "04190") for d in (19, 20)} or any(
        reales[k] != v for k, v in billetes.items()
    ):
        raise ValueError("No coinciden las plazas del 37190 con el 04190")
    return {
        "pasos": len(reales),
        "por_trazado": {
            k: dict(sorted(Counter(d for via, d, _ in reales if via == k).items()))
            for k in ALTERNATIVAS
        },
        "ediciones": dict(sorted(Counter(reales.values()).items())),
        "viajes_adicionales": len(
            {k[1:] for k, r in esperados.items() if r["control"] == "candidato"}
        ),
        "pasos_adicionales": sum(r["control"] == "candidato" for r in esperados.values()),
        "plazas_regionales": [d for _, d, _ in sorted(billetes)],
        "sin_horario": sorted(pendientes),
    }


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("observaciones", type=Path)
    cli.add_argument("volcado", type=Path)
    args = cli.parse_args()
    print(json.dumps(comprobar(args.observaciones, args.volcado), indent=2, ensure_ascii=False))
