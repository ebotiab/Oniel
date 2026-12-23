"""Cruzar las llamadas de SIRI y GTFS-RT sin dar por atendida una parada anunciada."""

import csv
import gzip
import json
import re
import sys
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

BASE = Path(__file__).parent
DIA = date(2026, 12, 23)
ZONA = ZoneInfo("Europe/Madrid")
PORTBOU = {"71793150", "87785956"}
NOMBRES = {
    "87784009": "Perpignan",
    "87785006": "Cerbère",
    "87781104": "Narbonne",
    **dict.fromkeys(PORTBOU, "Portbou"),
}


def instante(marca):
    t = datetime.fromisoformat(marca)
    assert t.tzinfo is not None
    return t.astimezone(ZONA)


def numero(fuente, tren):
    referencia = tren["referencia"]
    prefijo = "FR:VehicleJourney::" if fuente == "SIRI" else "OCESN"
    m = re.match(prefijo + r"(\d{5})", referencia)
    return m[1] if m else referencia


def estado(fuente, tren):
    siri = fuente == "SIRI"
    if not siri:
        assert tren["fecha"] == "20261223"

    def anulado(fila):
        if siri:
            assert fila.get("anulada") in (None, "true", "false", "0", "1")
            return fila.get("anulada") in ("true", "1")
        return fila["estado"] in ("CANCELED", "SKIPPED", "DELETED")

    def vigente(p):
        return not anulado(tren) and not anulado(p)

    camino = tren["paradas"]
    fin = next((p for p in reversed(camino) if vigente(p)), None)
    escala = [p for p in camino if p["punto"][-8:] in PORTBOU]
    assert len(escala) <= 1
    if anulado(tren):
        situacion = "tren anulado"
    elif not escala:
        situacion = "sin parada en el mensaje"
    elif anulado(escala[0]):
        situacion = "parada anulada"
    elif siri and escala[0].get("ActualArrivalTime"):
        situacion = "hora real de llegada comunicada"
    elif siri and escala[0].get("ActualDepartureTime"):
        situacion = "hora real de salida comunicada"
    elif siri:
        situacion = escala[0]["tipo"] + " sin hora real"
    else:
        situacion = escala[0]["estado"] + " en GTFS-RT"
    ultima = fin["punto"][-8:] if fin else "—"
    prevista = escala[0].get("AimedArrivalTime" if siri else "llegada") if escala else None
    real = escala[0].get("ActualArrivalTime") if escala and siri else None
    salida = escala[0].get("AimedDepartureTime" if siri else "salida") if escala else None
    salida_real = escala[0].get("ActualDepartureTime") if escala and siri else None
    return (
        tren.get("destino", tren.get("estado")),
        NOMBRES.get(ultima, ultima),
        sum(map(vigente, camino)),
        situacion,
        instante(prevista).strftime("%H:%M") if prevista else "—",
        instante(real).strftime("%H:%M:%S") if real else "—",
        instante(salida).strftime("%H:%M") if salida else "—",
        instante(salida_real).strftime("%H:%M:%S") if salida_real else "—",
    )


def filas(muestras):
    for hora, datos in sorted(muestras.items()):
        assert set(datos) == {"SIRI", "trenes", "avisos"}
        for mensaje in datos.values():
            assert re.fullmatch("[0-9a-f]{64}", mensaje["sha256"])
            assert instante(mensaje["respuesta"]).date() == DIA
        for clave in ["SIRI", "trenes"]:
            fuente = "SIRI" if clave == "SIRI" else "GTFS-RT"
            mensaje = datos[clave]
            respuesta = instante(mensaje["respuesta"]).strftime("%H:%M:%S")
            for tren in sorted(mensaje["trenes"], key=lambda t: numero(fuente, t)):
                yield (hora, respuesta, fuente, numero(fuente, tren), *estado(fuente, tren))


if __name__ == "__main__":
    inicial = json.loads((BASE / "observaciones.json").read_bytes())
    resto = json.loads(gzip.decompress((BASE / "dia.json.gz").read_bytes()))
    assert not inicial.keys() & resto.keys()
    salida = csv.writer(sys.stdout, delimiter="\t", lineterminator="\n")
    salida.writerow(
        [
            "consulta",
            "respuesta",
            "fuente",
            "tren",
            "destino o estado",
            "última sin anular",
            "paradas sin anular",
            "Portbou",
            "llegada indicada",
            "llegada real comunicada",
            "salida indicada",
            "salida real comunicada",
        ]
    )
    salida.writerows(filas(inicial | resto))
