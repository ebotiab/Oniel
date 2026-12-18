"""Paradas de los regionales de Bilbao cotejadas en las cuatro ofertas locales.

La C4 recoge también el recorrido por León y se solapa con la C1. Contar
por zona duplicaría trenes. Las ofertas sin paradas de Nochebuena y
Nochevieja se comprueban por separado.
"""

import argparse
import hashlib
import json
from collections import Counter
from datetime import date
from pathlib import Path

from costa_c6_c2 import leer_ofertas
from horarios import ROOT

NUMEROS = set("71851 71853 71855 71870 71872 71874 71876 71891".split())
LINEAS = {("60", "C4"), ("60", "C5"), ("62", "C3"), ("47", "C1")}
RECORTES = {date(2026, 12, 24), date(2026, 12, 31)}


def tramo(t, local, dia):
    """La C3 y la C5 se encuentran entre Gibaja y Karrantza."""
    llamadas = tuple(x for x in t.calls if x.stop != "05778")
    origen = llamadas[0].stop
    destino = llamadas[-1].stop
    if t.number in {"71876", "71891"}:
        if {origen, destino} != {"05803", "05451"}:
            raise ValueError(f"Revisar las cabeceras del regional de León {t.number} el {dia}")
        if local == "C4":
            return llamadas
        if local == "C1":
            i = next(j for j, x in enumerate(llamadas) if x.stop == "05753")
            return llamadas[: i + 1] if origen == "05803" else llamadas[i:]
    elif local in {"C3", "C5"}:
        if dia in RECORTES and t.number in {"71855", "71874"}:
            # El 71855 sale de Santander y termina en Marrón. El 71874
            # sale de Bilbao y termina en Karrantza. El otro tramo va vacío.
            if (origen, destino) != {"71855": ("14223", "05687"), "71874": ("05451", "05497")}[
                t.number
            ]:
                raise ValueError(f"Revisar el servicio corto {t.number} el {dia}")
            return llamadas if (local == "C3") == (t.number == "71855") else ()
        if {origen, destino} != {"14223", "05451"}:
            raise ValueError(f"Revisar las cabeceras del regional de Santander {t.number} el {dia}")
        pos = tuple(x.stop for x in llamadas)
        i, j = pos.index("05691"), pos.index("05497")
        if abs(i - j) != 1:
            raise ValueError(f"Revisar el paso de Cantabria a Bizkaia de {t.number} el {dia}")
        if local == "C3":
            return llamadas[: i + 1] if origen == "14223" else llamadas[i:]
        return llamadas[: j + 1] if origen == "05451" else llamadas[j:]
    raise ValueError(f"Revisar la relación entre {t.number} y {local} el {dia}")


def cotejo(cercanias: Path, regionales: Path):
    locales, trenes, inicio, fin = leer_ofertas(cercanias, regionales, NUMEROS, LINEAS)
    claves = {
        (n, d, k)
        for n, d in trenes
        for k in (("C1", "C4") if n in {"71876", "71891"} else ("C3", "C5"))
    }
    if set(locales) != claves:
        raise ValueError(f"Registros sin emparejar {claves ^ set(locales)}")
    compartidos = Counter()
    vacios = []
    diferencias = Counter()
    for (numero, dia, linea), secuencia in sorted(locales.items()):
        regional = tramo(trenes[numero, dia], linea, dia)
        if [x[0] for x in secuencia] != [c.stop for c in regional]:
            raise ValueError(f"Revisar las paradas de {numero} {linea} el {dia}")
        if not secuencia:
            vacios.append(dict(numero=numero, linea=linea, dia=dia.isoformat()))
            continue
        compartidos[numero, linea, len(secuencia)] += 1
        for (parada, llega, sale), r in zip(secuencia, regional, strict=True):
            for nombre, a, b in (("llegada", llega, r.arrival), ("salida", sale, r.departure)):
                if a != b:
                    diferencias[numero, linea, parada, nombre, a - b] += 1
    return dict(
        fuente="https://ssl.renfe.com/ftransit/Fichero_CER_FOMENTO/fomento_transit.zip",
        huella_cercanias=hashlib.sha256(cercanias.read_bytes()).hexdigest(),
        huella_regionales=hashlib.sha256(regionales.read_bytes()).hexdigest(),
        desde=inicio.isoformat(),
        hasta=fin.isoformat(),
        regionales_por_numero_y_dia=len(trenes),
        registros_locales=len(locales),
        sin_paradas=vacios,
        servicios_compartidos=[
            dict(numero=n, linea=linea, paradas=p, dias=d)
            for (n, linea, p), d in sorted(compartidos.items())
        ],
        diferencias_de_hora=[
            dict(numero=n, linea=linea, parada=p, tipo=t, desfase_s=s, dias=d)
            for (n, linea, p, t, s), d in sorted(diferencias.items())
        ],
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cercanias", type=Path)
    parser.add_argument(
        "--renfe", type=Path, default=ROOT / "originales/google_transit_av_ld_md_2026-12-18.zip"
    )
    args = parser.parse_args()
    print(json.dumps(cotejo(args.cercanias, args.renfe), ensure_ascii=False, indent=2))
