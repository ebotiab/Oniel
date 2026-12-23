"""Contraste en producción de los días de transbordo por Haro. Solo hace consultas.

Uso: python3 comprobar_transbordos_haro.py COMMIT > registro/VERSION/haro730.json
"""

import datetime
import json
import sys
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor

B = "https://oniel-api-5e63.onrender.com"


def g(p):
    return json.load(urllib.request.urlopen(B + p, timeout=90))


S = {
    "logrono-miranda:logrono:haro": 0,
    "logrono-miranda:haro:aguja-haro-miranda": 0,
    "zaragoza-castejon-logrono:agoncillo:logrono": 1,
    "miranda-bilbao:miranda-de-ebro:orduna": 1,
    "burgos-miranda-vitoria:aguja-haro-miranda:miranda-de-ebro": 1,
}
D = [
    "2026-11-20",
    "2026-11-21",
    "2026-11-22",
    "2026-11-23",
    "2026-11-28",
    "2026-11-29",
    "2026-12-11",
    "2026-12-12",
    "2026-12-13",
    "2026-12-21",
]


def q(a):
    x = g(f"/api/segments/{a[0]}/services?date={a[1]}")
    return a, x


with ThreadPoolExecutor(3) as e:
    r = dict(e.map(q, [(s, d) for s in S for d in D]))
cort = {"2026-11-21", "2026-11-22", "2026-12-12"}
af = {"00437", "00438", "37437", "37438", "04687", "04786"}
out = []
mal = []
for (s, d), x in r.items():
    n = sorted({p["service"]["train_number"] for p in x["passes"]} & af)
    out.append(
        {
            "tramo": s,
            "fecha": d,
            "recuento": sum(x["counts"].values()),
            "pasos": len(x["passes"]),
            "afectados": n,
        }
    )
    if d in cort and s.startswith("logrono-miranda") and x["passes"]:
        mal.append((s, d))
    if d in cort and s.startswith("zaragoza") and n != ["00437", "00438"]:
        mal.append((s, d, n))
    if d in cort and s.startswith("miranda-bilbao") and n:
        mal.append((s, d, n))
    if d in cort and s.startswith("burgos") and not set(n) <= {"04687", "04786"}:
        mal.append((s, d, n))
    if (
        d in ("2026-11-20", "2026-11-28")
        and s.startswith("logrono-miranda")
        and not {"00437", "00438"} <= set(n)
    ):
        mal.append((s, d, n))
fichas = []
for d in sorted(cort):
    for p in (
        r["zaragoza-castejon-logrono:agoncillo:logrono", d]["passes"]
        + r["burgos-miranda-vitoria:aguja-haro-miranda:miranda-de-ebro", d]["passes"]
    ):
        if p["service"]["train_number"] in af:
            k = (d, p["service"]["train_number"])
            if k in {(f["fecha"], f["numero"]) for f in fichas}:
                continue
            f = g(f"/api/services/{urllib.parse.quote(p['service']['id'])}?date={d}")
            st = [
                c.get("name") or c.get("stop_name") or c.get("node_name")
                for c in f.get("calls") or f.get("stops") or []
            ]
            fichas.append(
                {
                    "fecha": d,
                    "numero": k[1],
                    "origen": p["service"]["origin_name"],
                    "destino": p["service"]["destination_name"],
                    "paradas": st,
                }
            )
            if "Haro" in st:
                mal.append(k)
print(
    json.dumps(
        {
            "commit": sys.argv[1],
            "consultado": datetime.datetime.now(datetime.UTC).isoformat(timespec="seconds"),
            "consultas": out,
            "fichas": fichas,
            "discrepancias": mal,
        },
        ensure_ascii=False,
        indent=1,
    )
)
