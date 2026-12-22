"""Contrasta dos entregas de Ouigo por tren, fecha y parada, sin usar el visor."""

import argparse
import csv
import hashlib
import io
import json
import zipfile
from collections import Counter, defaultdict
from datetime import date, timedelta
from pathlib import Path

CORTE = date(2026, 12, 22)
DIAS = "monday tuesday wednesday thursday friday saturday sunday".split()
ORIGINAL = "5e24e4bfbc1c4b40c8ef7e6f7e71b772481e7966bb526a7ca4e8b124e443de4a"


def filas(z, tabla):
    with z.open(tabla + ".txt") as f:
        return list(csv.DictReader(io.TextIOWrapper(f, encoding="utf-8-sig")))


def calendario(z):
    fechas = {}
    for row in filas(z, "calendar"):
        clave = row["service_id"]
        a, b = [date.fromisoformat(row[k]) for k in ("start_date", "end_date")]
        if clave in fechas or b < a or any(row[k] not in ("0", "1") for k in DIAS):
            raise ValueError(f"Calendario inválido {clave}")
        dias = set()
        while a <= b:
            if row[DIAS[a.weekday()]] == "1":
                dias.add(a)
            a += timedelta(days=1)
        fechas[clave] = dias
    cambios = set()
    for r in filas(z, "calendar_dates"):
        clave = r["service_id"]
        d = date.fromisoformat(r["date"])
        if (clave, d) in cambios:
            raise ValueError(f"Excepción repetida {clave} {d}")
        cambios.add((clave, d))
        dias = fechas.setdefault(clave, set())
        if r["exception_type"] == "1":
            dias.add(d)
        elif r["exception_type"] == "2":
            dias.discard(d)
        else:
            raise ValueError(f"Excepción desconocida {clave} {d}")
    return fechas


def circulaciones(f):
    with zipfile.ZipFile(f) as z:
        if z.testzip() is not None:
            raise ValueError("ZIP dañado")
        if {r["agency_id"] for r in filas(z, "agency")} != {"3780"}:
            raise ValueError("Revisar el operador")
        dias = calendario(z)
        rutas = {r["route_id"] for r in filas(z, "routes")}
        estaciones = {r["stop_id"] for r in filas(z, "stops")}
        trenes = filas(z, "trips")
        llamadas = defaultdict(list)
        for r in filas(z, "stop_times"):
            if r["stop_id"] not in estaciones:
                raise ValueError("Parada desconocida")
            llamadas[r["trip_id"]].append(
                (
                    int(r["stop_sequence"]),
                    r["stop_id"],
                    r["arrival_time"],
                    r["departure_time"],
                    r.get("pickup_type") or "0",
                    r.get("drop_off_type") or "0",
                )
            )
        if len(trenes) != len(llamadas) or {r["trip_id"] for r in trenes} != set(llamadas):
            raise ValueError("Faltan viajes o paradas")
        oferta = Counter()
        for row in trenes:
            stops = sorted(llamadas[row["trip_id"]])
            if len(stops) < 2 or len({s[0] for s in stops}) != len(stops):
                raise ValueError("Secuencia incorrecta")
            if row["route_id"] not in rutas or not dias.get(row["service_id"]):
                raise ValueError("Ruta o calendario sin respaldo")
            for d in dias[row["service_id"]]:
                oferta[d, row["trip_short_name"], tuple(s[1:] for s in stops)] += 1
    if max(oferta.values()) != 1:
        raise ValueError("Hay servicios duplicados")
    informe = {
        "sha256": hashlib.sha256(f.read_bytes()).hexdigest(),
        "estaciones": len(estaciones),
        "rutas": len(rutas),
        "viajes": len(trenes),
        "fechas_activas": len({k[0] for k in oferta}),
        "primer_día": str(min(k[0] for k in oferta)),
        "último_día": str(max(k[0] for k in oferta)),
        "circulaciones": len(oferta),
        "desde_el_corte": sum(k[0] >= CORTE for k in oferta),
        "día_del_corte": sum(k[0] == CORTE for k in oferta),
        "por_mes": dict(sorted(Counter(k[0].strftime("%Y-%m") for k in oferta).items())),
    }
    return oferta, informe


def cotejar(archivo, copia):
    a, ma = circulaciones(archivo)
    b, mb = circulaciones(copia)
    if ma["sha256"] != ORIGINAL:
        raise ValueError(
            "La fecha de esta comparación requiere el original archivado el 21 de diciembre"
        )
    return {
        "corte": str(CORTE),
        "archivo": ma,
        "contraste": mb,
        "solo_en_archivo": sum((a - b).values()),
        "solo_en_contraste": sum((b - a).values()),
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("archivo", type=Path)
    p.add_argument("contraste", type=Path)
    args = p.parse_args()
    print(json.dumps(cotejar(args.archivo, args.contraste), ensure_ascii=False, indent=2))
