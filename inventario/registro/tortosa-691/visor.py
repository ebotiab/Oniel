"""Cruza horas del visor de Renfe con el cuadro impreso y los horarios, sin inferir identidades."""

import argparse
import csv
import hashlib
import json
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from comparar import (
    EDICION_23,
    INICIO,
    PAREJAS,
    PARTES,
    A,
    T,
    U,
    V,
    edicion_22,
    edicion_23,
    extraer,
    filas,
    fuente,
)

ORIGEN = "https://tiempo-real.largorecorrido.renfe.com/renfe-visor/trenesConEstacionesLD.json"
ZONA = ZoneInfo("Europe/Madrid")
CANDIDATOS = {
    valor: clave
    for clave, valor in PAREJAS.items()
    if valor.startswith("14") or valor in {"18093", "18096"}
}


def dia_consulta(hasta):
    if hasta.utcoffset() is None:
        raise ValueError("Se necesita el huso horario de la última consulta")
    dia = hasta.astimezone(ZONA).date()
    if dia not in {INICIO, EDICION_23}:
        raise ValueError(f"No se ha contrastado la edición del {dia}")
    return dia


def mensajes(origen, hasta):
    dia = dia_consulta(hasta)
    vistos = set()
    for path in sorted(origen.glob(f"pasos-ld-{dia:%Y%m%d}-*.json")):
        fecha = datetime.strptime(path.stem[9:], "%Y%m%d-%H%M%S").replace(tzinfo=ZONA)
        if fecha > hasta:
            continue
        meta = json.loads(path.with_suffix(".json.meta").read_bytes())
        if meta["url"] != ORIGEN:
            raise ValueError(f"No se puede cotejar {path.name}")
        raw = path.read_bytes()
        digest = hashlib.sha256(raw).hexdigest()
        if digest != meta["sha256"]:
            raise ValueError(f"Ha cambiado {path.name}")
        if meta["exit"] or not meta["status"].startswith("200 "):
            if meta["exit"] or not meta["status"].startswith("503 "):
                raise ValueError(f"Revisar el error de {path.name}")
            yield (fecha.isoformat(), "HTTP 503", digest), []
            continue
        if digest in vistos:
            continue
        vistos.add(digest)
        data = json.loads(raw)
        if datetime.fromisoformat(data["fechaActualizacion"]).date() != dia:
            raise ValueError("Fecha distinta en la fuente")
        yield (fecha.isoformat(), data["fechaActualizacion"], digest), data["trenes"]


def anteriores(origen):
    """Última observación del 22, con la huella ya publicada."""
    with Path(__file__).with_name("consultas.tsv").open() as archivo:
        ultima = list(csv.DictReader(archivo, delimiter="\t"))[-1]
    fecha = datetime.fromisoformat(ultima["consulta_madrid"])
    if dia_consulta(fecha) != INICIO:
        raise ValueError("Se necesita el último mensaje del día anterior")
    ruta = origen / f"pasos-ld-{fecha:%Y%m%d-%H%M%S}.json"
    datos = ruta.read_bytes()
    if hashlib.sha256(datos).hexdigest() != ultima["sha256"]:
        raise ValueError(f"No se puede cotejar {ruta.name}")
    return {t["idTren"]: t for t in json.loads(datos)["trenes"] if t["idTren"] in CANDIDATOS}


def continuaciones(previos, trenes):
    """Solo persisten los registros sin cambio y sin hueco entre observaciones válidas."""
    return {t["idTren"]: t for t in trenes if previos.get(t["idTren"]) == t}


def salidas(numero, estaciones):
    # Dos mensajes con el mismo número pueden referirse a partes distintas del trayecto.
    ids = [e["p"] for e in estaciones]
    if T not in ids or ids.count(T) != 1:
        return
    indice = ids.index(T)
    for pos, entry in enumerate(estaciones):
        codigo = entry["p"]
        if codigo not in {A, U, V, "71700"} or pos == len(ids) - 1:
            continue
        if codigo == A and numero in {"18093", "18096"}:
            visita = "primera" if pos < indice else "segunda"
        else:
            visita = "única"
        yield (numero, codigo, visita), entry["hs"]


def horarios(pdf, dia):
    calendario = filas(pdf)
    if dia == EDICION_23:
        original, regional = edicion_23()
    elif dia == INICIO:
        original, regional = edicion_22()
    else:
        raise ValueError(f"No se ha contrastado la edición del {dia}")
    renfe = fuente("renfe", original, set(CANDIDATOS))
    local = fuente("rodalies", regional, set(PARTES.values()))
    for numero, papel in CANDIDATOS.items():
        paradas = extraer(renfe, local, dia, numero)
        if not paradas:
            continue
        ids = [s for s, _ in paradas]
        if ids.count(T) != 1:
            raise ValueError(f"Revisar el paso por Tortosa de {numero}")
        for pos, ((codigo, gtfs), impreso) in enumerate(
            zip(paradas, calendario[papel], strict=True)
        ):
            if codigo not in {A, U, V, "71700"}:
                continue
            if (numero == "18093" or ids[0] == T) and codigo == V:
                continue  # El cuadro da la llegada a Vinaròs en ese sentido.
            if codigo == A and numero in {"18093", "18096"}:
                visita = "primera" if pos < ids.index(T) else "segunda"
            else:
                visita = "única"
            yield (numero, codigo, visita), (papel, impreso, gtfs)


def dictamen(papel, gtfs, visor):
    if not visor:
        return "sin contraste"
    if len(visor) > 1:
        return "varias horas en el visor"
    if papel == gtfs and papel in visor:
        return "tres horas iguales"
    if papel in visor:
        return "coincide con el cuadro"
    if gtfs in visor:
        return "coincide con el GTFS"
    return "hora distinta de ambos"


def escribir(destino, cabecera, filas):
    with destino.open("x", encoding="utf-8", newline="") as f:
        writer = csv.writer(f, delimiter="\t", lineterminator="\n")
        writer.writerow(cabecera.split())
        writer.writerows(filas)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("consultas", type=Path)
    parser.add_argument("cuadro", type=Path)
    parser.add_argument("salida", type=Path)
    parser.add_argument("--hasta", type=datetime.fromisoformat, required=True)
    arg = parser.parse_args()
    base = dict(horarios(arg.cuadro, dia_consulta(arg.hasta)))
    observadas = defaultdict(lambda: defaultdict(set))
    fuentes = []
    arrastres = []
    hoy = dia_consulta(arg.hasta)
    previos = anteriores(arg.consultas) if hoy == EDICION_23 else {}
    for referencia, trenes in mensajes(arg.consultas, arg.hasta):
        fuentes.append(referencia)
        if referencia[1].startswith("HTTP "):
            continue
        previos = continuaciones(previos, trenes)
        for t in trenes:
            n = t["idTren"]
            if n in previos:
                arrastres.append((referencia[0], n, referencia[2]))
                continue
            if n not in CANDIDATOS:
                continue
            for key, hs in salidas(n, t["estaciones"]):
                if key in base:
                    observadas[key][hs].add(referencia[0])
    if not fuentes or not observadas:
        raise ValueError("Falta la muestra del visor")
    salida = []
    for clave, (num, papel, gtfs) in sorted(base.items()):
        visitas = observadas[clave]
        estado = dictamen(papel, gtfs, visitas)
        for hora in sorted(visitas) or [""]:
            horas = sorted(visitas.get(hora, []))
            limites = (horas[0], horas[-1]) if horas else ("", "")
            salida.append((*clave, num, papel, gtfs, hora, estado, *limites, len(horas)))
    arg.salida.mkdir()
    if hoy == EDICION_23:
        escribir(arg.salida / "continuaciones.tsv", "consulta_madrid tren sha256", arrastres)
    escribir(arg.salida / "consultas.tsv", "consulta_madrid actualización_origen sha256", fuentes)
    escribir(
        arg.salida / "salidas.tsv",
        "tren estación visita número_cuadro cuadro GTFS visor dictamen primera última respuestas",
        salida,
    )


if __name__ == "__main__":
    main()
