"""Cruza los regionales de Renfe con el GTFS nacional y la edición regional anterior."""

import hashlib
import json
from collections import Counter
from datetime import date, timedelta
from pathlib import Path

from horarios import read_trains
from navidad_r11 import AVISO, coinciden, hora
from r16 import brazo, completar
from valls import LANZADERAS

AQUI = Path(__file__).resolve().parent
RAIZ = AQUI.parents[1]
INICIO, FIN = date(2026, 12, 23), date(2027, 1, 21)
VIGILIA = date(2026, 12, 24)
TRAMOS = {
    "18054": ("18052", "18084", 24120, 24180),
    "18055": ("18056", "18189", 81120, 81420),
    "18093": ("18094", None, 45060, 45120),
    "18096": ("18096", None, 73500, 73560),
}


def fechas(primera, ultima):
    return [primera + timedelta(days=i) for i in range((ultima - primera).days + 1)]


def indice(oferta):
    idx = {}
    for t in oferta:
        for dia in t.dates:
            if not INICIO <= dia <= FIN:
                continue
            if (dia, t.number) in idx:
                raise ValueError(f"Número repetido el {dia} para {t.number}")
            idx[dia, t.number] = t
    return idx


def tabla(oferta):
    return Counter(
        (dia, t.label, t.number, t.calls, t.block.removeprefix(t.trip[: -len(t.number + t.label)]))
        for t in oferta
        for dia in t.dates
    )


def huella(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def contrastar():
    meta = json.loads((AQUI / "fuente.json").read_text())
    ruta = AQUI / meta["archivo"]
    seleccion = json.loads((AQUI / "seleccion.json").read_text())
    assert huella(ruta) == seleccion["extracto"] == meta["sha256"]
    assert meta["original_sha256"] == seleccion["original"]
    recuento = Counter()
    for row in seleccion["selección"]:
        recuento[row["criterio"]] += row["viajes"]
    assert sum(recuento.values()) == 130290 and recuento["regional"] == 3885
    trenes, paradas, problemas = read_trains("rodalies", ruta)
    assert problemas == {
        "rodalies 18059 R16 con 0 paradas": 30,
        "rodalies 18050 R16 con 1 paradas": 30,
    }
    assert len(trenes) == 3825 and len(paradas) == 85
    assert {t.label for t in trenes} == {"R11", "R13", "R14", "R15", "R16", "R17"}
    anterior = RAIZ / "originales/rodalies_2026-12-18.zip"
    assert huella(anterior) == "900f48a050bcb5bcbf40df970713af0d8274a442d5cc564ebbe16d44d0919711"
    previos, _, _ = read_trains("rodalies", anterior)
    a, b = tabla(previos), tabla(trenes)
    fin_comun = max(k[0] for k in a)
    assert (
        fin_comun == date(2027, 1, 16)
        and min(k[0] for k in b) == INICIO
        and max(k[0] for k in b) == FIN
    )
    balance = {}
    for etiqueta, delta in [("antes", a - b), ("ahora", b - a)]:
        c = Counter()
        for (dia, linea, *_), n in delta.items():
            c[
                f"{linea} / {'común' if INICIO <= dia <= fin_comun else 'fuera del solapamiento'}"
            ] += n
        balance[etiqueta] = dict(sorted(c.items()))
    ruta_nacional = AQUI.parent / "renfe-20261223/originales/google_transit_av_ld_md_2026-12-23.zip"
    assert huella(ruta_nacional) == meta["nacional_sha256"]
    completos, _, _ = read_trains("renfe", ruta_nacional)
    # El nacional puede repartir un número y un día entre varias piezas.
    # Contarlas todas. Para los cotejos uno a uno exigimos una referencia única.
    pares = Counter((d, t.number) for t in completos for d in t.dates)
    objetivo = LANZADERAS | set(AVISO) | set(TRAMOS) | {"18084", "18189", "15816", "15820"}
    supresiones = {
        "15738": ("71801", "20:46", "79309", "22:43", VIGILIA),
        "15850": ("79309", "06:41", "71801", "08:40", date(2026, 12, 25)),
        "18135": ("79400", "20:45", "65400", "23:32", VIGILIA),
        "18120": ("65400", "05:44", "79400", "08:27", date(2026, 12, 25)),
    }
    objetivo.update(supresiones)
    regional = indice(trenes)
    nacional = indice(t for t in completos if t.number in objetivo)
    assert len(regional) == 3825 and len(pares) == 40687
    contraste = {}
    for n, (origen, salida, destino, llegada, ausencia) in supresiones.items():
        dias = set(fechas(INICIO, date(2027, 1, 6)))
        comunes = {date(2027, 1, 2)} if n == "15738" else set()
        for etiqueta, oferta in [("regional", regional), ("nacional", nacional)]:
            circula = {d for d in dias if (d, n) in oferta}
            assert dias - circula == comunes | ({ausencia} if etiqueta == "regional" else set()), (
                n,
                etiqueta,
            )
            for d in circula:
                t = oferta[d, n]
                a, b = t.calls[0], t.calls[-1]
                assert (a.stop, hora(a.departure), b.stop, hora(b.arrival)) == (
                    origen,
                    salida,
                    destino,
                    llegada,
                ), (n, d, etiqueta)
        cuadro = VIGILIA if n == "18135" else date(2026, 12, 25)
        contraste[n] = {
            "sin salida en el regional": str(ausencia),
            "sin salida en el cuadro": str(cuadro),
            "días en el nacional": len(dias - comunes),
            "fechas ausentes en ambos": sorted(map(str, comunes)),
            "coinciden regional y cuadro": ausencia == cuadro,
        }
    r11 = {}
    for n, horario in AVISO.items():
        local = regional[VIGILIA, n]
        assert local.label == "R11"
        assert (
            local.calls[0].stop,
            hora(local.calls[0].departure),
            hora(local.calls[-1].arrival),
            len(local.calls),
        ) == horario
        assert local.calls[-1].stop == "71801"
        largo = nacional[VIGILIA, n]
        assert local.sequence == largo.sequence[-len(local.calls) :]
        r11[n] = {
            "regional": horario,
            "nacional": [
                largo.calls[0].stop,
                hora(largo.calls[0].departure),
                hora(largo.calls[-1].arrival),
                len(largo.calls),
            ],
        }
    assert {n for n, x in r11.items() if list(x["regional"]) != x["nacional"]} == {
        "15770",
        "15866",
        "15868",
    }
    # El mismo servicio aparece con dos números. Comparar todas las horas y estaciones.
    alias = {}
    for n, original in [("30516", "15816"), ("30520", "15820")]:
        dias = []
        for (d, k), t in sorted(regional.items()):
            if k != n:
                continue
            assert coinciden(t.calls, nacional[d, original].calls), (n, d)
            dias.append(str(d))
        assert len(dias) == 14
        alias[n] = {"nacional": original, "días": dias}
    prev = indice(previos)
    extras = Counter()
    dias_r13 = Counter()
    for (d, n), t in sorted(regional.items()):
        if n not in LANZADERAS:
            continue
        assert t.label == "R13" and (d, n) not in nacional
        assert {t.sequence[0], t.sequence[-1]} == {"78400", "73003"}
        tramo = t.sequence if t.sequence[0] == "78400" else t.sequence[::-1]
        assert tramo in [("78400", "73001", "73002", "73003"), ("78400", "73002", "73003")]
        dias_r13[str(d)] += 1
        if (d, n) not in prev:
            extras[str(d)] += 1
        else:
            assert coinciden(t.calls, prev[d, n].calls)
    assert set(dias_r13.values()) == {10} and len(dias_r13) == 19
    assert set(extras) == {
        str(VIGILIA),
        *(str(date(2027, 1, d)) for d in [1, 2, 3, 4, 5, 6, 17, 21]),
    }
    assert extras.total() == 90
    pasos = Counter()
    for dia in fechas(INICIO, FIN):
        for n, (local, ext, arr, dep) in TRAMOS.items():
            t = nacional[dia, n]
            base = brazo(t, nacional[dia, ext]) if ext else t.calls
            llamadas = completar(base, regional[dia, local].calls)
            paradas = [
                b
                for a, b, c in zip(llamadas, llamadas[1:], llamadas[2:], strict=False)
                if {a.stop, c.stop} == {"65314", "65400"} and b.stop == "65402"
            ]
            assert [(s.arrival, s.departure) for s in paradas] == [(arr, dep)]
            pasos["hasta el 16" if dia <= fin_comun else "del 17 al 21"] += 1
    assert pasos == {"hasta el 16": 100, "del 17 al 21": 20}
    return {
        "clasificación": recuento,
        "regionales con horario": len(regional),
        "secuencias incompletas": problemas,
        "comparación con el 18": balance,
        "Nochebuena R11": r11,
        "equivalencias R11": alias,
        "salidas de Nochebuena y Navidad": contraste,
        "lanzaderas R13": dias_r13,
        "lanzaderas nuevas R13": extras,
        "paradas R16 en L’Aldea por el lado de Ulldecona": pasos,
    }


if __name__ == "__main__":
    print(json.dumps(contrastar(), ensure_ascii=False, indent=2, sort_keys=True))
