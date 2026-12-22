"""Comparar por número y fecha los dos horarios de SNCF recibidos el 22."""

import csv
import hashlib
import io
import json
from datetime import date
from pathlib import Path
from zipfile import ZipFile

from ediciones_sncf import expand

BASE = Path(__file__).resolve().parent
PORTBOU = "StopPoint:OCETrain TER-71793150"
CERBERE = "StopPoint:OCETrain TER-87785006"
DIA = date(2026, 12, 23)
INICIO = date(2026, 12, 22)
FIN = date(2027, 5, 31)


def leer(ruta, fuente, consulta):
    metadata = json.loads(fuente.read_bytes())
    digest = hashlib.sha256(ruta.read_bytes()).hexdigest()
    if digest != metadata["extract"]["sha256"]:
        raise ValueError(f"Ha cambiado el recorte de las {consulta}")
    with ZipFile(ruta) as z, z.open("feed_info.txt") as stream:
        (info,) = csv.DictReader(io.TextIOWrapper(stream, encoding="utf-8-sig"))
    trenes, _ = expand(ruta)
    if min(d for d, _ in trenes).strftime("%Y%m%d") != info["feed_start_date"]:
        raise ValueError("Revisar el día inicial del horario")
    if info["feed_end_date"] != "20270531" or max(d for d, _ in trenes) != FIN:
        raise ValueError("Cambió la vigencia final")
    return trenes, {
        "consulta": consulta,
        "sha256": digest,
        "desde": info["feed_start_date"],
        "hasta": info["feed_end_date"],
        "revisión": info["plan_rev"],
    }


def comparar(antes, despues):
    anterior = {k: v for k, v in antes.items() if k[0] >= INICIO}
    if set(anterior) - set(despues) != {(DIA, "86979")} or set(despues) - set(anterior):
        raise ValueError("Hay otras altas o bajas")
    if len(despues) != 2828 or any(anterior[k] != v for k, v in despues.items()):
        raise ValueError("Cambió el recorrido, el calendario o la hora")
    if len(antes) - len(anterior) != 18 or {d for d, _ in antes if d < INICIO} != {
        date(2026, 12, 21)
    }:
        raise ValueError("Revisar la jornada que sale del fichero")
    detalle = {}
    for n in ("86979", "86983"):
        llamadas = anterior[(DIA, n)][2]
        if [c.stop for c in llamadas[-2:]] != [CERBERE, PORTBOU]:
            raise ValueError("Revisar el cruce de Cerbère a Portbou")
        detalle[n] = {
            "llegada": f"{llamadas[-1].arrival // 3600:02}:{llamadas[-1].arrival // 60 % 60:02}",
            "figura_por_la_noche": (DIA, n) in despues,
        }
    del_dia = sorted(n for d, n in despues if d == DIA)
    if del_dia != ["86983", "9704", "9708", "9711", "9715"]:
        raise ValueError("Revisar los trenes internacionales del día 23")
    return {
        "fuera_de_periodo": 18,
        "iguales_en_periodo_común": len(despues),
        "llegadas_a_Portbou": detalle,
        "trenes_del_23": del_dia,
    }


def comprobar():
    carpeta = BASE.parent / "sncf-20261222"
    a, anterior = leer(carpeta / "recorte.zip", carpeta / "seleccion.json", "12:30")
    b, noche = leer(BASE / "recorte.zip", BASE / "recorte.json", "22:31")
    return {"ediciones": [anterior, noche], "contraste": comparar(a, b)}


if __name__ == "__main__":
    print(json.dumps(comprobar(), ensure_ascii=False, indent=2))
