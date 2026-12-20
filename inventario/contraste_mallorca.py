"""Control independiente de T1, T2 y T3. No importa viajes en la base de Oniel."""

import argparse
import csv
import io
import json
import re
import subprocess
from collections import Counter, defaultdict
from datetime import date, timedelta
from hashlib import sha256
from pathlib import Path
from zipfile import ZipFile

ROOT = Path(__file__).parent
REGISTRO = ROOT / "registro/mallorca-367"
DIAS = "monday tuesday wednesday thursday friday saturday sunday".split()
FESTIVOS = {date(2027, 1, 6), date(2027, 3, 1), *(date(2027, 3, d) for d in (25, 26, 29))}
VISPERAS = {date(2026, 12, 24), date(2026, 12, 31)}
NOCHES = {dia + timedelta(days=1) for dia in VISPERAS}

# Las tres relaciones identificadas en el apartado 2.3.5 del OFE. Los códigos
# permiten verificar los dos sentidos y detectar cambios de patrón en el CTM.
INCA = ("1023", "1024", "1025", "1002", "1022", *(str(i) for i in range(1004, 1015)))
LINEAS = {
    "T1": ("Palma - Inca", INCA),
    "T2": ("Palma - sa Pobla", INCA + ("1849", "1015", "1016", "1017", "1018")),
    "T3": ("Palma - Manacor", INCA + ("1849", "1019", "1020", "1021")),
}


def clasificar(linea, sentido, paradas):
    if linea not in LINEAS or sentido not in {"0", "1"}:
        raise ValueError(f"Servicio sin clasificar: {linea}, sentido {sentido}")
    ids = LINEAS[linea][1]
    if paradas != (ids if sentido == "0" else ids[::-1]):
        raise ValueError(f"Paradas sin clasificar: {linea}, sentido {sentido}")
    return "Cercanías"


def calendario(dias, semanas, cambios):
    resultado = defaultdict(set)
    for r in semanas:
        a, b = (date.fromisoformat(r[c]) for c in ("start_date", "end_date"))
        resultado[r["service_id"]].update(
            d for d in dias if a <= d <= b and r[DIAS[d.weekday()]] == "1"
        )
    for r in cambios:
        d = date.fromisoformat(r["date"])
        if d not in dias:
            continue
        servicio = resultado[r["service_id"]]
        if r["exception_type"] == "1":
            servicio.add(d)
        elif r["exception_type"] == "2":
            servicio.discard(d)
        else:
            raise ValueError("Excepción de calendario desconocida")
    return resultado


def leer_gtfs(ruta, desde):
    with ZipFile(ruta) as z:

        def tabla(nombre):
            with z.open(nombre + ".txt") as archivo:
                yield from csv.DictReader(io.TextIOWrapper(archivo, encoding="utf-8-sig"))

        (editor,) = tabla("feed_info")
        inicio, fin = (date.fromisoformat(editor[k]) for k in ("feed_start_date", "feed_end_date"))
        if not inicio <= desde <= fin:
            raise ValueError("La fecha no está cubierta por el fichero del CTM")
        dias = {desde + timedelta(days=i): Counter() for i in range((fin - desde).days + 1)}
        rutas = {}
        for r in tabla("routes"):
            if r["route_type"] in {"1", "3", "715"}:
                continue
            linea = r["route_short_name"]
            if (
                r["route_type"] != "2"
                or r["agency_id"] != "55"
                or linea not in LINEAS
                or LINEAS[linea][0] != r["route_long_name"]
            ):
                raise ValueError(f"Revisar el catálogo del CTM para {linea}")
            rutas[r["route_id"]] = linea
        if Counter(rutas.values()) != Counter(LINEAS.keys()):
            raise ValueError("Falta o se repite una relación de SFM")
        vigencia = calendario(dias, tabla("calendar"), tabla("calendar_dates"))
        viajes = {r["trip_id"]: r for r in tabla("trips") if r["route_id"] in rutas}
        puntos = defaultdict(list)
        for p in tabla("stop_times"):
            if p["trip_id"] in viajes:
                h = p["departure_time"]
                if (
                    p["arrival_time"] != h
                    or not h.endswith(":00")
                    or (p["pickup_type"], p["drop_off_type"]) != ("0", "0")
                ):
                    raise ValueError(f"Revisar el horario en {p['stop_id']}")
                puntos[p["trip_id"]].append(
                    (int(p["stop_sequence"]), p["stop_id"], h[:-3].zfill(5))
                )
        for k, r in viajes.items():
            fechas = vigencia[r["service_id"]]
            if not fechas:
                continue
            linea, sentido = rutas[r["route_id"]], r["direction_id"]
            secuencia = sorted(puntos[k])
            clasificar(linea, sentido, tuple(p[1] for p in secuencia))
            horas = tuple(p[2] for p in secuencia)
            if tuple(sorted(horas)) != horas:
                raise ValueError(f"Los tiempos retroceden en {k}")
            for d in fechas:
                dias[d][linea, sentido, horas] += 1
    return editor["feed_version"], dias


def resumen(dias):
    lineas = Counter()
    unicos = Counter()
    for servicios in dias.values():
        for (linea, sentido, _), n in servicios.items():
            lineas[linea, sentido] += n
            unicos[linea, sentido] += 1
    return {
        "desde": min(dias).isoformat(),
        "hasta": max(dias).isoformat(),
        "días": len(dias),
        "trenes_día": lineas.total(),
        "distintos": unicos.total(),
        "repeticiones": lineas.total() - unicos.total(),
        "patrones": [
            {
                "línea": linea,
                "sentido": s,
                "paradas": list(ids if s == "0" else ids[::-1]),
                "servicio": "Cercanías",
                "registros": lineas[linea, s],
                "distintos": unicos[linea, s],
            }
            for linea, (_, ids) in LINEAS.items()
            for s in ("0", "1")
        ],
    }


def verificar(ruta, ficha):
    if sha256(ruta.read_bytes()).hexdigest() != ficha["sha256"]:
        raise ValueError(f"El archivo no corresponde a la consulta registrada: {ruta.name}")


def paginas(ruta):
    texto = subprocess.check_output(["pdftotext", "-layout", str(ruta), "-"], encoding="utf8")
    resultado = []
    for pagina in texto.split("\f"):
        trenes = []
        for fila in pagina.splitlines():
            lineas = re.findall(r"\bT[1-3]\b", fila)
            horas = tuple(h.zfill(5) for h in re.findall(r"\d{1,2}:\d{2}", fila))
            if "Reforç" in fila:
                lineas = ["T1"]
            if not lineas or len(horas) < 2:
                continue
            (linea,) = lineas
            sentido = "0" if fila.lstrip().startswith(("T", "Reforç")) else "1"
            if len(horas) != len(LINEAS[linea][1]):
                raise ValueError(f"Revisar la extracción de {linea} en {ruta.name}")
            trenes.append((linea, sentido, horas))
        if trenes:
            resultado.append(trenes)
    return resultado


def cuadro(d):
    if d in VISPERAS:
        return "vísperas"
    if d in NOCHES:
        return "festivos"
    if d.weekday() >= 5 and date(2026, 11, 14) <= d <= date(2027, 1, 17):
        return "refuerzos"
    return "domingo o festivo" if d.weekday() >= 5 or d in FESTIVOS else "laborable"


def comparar(dias, pdf):
    grupos = defaultdict(Counter)
    nombres = {
        "laborable": pdf["ordinario"][:2],
        "domingo o festivo": pdf["ordinario"][2:],
        "refuerzos": pdf["refuerzos"],
        "festivos": pdf["festivos"],
        "vísperas": pdf["vísperas"],
    }
    noche = Counter(sum(pdf["noche"], []))
    for d, registros in sorted(dias.items()):
        nombre = cuadro(d)
        grupo = grupos[nombre]
        grupo["fechas"] += 1
        gtfs = Counter(registros.keys())
        diurno = Counter(sum(nombres[nombre], []))
        nocturno = noche if d in NOCHES else Counter()
        if diurno & nocturno:
            raise ValueError("Solapamiento entre cuadros de día y noche")
        grupo["diurnos_comunes"] += (gtfs & diurno).total()
        grupo["nocturnos_comunes"] += (gtfs & nocturno).total()
        grupo["repetidos_GTFS"] += registros.total() - gtfs.total()
        for k, resto in [
            ("solo_GTFS", gtfs - (diurno + nocturno)),
            ("solo_SFM", (diurno + nocturno) - gtfs),
        ]:
            for (linea, sentido, _), n in resto.items():
                grupo[f"{k}_{linea}_{sentido}"] += n
    return grupos


def comprobar_visor(indice, cobertura):
    # La presencia de una estación en la isla o del operador requiere revisión
    # para no aceptar inadvertidamente una importación de estos servicios.
    nodos = [
        p["id"] for p in indice["nodes"] if 2.2 <= p["lon"] <= 3.6 and 39.2 <= p["lat"] <= 40.1
    ]
    operadores = {d["operator_id"].casefold() for d in cobertura["datasets"]}
    if nodos or operadores & {"sfm", "ctm", "tib"}:
        raise ValueError("Revisar el servicio y sus posibles coincidencias en Mallorca")
    return {
        "nodos_examinados": len(indice["nodes"]),
        "ediciones_vigentes": len(cobertura["datasets"]),
        "nodos_en_Mallorca": len(nodos),
        "operadores": sorted(operadores),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--cuadros", type=Path, help="Directorio con los cinco PDF publicados por SFM"
    )
    parser.add_argument(
        "--visor", type=Path, help="Acta de producción con index.json y coverage.json"
    )
    parser.add_argument("--desde", type=date.fromisoformat, default=date(2026, 12, 18))
    args = parser.parse_args()
    fichas = json.loads((REGISTRO / "fuentes.json").read_bytes())
    fuente = fichas["CTM"]
    ruta = ROOT / fuente["archivo"]
    verificar(ruta, fuente)
    version, dias = leer_gtfs(ruta, args.desde)
    salida = {"edición": version, "CTM": resumen(dias)}
    if args.cuadros:
        pdf = {}
        for nombre, ficha in fichas["SFM"].items():
            f = args.cuadros / (nombre + ".pdf")
            verificar(f, ficha)
            pdf[nombre] = paginas(f)
        salida["SFM"] = comparar(dias, pdf)
    if args.visor:
        visor = {}
        for k in ("index", "coverage"):
            p = args.visor / (k + ".json")
            verificar(p, fichas["producción"][k])
            visor[k] = json.loads(p.read_bytes())
        salida["visor"] = comprobar_visor(visor["index"], visor["coverage"])
    print(json.dumps(salida, ensure_ascii=False, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
