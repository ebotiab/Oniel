"""Comprobar el aviso de supresión del TER de Avignon sin extenderlo a otras fechas."""

import gzip
import hashlib
import json
from pathlib import Path

from evolucion import DIA, instante, numero

from horarios import read_trains

BASE = Path(__file__).parent
HUELLA = "6cd7e8048dc242151ce1023f9454aba8cd189edb7a9bbcbf7972d2bc9b91a636"


def cancelar(datos, ter):
    con_aviso = []
    for h, muestra in sorted(datos.items()):
        s = [t for t in muestra["SIRI"]["trenes"] if numero("SIRI", t) == "86983"]
        g = [t for t in muestra["trenes"]["trenes"] if numero("GTFS-RT", t) == "86983"]
        if not s or not g:
            continue
        (siri,) = s
        (rt,) = g
        assert rt["referencia"] == ter.trip and rt["fecha"] == "20261223"
        assert siri["anulada"] in ("true", "1") and rt["estado"] == "CANCELED"
        assert len(ter.calls) == len(rt["paradas"]) == len(siri["paradas"]) == 26
        for parada, a, b in zip(ter.calls, siri["paradas"], rt["paradas"], strict=True):
            assert b["estado"] == "SKIPPED" and b["punto"] == parada.stop
            assert a["anulada"] in ("true", "1")
            assert not a.get("ActualArrivalTime") and not a.get("ActualDepartureTime")
        fin_s = siri["paradas"][-1]
        fin_g = rt["paradas"][-1]
        assert fin_s["punto"][-8:] == "87785956" and fin_g["punto"][-8:] == "71793150"
        assert instante(fin_s["AimedArrivalTime"]) == instante(fin_g["llegada"])
        assert instante(fin_g["llegada"]).strftime("%Y-%m-%d %H:%M:%S") == "2026-12-23 13:46:00"
        con_aviso.append(h)
    if not con_aviso:
        raise ValueError("No hay dos avisos concordantes para la misma circulación")
    return con_aviso


def comprobar(datos):
    origen = BASE.parent / "sncf-20261222-noche/recorte.zip"
    assert hashlib.sha256(origen.read_bytes()).hexdigest() == HUELLA
    trenes, _, errores = read_trains("sncf", origen)
    assert not errores
    (ter,) = [t for t in trenes if t.number == "86983" and DIA in t.dates]
    assert (
        len(ter.dates) == 110 and ter.calls[0].departure == 34440 and ter.calls[-1].arrival == 49560
    )
    con_aviso = cancelar(datos, ter)
    calendario = [(d, t.number) for t in trenes for d in t.dates]
    assert len(calendario) == len(set(calendario)) == 2828
    calendario.remove((DIA, "86983"))
    assert not any(d == DIA and n.startswith("86") for d, n in calendario)
    assert sum(n == "86983" for _, n in calendario) == 109
    assert sum(n.startswith("97") for _, n in calendario) == 644
    return {
        "tren": "86983",
        "fecha": DIA.isoformat(),
        "viaje": ter.trip,
        "hora_prevista": "13:46",
        "avisos_coincidentes": con_aviso,
        "otras_fechas_86983": 109,
        "TGV": 644,
        "TER_restantes": 2183,
    }


if __name__ == "__main__":
    with gzip.open(BASE / "dia.json.gz") as f:
        print(json.dumps(comprobar(json.load(f)), ensure_ascii=False, indent=2))
