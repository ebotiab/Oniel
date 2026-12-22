"""Comprobar el 04515 del 22 de diciembre con las filas originales de Renfe."""

import gzip
import hashlib
import json
import sys
from datetime import date, datetime
from itertools import pairwise
from pathlib import Path

CARPETA = Path(__file__).resolve().parent
RAIZ = CARPETA.parents[2]
sys.path.insert(0, str(RAIZ))
import conxo  # noqa: E402
from horarios import read_trains  # noqa: E402

NUMERO = "04515"
DIA = date(2026, 12, 22)
ARCHIVO = "renfe-04515_2026-12-22.json.gz"
EDICION = "google_transit_av_ld_md_2026-12-22.zip"


def leer():
    b = gzip.decompress((CARPETA / ARCHIVO).read_bytes())
    if (
        hashlib.sha256(b).hexdigest()
        != "f58d28c7a653b14fa0907509271b3eac02d6bac3df38ec251067615d54afdd1f"
    ):
        raise ValueError("El extracto de Renfe ha cambiado")
    ruta = RAIZ / "registro" / "renfe-20261222" / "originales" / EDICION
    if (
        hashlib.sha256(ruta.read_bytes()).hexdigest()
        != "a83acae490ceb152d58da573d56558cc31be3d94bcd46dce9c99ab665e2c402e"
    ):
        raise ValueError("Revisar el GTFS del 22 de diciembre")
    datos = json.loads(b)
    trenes, _, _ = read_trains("renfe", ruta)
    (tren,) = (t for t in trenes if t.number == NUMERO and DIA in t.dates)
    ((a, b),) = ((s, t) for s, t in pairwise(tren.calls) if (s.stop, t.stop) == ("22100", "23008"))
    if (a.departure, b.arrival) != (49320, 52740):
        raise ValueError("Han cambiado las horas de Ourense o Vilagarcía")
    return datos, tren


def horario(valor):
    return datetime.fromtimestamp(int(valor), conxo.ZONA).isoformat()


def revisar():
    datos, tren = leer()
    actual = datos["actualizacion"]["mensaje"]["tripUpdate"]
    (aviso,) = (a for a in actual["stopTimeUpdate"] if a["stopId"] == "23008")
    demora = aviso["arrival"]["delay"]
    if demora != 2340 or actual["delay"] != demora or actual["trip"]["tripId"] != tren.trip:
        raise ValueError("No corresponde al mismo viaje o ha cambiado el aviso")
    ejes, arbol = conxo.catalogo()
    claves = list(ejes)
    posiciones = []
    cabeceras = {}
    for dato in datos["ubicaciones"]["registros"]:
        fila = dato["posicion"]
        vehiculo = fila["vehicle"]
        consulta = datetime.fromisoformat(dato["consulta"])
        if (
            consulta.date() != DIA
            or fila["id"] != "VP_" + NUMERO
            or vehiculo["trip"]["tripId"] != tren.trip
            or vehiculo["stopId"] != "23008"
        ):
            raise ValueError("Posición ajena a la circulación")
        punto = vehiculo["position"]
        lugar = conxo.localizar(
            ejes, arbol, claves, {"lat": punto["latitude"], "lon": punto["longitude"]}
        )
        if lugar:
            cabeceras[consulta] = horario(dato["cabecera"]["timestamp"])
            posiciones.append((consulta, *lugar, tren.trip))
    paso = conxo.elegir(posiciones, NUMERO)
    if not paso:
        raise ValueError("No hay continuidad por la 842")
    viaje, a, b, c, distancia, margen = paso
    if (a.time().isoformat(), b.time().isoformat(), c.time().isoformat()) != (
        "14:54:55",
        "14:56:31",
        "14:56:55",
    ):
        raise ValueError("Revisar las observaciones en las dos ramas")
    print(viaje, a.isoformat(), b.isoformat(), c.isoformat(), distancia, margen)
    print("Cabecera de posición", cabeceras[b])
    print("Tiempo absoluto de llegada del aviso", horario(aviso["arrival"]["time"]))
    print("Demora comunicada en minutos", demora // 60)


if __name__ == "__main__":
    revisar()
