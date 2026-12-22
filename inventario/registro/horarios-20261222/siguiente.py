"""Compara dos entregas de Ouigo separando el pasado y la oferta desde el corte."""

import argparse
import json
from collections import defaultdict
from pathlib import Path

from ouigo import CORTE, circulaciones


def contraste(anterior, siguiente):
    a, ma = circulaciones(anterior)
    b, mb = circulaciones(siguiente)

    def detalle(resta):
        fechas = defaultdict(list)
        for dia, numero, _ in sorted(resta):
            fechas[str(dia)].append(numero)
        return {
            "anteriores": sum(d < CORTE for d, _, _ in resta),
            "desde_el_corte": sum(d >= CORTE for d, _, _ in resta),
            "por_fecha": dict(fechas),
        }

    return {
        "corte": str(CORTE),
        "sha256_anterior": ma["sha256"],
        "entrega_siguiente": mb,
        "en_ambas_desde_el_corte": sum(d >= CORTE for d, _, _ in a & b),
        "solo_en_la_anterior": detalle(a - b),
        "solo_en_la_siguiente": detalle(b - a),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("anterior", type=Path)
    parser.add_argument("siguiente", type=Path)
    args = parser.parse_args()
    informe = contraste(args.anterior, args.siguiente)
    print(json.dumps(informe, ensure_ascii=False, indent=2))
    if any(
        informe[clave]["desde_el_corte"]
        for clave in ("solo_en_la_anterior", "solo_en_la_siguiente")
    ):
        raise SystemExit("Revisar las diferencias de servicio desde el corte")
