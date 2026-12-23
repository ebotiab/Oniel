"""Contrastar números y días de Renfe con sus paradas y permisos de viaje."""

from __future__ import annotations

import json
from collections import Counter
from dataclasses import asdict
from datetime import date
from pathlib import Path

from cotejo_diario_renfe import cargar


def detalle(anterior, nueva, corte):
    _, antes, _ = cargar(anterior)
    _, ahora, _ = cargar(nueva)
    nombres = {
        ident: fila["stop_name"]
        for archivo in [anterior, nueva]
        for ident, fila in nombres_estacion(archivo).items()
    }

    def paradas(entrada):
        return [
            {
                "producto": marca,
                "origen": nombres[lista[0].stop],
                "destino": nombres[lista[-1].stop],
                "paradas": [asdict(x) for x in lista],
            }
            for marca, lista in sorted(entrada.elements(), key=lambda x: (x[0], repr(x[1])))
        ]

    for clave in sorted(antes.keys() | ahora.keys()):
        dia, numero = clave
        previo, vigente = antes.get(clave, Counter()), ahora.get(clave, Counter())
        if dia < corte or previo == vigente:
            continue
        yield {
            "día": dia.isoformat(),
            "número": numero,
            "diferencia": "alta" if not previo else "baja" if not vigente else "cambio",
            "antes": paradas(previo),
            "ahora": paradas(vigente),
        }


def nombres_estacion(archivo):
    from zipfile import ZipFile

    from horarios import rows

    with ZipFile(archivo) as z:
        return {r["stop_id"]: r for r in rows(z, "stops")}


if __name__ == "__main__":
    ruta = Path(__file__).parent
    cambio = list(
        detalle(
            ruta.parent / "renfe-20261222/originales/google_transit_av_ld_md_2026-12-22.zip",
            ruta / "originales/google_transit_av_ld_md_2026-12-23.zip",
            date(2026, 12, 23),
        )
    )
    datos = json.loads((ruta / "medicion.json").read_text())["comparación_desde_el_corte"]
    assert Counter(c["diferencia"] for c in cambio) == datos["diferencias"]
    for numero, esperadas in datos["por_número"].items():
        assert Counter(c["diferencia"] for c in cambio if c["número"] == numero) == esperadas
    for dia, esperadas in datos["por_fecha"].items():
        assert Counter(c["diferencia"] for c in cambio if c["día"] == dia) == esperadas
    for cambio_diario in cambio:
        print(json.dumps(cambio_diario, ensure_ascii=False, separators=(",", ":")))
