"""Comparar dos ediciones de Moveuskadi por circulación y día de salida."""

import hashlib
import json
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path
from zipfile import ZipFile

from contraste_euskotren import clase, epoca, filas, intervalo, paradas, saltos, tabla
from contraste_fgv import calendario
from cortos_e1 import SERVICIOS

BASE = Path(__file__).resolve().parent
PREVIA = BASE.parent / "moveuskadi-20261222"
PROGRAMADOS = {date(2027, 1, n) for n in (4, 5, 6, 7)}
REYES = date(2027, 1, 6)
DIRECTO = "ES:Euskotren:Journey:15791310:"


def original(directorio):
    meta = json.loads((directorio / "fuentes.json").read_bytes())["euskotren"]
    fichero = (directorio if directorio == PREVIA else BASE.parents[1]) / meta["fichero"]
    if hashlib.sha256(fichero.read_bytes()).hexdigest() != meta["sha256"]:
        raise ValueError(f"Ha cambiado el original {fichero.name}")
    return fichero


def grupo(linea, viaje, dias, pasos):
    nombres = tuple(p[2] for p in pasos)
    par = nombres[0], nombres[-1]
    if linea == "FCC" and par == ("Matiko-Bilbao", "Hendaia"):
        if (viaje, dias, len(pasos)) != (DIRECTO, {date(2027, 1, 2)}, 60):
            raise ValueError("Revisar el servicio especial a Hendaia")
        return "frontera"
    tipo = clase(linea, *par)[0]
    if tipo == "revisar":
        patron, minutos, _ = SERVICIOS[par]
        if patron != nombres or " ".join(p[-1][:5] for p in pasos) != minutos:
            raise ValueError(f"Nuevo recorrido corto {par}")
        return "corto"
    return tipo


def leer(fichero):
    with ZipFile(fichero) as z:
        (info,) = filas(z, "feed_info")
        inicio, fin = epoca(info)
        vias = tabla(z, "routes", "route_id")
        estaciones = tabla(z, "stops", "stop_id")
        trenes = tabla(z, "trips", "trip_id")
        fechas = calendario(tabla(z, "calendar", "service_id").values(), filas(z, "calendar_dates"))
        citas = defaultdict(list)
        for t in filas(z, "stop_times"):
            if t["trip_id"] not in trenes:
                raise ValueError("Parada sin viaje")
            citas[t["trip_id"]].append(t)
    casos = Counter()
    for viaje, t in trenes.items():
        ruta = vias[t["route_id"]]
        linea = ruta["route_short_name"]
        dias = fechas[t["service_id"]]
        if not dias:
            continue
        pasos = paradas(citas[viaje], estaciones)
        tipo = grupo(linea, viaje, dias, pasos)
        if tipo == "excluido" and linea != "E1":
            continue
        if ruta["route_type"] != "2" or linea not in {"E1", "FCC"}:
            raise ValueError("Medio o marca sin contrastar")
        if tipo != "excluido":
            if saltos(pasos) not in ([], [("Zumaia", "Deba", 2)]):
                raise ValueError("Nuevo salto en la secuencia de paradas")
            if any(
                fila.get(k, "") not in ("", "0")
                for fila in citas[viaje]
                for k in ("pickup_type", "drop_off_type")
            ):
                raise ValueError("Cambian los permisos de subida o bajada")
        for dia in dias:
            if inicio <= dia <= fin:
                casos[dia, tipo, tuple(pasos)] += 1
    return (inicio, fin), casos


def analizar(anterior, actual):
    (desde, hasta), viejo = anterior
    (inicio, fin), nuevo = actual
    assert (desde, inicio, hasta, fin) == (
        date(2026, 12, 22),
        date(2026, 12, 23),
        date(2027, 1, 31),
        date(2027, 1, 31),
    )
    previo = Counter({k: n for k, n in viejo.items() if inicio <= k[0] <= fin})
    assert not previo - nuevo, "Se han retirado circulaciones del periodo común"
    altas = nuevo - previo
    assert {d for d, _, _ in altas} == PROGRAMADOS
    jornadas = defaultdict(Counter)
    por_fecha = defaultdict(Counter)
    for (dia, tipo, ps), n in nuevo.items():
        por_fecha[dia][tipo] += n
        if tipo != "excluido":
            jornadas[dia][tipo, ps] += n
            if saltos(ps):
                por_fecha[dia]["salto de Arroa"] += n
    assert sum(c["frontera"] for c in por_fecha.values()) == 1
    detalle = {}
    for d in sorted(PROGRAMADOS):
        assert not any(clave[0] == d for clave in previo)
        assert jornadas[d] == jornadas[date(2026, 12, 28)]
        assert all(
            (tipo, ps) in jornadas[d] for dia, tipo, ps in altas if dia == d and tipo != "excluido"
        )
        detalle[str(d)] = dict(sorted(por_fecha[d].items()))
    huecos = [d for d in intervalo(inicio, fin) if not jornadas[d]]
    assert len(huecos) == 16 and not any(d.weekday() >= 5 for d in huecos)
    return {
        "desde": str(inicio),
        "hasta": str(fin),
        "días con altas": detalle,
        "días sin regional en el fichero": list(map(str, huecos)),
        "trenes-día regionales, incluidos los cortos y el internacional": sum(
            sum(v.values()) for v in jornadas.values()
        ),
        "trenes-día con salto de Arroa": sum(v["salto de Arroa"] for v in por_fecha.values()),
        "altas regionales, incluidos los cortos": sum(
            n for (_, tipo, _), n in altas.items() if tipo != "excluido"
        ),
        "altas de proximidad excluidas": sum(
            n for (_, tipo, _), n in altas.items() if tipo == "excluido"
        ),
        "oferta de festivo pendiente de aclarar": str(REYES),
    }


if __name__ == "__main__":
    print(
        json.dumps(
            analizar(leer(original(PREVIA)), leer(original(BASE))), ensure_ascii=False, indent=2
        )
    )
