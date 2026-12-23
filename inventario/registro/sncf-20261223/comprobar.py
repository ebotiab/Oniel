"""Distingue un cambio de destino, una supresión y dos previsiones incompatibles."""

import hashlib
import json
from datetime import date, datetime
from pathlib import Path

from ediciones_sncf import expand

BASE = Path(__file__).resolve().parent
DIA = date(2026, 12, 23)


def comprobar(en_vivo, calendario):
    activos = sorted(n for d, n in calendario if d == DIA)
    assert activos == ["86983", "9704", "9708", "9711", "9715"]
    ter = calendario[(DIA, "86983")][2]
    assert [c.stop[-8:] for c in ter[-2:]] == ["87785006", "71793150"]
    assert ter[-1].arrival == (13 * 60 + 46) * 60
    assert set(en_vivo) == {"0515", "0530"}
    resultados = {}
    for hora, datos in en_vivo.items():
        assert set(datos) == {"SIRI", "trenes", "avisos"}
        for mensaje in datos.values():
            assert len(bytes.fromhex(mensaje["sha256"])) == 32
            assert datetime.fromisoformat(mensaje["respuesta"]).date() == DIA
        assert datos["avisos"]["avisos"] == []
        siri = {x["referencia"].split("::")[1][:5]: x for x in datos["SIRI"]["trenes"]}
        rt = {x["referencia"][5:10]: x for x in datos["trenes"]["trenes"]}
        assert len(datos["SIRI"]["trenes"]) == len(datos["trenes"]["trenes"]) == 2
        assert set(siri) == set(rt) == {"86967", "86969"}
        for n in rt:
            assert rt[n]["fecha"] == "20261223" and not siri[n]["anulada"]
            assert all(p["estado"] == "SCHEDULED" for p in rt[n]["paradas"])
            assert siri[n]["origen"] == "Nîmes Centre"
            assert len(siri[n]["paradas"]) == 22
            assert siri[n]["paradas"][-1]["punto"] == "87785956"
        a, b = siri["86967"], rt["86967"]
        assert a["registro"] == "2026-12-21T13:52:13Z" and a["destino"] == "Port-Bou"
        assert b["estado"] == "ADDED"
        for x, y in zip(a["paradas"][:-1], b["paradas"], strict=True):
            assert not x["anulada"] and x["punto"] == y["punto"][-8:]
            assert x.get("AimedArrivalTime") == y["llegada"]
            if x["punto"] != "87785006":
                assert x["AimedDepartureTime"] == y["salida"]
        assert b["paradas"][-1]["punto"][-8:] == "87785006"
        assert b["paradas"][-1]["llegada"] == "2026-12-23T08:30:00+01:00"
        assert b["paradas"][-1]["salida"] is None
        fin = a["paradas"][-1]
        assert not fin["anulada"] and fin["tipo"] == "EstimatedCall"
        assert fin["AimedArrivalTime"] == "2026-12-23T08:44:00+01:00"
        assert "ActualArrivalTime" not in fin
        a, b = siri["86969"], rt["86969"]
        assert a["destino"] == "Narbonne" and b["estado"] == "SCHEDULED"
        assert [p["anulada"] for p in a["paradas"]] == [None] * 10 + ["true"] * 12
        assert [p["punto"] for p in a["paradas"][:10]] == [p["punto"][-8:] for p in b["paradas"]]
        assert b["paradas"][-1]["punto"][-8:] == "87781104"
        resultados[hora] = {
            "86967": "21 paradas comunes hasta Cerbère. Solo SIRI anuncia Portbou.",
            "86969": "10 paradas hasta Narbonne. Portbou está entre las 12 anuladas.",
            "86983": "Portbou a las 13:46 en el horario previsto.",
            "avisos con mención directa": len(datos["avisos"]["avisos"]),
        }
    return resultados


if __name__ == "__main__":
    horario = BASE.parent / "sncf-20261222-noche/recorte.zip"
    assert (
        hashlib.sha256(horario.read_bytes()).hexdigest()
        == "6cd7e8048dc242151ce1023f9454aba8cd189edb7a9bbcbf7972d2bc9b91a636"
    )
    datos = json.loads((BASE / "observaciones.json").read_bytes())
    print(json.dumps(comprobar(datos, expand(horario)[0]), ensure_ascii=False, indent=2))
