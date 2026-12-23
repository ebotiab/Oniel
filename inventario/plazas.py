"""Cruza billetes de Renfe con idéntico horario sin inferir un solo tren por coincidencia."""

import argparse
import csv
import json
from collections import Counter, defaultdict
from datetime import date
from itertools import combinations
from pathlib import Path

from horarios import ROOT, combine, read_trains

CORTE = date(2026, 12, 19)
EDICIONES = {
    CORTE: "originales/google_transit_av_ld_md_2026-12-19.zip",
    date(2026, 12, 23): "registro/renfe-20261223/originales/google_transit_av_ld_md_2026-12-23.zip",
}
# Pares de esta edición contrastados por corredor con las OSP. Hay otras
# coincidencias, por ejemplo, entre trenes acoplados que luego se separan.
PAJARES = {
    ("37071", "04071"): ("10600", "15410", 6),
    ("37121", "04121"): ("15100", "15410", 29),
    ("37190", "04190"): ("15410", "15100", 35),
    ("37321", "04221"): ("15100", "15211", 2),
}


EXTREMADURA = {
    ("37390", "00190"): ("35400", "37606", 29),
    ("37391", "00291"): ("37606", "35400", 22),
    ("37392", "00192"): ("35400", "37606", 37),
    ("37393", "00293"): ("37606", "35400", 22),
    ("37394", "00194"): ("35400", "37606", 28),
    ("37395", "00295"): ("37606", "35400", 28),
    ("37397", "00297"): ("37606", "35400", 7),
    ("37399", "00299"): ("37606", "35400", 15),
}
# EV02 del cuadro 161 de Transportes. El 34963 se reparte entre dos
# números de AVE en días disjuntos. Los demás casos siguen en revisión.
CALATAYUD = {
    ("34853", "03153"): ("70600", "04040", 37),
    ("34913", "03113"): ("70600", "04040", 12),
    ("34942", "03142"): ("04040", "70600", 37),
    ("34943", "03143"): ("70600", "04040", 31),
    ("34963", "03063"): ("70600", "04040", 18),
    ("34963", "03263"): ("70600", "04040", 5),
    ("34982", "03182"): ("04040", "70600", 31),
}
# El aviso de obras de Renfe identifica los dos billetes de Regional
# que se venden en el tren entre Barcelona y Bilbao.
MIRANDA = {
    ("37437", "00437"): ("11200", "04040", 37),
    ("37438", "00438"): ("04040", "11200", 37),
}
# Renfe agrupa las dos ofertas, una a cada lado de Valladolid, con
# el número de la circulación en los cuadros de los días 10, 11, 12 y 17.
SALAMANCA = {
    ("37431", "00631"): ("30100", "10600", 37),
    ("37432", "00632"): ("10600", "30100", 37),
    ("37631", "00631"): ("10600", "11200", 37),
    ("37632", "00632"): ("11200", "10600", 37),
}
PARADAS_SALAMANCA = {"37431": 6, "37432": 7, "37631": 3, "37632": 3}
# Números agrupados por Renfe en los cuadros del 10, 12 y 17 de noviembre.
# La marca corresponde al horario contrastado de diciembre.
GALICIA = {
    ("34154", "04154"): ("31412", "22100", 28),
    ("34295", "04295"): ("22100", "31412", 28),
    ("34314", "04314"): ("31412", "22100", 28),
    ("34334", "04334"): ("31412", "22100", 20),
    ("34345", "04345"): ("22100", "31412", 76),
    ("34364", "04364"): ("31412", "22100", 22),
    ("34375", "04375"): ("22100", "31412", 28),
    ("34395", "04395"): ("22100", "31412", 28),
    ("34404", "04404"): ("31412", "22100", 17),
    ("34405", "04405"): ("22100", "31412", 28),
    ("34475", "04475"): ("22100", "31400", 28),
}
AVLO_GALICIA = {"04154", "04295", "04334", "04405"}
DOCUMENTADAS = PAJARES | EXTREMADURA | CALATAYUD | MIRANDA | SALAMANCA | GALICIA


def solapes(trains, start):
    """Todos los trayectos del billete corto deben coincidir, incluidos los intermedios."""
    edges = defaultdict(list)
    for i, t in enumerate(trains):
        for k, (a, b) in enumerate(zip(t.calls, t.calls[1:], strict=False)):
            edges[a.stop, a.departure, b.stop, b.arrival].append((i, k))
    shared = defaultdict(set)
    for entries in edges.values():
        for (i, k), (j, m) in combinations(entries, 2):
            if trains[i].number == trains[j].number:
                continue
            if len(trains[i].calls) > len(trains[j].calls):
                i, k, j, m = j, m, i, k
            shared[i, j, m - k].add(k)
    output = defaultdict(set)
    for (i, j, shift), indices in shared.items():
        a, b = trains[i], trains[j]
        if len(indices) != len(a.calls) - 1:
            continue
        if b.sequence[shift : shift + len(a.calls)] != a.sequence:
            raise ValueError(f"Secuencia incoherente {a.trip} {b.trip}")
        days = {d for d in a.dates & b.dates if d >= start}
        if days:
            key = (
                a.number,
                a.label,
                b.number,
                b.label,
                a.sequence[0],
                a.sequence[-1],
                len(a.sequence),
            )
            output[key].update(days)
    return dict(output)


def importados(path):
    numbers = defaultdict(set)
    with path.open(encoding="utf-8") as source:
        for line in source:
            row = json.loads(line)
            if row["operador"] == "renfe":
                numbers[row["número"]].update(map(date.fromisoformat, row["días"]))
    return numbers


# Billetes regionales sin venta el 3 de enero (37121) y del 1 al 3 (37190).
RETIRADAS = {date(2026, 12, 23): {("37121", "04121"): 1, ("37190", "04190"): 3}}


def recuentos_previos(corte):
    """Días que la edición del 19 da a cada pareja desde el nuevo corte.

    Se descuentan los billetes que Renfe retira en la edición posterior. El AVLO sigue.
    """
    with (ROOT / "criterios/plazas-20261219.tsv").open(encoding="utf-8") as source:
        filas = [r for r in csv.DictReader(source, delimiter="\t") if r["estado"] != "revisar"]
    recuentos = Counter()
    for r in filas:
        recuentos[r["número"], r["otro"]] += sum(
            date.fromisoformat(d) >= corte for d in r["fechas"].split(",")
        )
    for pareja, dias in RETIRADAS.get(corte, {}).items():
        recuentos[pareja] -= dias
    return recuentos


def informe(pairs, numbers, recuentos=None):
    checked = Counter()
    usados = defaultdict(set)
    for key, days in sorted(pairs.items()):
        code, product, other, service, first, last, _ = key
        common = days & numbers.get(code, set()) & numbers.get(other, set())
        state = "revisar"
        if (code, other) in DOCUMENTADAS:
            galicia = (code, other) in GALICIA
            avant = (code, other) in CALATAYUD or galicia
            marca = "AVLO" if other in AVLO_GALICIA else "AVE"
            comercial = "AVLO" if other in {"04121", "04190"} else "Intercity"
            if (
                (first, last) != (DOCUMENTADAS[code, other][:2])
                or product != ("AVANT" if avant else "Regional")
                or service != (marca if avant else comercial)
                or (avant and key[6] != (3 if galicia and code != "34475" else 2))
                or ((code, other) in MIRANDA and key[6] != 7)
                or ((code, other) in SALAMANCA and key[6] != PARADAS_SALAMANCA[code])
            ):
                raise ValueError(f"Ha cambiado el servicio de {code}")
            if common != days:
                raise ValueError(f"Faltan billetes en el inventario importado de {code}")
            state = (
                "plazas documentadas #604"
                if (code, other) in EXTREMADURA
                else "plazas documentadas #594"
            )
            if avant:
                state = "plazas documentadas #710" if galicia else "plazas documentadas #671"
            if (code, other) in MIRANDA:
                state = "plazas documentadas #676"
            if (code, other) in SALAMANCA:
                state = "plazas documentadas #698"
            if usados[code] & days:
                raise ValueError(f"Más de un tren asignado a {code} en la misma fecha")
            usados[code].update(days)
            checked[code, other] += len(common)
        yield (*key, len(days), len(common), state, ",".join(d.isoformat() for d in sorted(days)))
    for key, (_, _, original) in DOCUMENTADAS.items():
        count = original if recuentos is None else recuentos[key]
        if checked[key] != count:
            raise ValueError(f"Revisar el calendario de {key}: {checked[key]} de {count}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--viajes", type=Path, required=True)
    parser.add_argument("--salida", type=Path, required=True)
    parser.add_argument("--edición", type=date.fromisoformat, choices=EDICIONES, default=CORTE)
    args = parser.parse_args()
    corte = args.edición
    source = ROOT / EDICIONES[corte]
    trains, _, _ = read_trains("renfe", source)
    warnings = Counter()
    daily = combine([t for t in trains if max(t.dates) >= corte], warnings)
    pairs = solapes(daily, corte)
    recuentos = None if corte == CORTE else recuentos_previos(corte)
    rows = list(informe(pairs, importados(args.viajes), recuentos))
    with args.salida.open("w", encoding="utf-8", newline="") as out:
        writer = csv.writer(out, delimiter="\t", lineterminator="\n")
        writer.writerow(
            [
                "número",
                "producto",
                "otro",
                "servicio",
                "desde",
                "hasta",
                "paradas",
                "días",
                "ambos cargados",
                "estado",
                "fechas",
            ]
        )
        writer.writerows(rows)
    print(
        json.dumps(
            {
                "pares_y_recorridos": len(rows),
                "días": sum(row[7] for row in rows),
                "con_ambos": sum(row[8] for row in rows),
                "por_estado": dict(Counter(row[9] for row in rows)),
                "avisos_de_unión": dict(warnings),
            },
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()
