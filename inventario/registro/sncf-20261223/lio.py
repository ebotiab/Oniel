"""Trayectos del buscador liO con origen o destino en Portbou durante la huelga del 23 de diciembre."""

import argparse
import csv
import gzip
import hashlib
import json
import re
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).parent
PANEL = re.compile(
    r"Récapitulatif de votre trajet (Perpignan|Cerbère|PortBou) (Perpignan|Cerbère|PortBou) "
)
VIAJE = re.compile(r"Départ : (\d\d:\d\d) Train liO : TER Arrivée : (\d\d:\d\d)")
DIA = "2026-12-23"


def directo(texto):
    """Solo TER consecutivo, sin cambio de medio ni tramo a pie."""
    return VIAJE.findall(" ".join(texto.split()))


def extraer(ruta):
    """Admite capturas de texto con hora UTC. Cuenta una sola vez cada consulta."""
    for p in sorted([*ruta.glob("lio*-fichas.json"), *ruta.glob("sortie*-fichas.json")]):
        datos = json.loads(p.read_bytes())
        (panel,) = [r for r in datos if r["estado"] == "panel"]
        hora = datetime.fromisoformat(panel["hora"])
        assert hora.tzinfo is not None
        hora = hora.astimezone(ZoneInfo("Europe/Madrid"))
        assert str(hora.date()) == DIA
        texto = " ".join(panel["txt"].split())
        trayecto = PANEL.search(texto)
        if not trayecto or trayecto.groups().count("PortBou") != 1:
            continue
        publicada = re.search(r"Dernière actualisation à (\d\d)h(\d\d)", texto)
        assert publicada
        yield {
            "hora": hora.isoformat(timespec="seconds"),
            "actualización": ":".join(publicada.groups()),
            "origen": trayecto.group(1),
            "destino": trayecto.group(2),
            "directos": [list(v) for v in directo(texto)],
            "autocar": "Autocar :" in texto,
            "sha256_texto": hashlib.sha256(panel["txt"].encode()).hexdigest(),
        }


def coincide(mensajes, muestras, hora, prevista, fuente, sentido):
    """El planificador no publica números. Solo se contrasta la hora indicada."""
    consulta = max((k for k in muestras if k < hora.strftime("%H%M")), default=None)
    if not consulta or prevista == "—":
        return "—"
    comparables = [
        m
        for m in mensajes
        if m["consulta"] == consulta
        and m["fuente"] == fuente
        and m["respuesta"] <= hora.strftime("%H:%M:%S")
        and m[sentido + " indicada"] == prevista
    ]
    return (
        consulta
        + " "
        + (", ".join(m["tren"] + " " + m["Portbou"] for m in comparables) or "sin coincidencia")
    )


def cotejo(observaciones, mensajes):
    with gzip.open(ROOT / "dia.json.gz") as f:
        muestras = set(json.load(f))
    salida = csv.writer(sys.stdout, delimiter="\t", lineterminator="\n")
    salida.writerow(
        [
            "consulta",
            "actualización",
            "origen",
            "destino",
            "salida",
            "llegada",
            "autocar excluido",
            "SIRI anterior",
            "GTFS-RT anterior",
        ]
    )
    for panel in observaciones:
        hora = datetime.fromisoformat(panel["hora"])
        assert str(hora.date()) == DIA and re.fullmatch("[0-9a-f]{64}", panel["sha256_texto"])
        extremos = {panel["origen"], panel["destino"]}
        assert extremos in ({"PortBou", "Cerbère"}, {"PortBou", "Perpignan"})
        sentido = "salida" if panel["origen"] == "PortBou" else "llegada"
        directos = panel["directos"]
        assert len(directos) == len(set(map(tuple, directos)))
        for salida_h, llegada_h in directos or [("—", "—")]:
            prevista = salida_h if sentido == "salida" else llegada_h
            salida.writerow(
                [
                    hora.strftime("%H:%M:%S"),
                    panel["actualización"],
                    panel["origen"],
                    panel["destino"],
                    salida_h,
                    llegada_h,
                    "sí" if panel["autocar"] else "—",
                    coincide(mensajes, muestras, hora, prevista, "SIRI", sentido),
                    coincide(mensajes, muestras, hora, prevista, "GTFS-RT", sentido),
                ]
            )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--capturas", type=Path)
    opt = parser.parse_args()
    if opt.capturas:
        filas = sorted(extraer(opt.capturas), key=lambda p: p["hora"])
        assert filas
        print(json.dumps(filas, ensure_ascii=False, indent=2))
        return
    assert directo("Départ : 08:00 Autocar : 458867 Train liO : TER Arrivée : 11:44") == []
    assert directo(
        "Départ : 08:10 Arrivée : 08:40 Départ : 08:40 Train liO : TER Arrivée : 08:44"
    ) == [("08:40", "08:44")]
    with (ROOT / "dia.tsv").open() as f:
        mensajes = list(csv.DictReader(f, delimiter="\t"))
    cotejo(json.loads((ROOT / "lio.json").read_bytes()), mensajes)


if __name__ == "__main__":
    main()
