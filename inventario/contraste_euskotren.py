"""Euskotren. Contraste de los servicios de la E1 con el resto de la oferta."""

import argparse
import csv
import hashlib
import io
import json
import re
import subprocess
from collections import Counter, defaultdict
from datetime import date, timedelta
from pathlib import Path
from xml.etree import ElementTree
from zipfile import ZipFile

from pyproj import Geod

from contraste_fgv import calendario, exigir

CARPETA = Path(__file__).parent / "registro" / "euskotren-375"
CORTE = date(2026, 12, 20)
MATIKO = "Matiko-Bilbao"
PASAIA = "Pasaia"
ARROA = "Arroa-Zestoa"
# Las claves corresponden a pares de cabeceras, con independencia del sentido.
REGIONALES = (
    (MATIKO, PASAIA),
    (MATIKO, "Eibar"),
    (MATIKO, "Elgoibar"),
    (MATIKO, "Deba"),
    ("Durango", PASAIA),
    ("Deba", PASAIA),
)
LOCALES = (
    ("Ermua", "Azitain-Eibar"),
    ("Ermua", "Eibar"),
    (MATIKO, "Traña-Abadiño"),
    ("Zumaia", PASAIA),
    ("Zumaia", "Añorga-Donostia"),
)
CORTOS = (("Durango", "Elgoibar"), ("Durango", "Eibar"))
OTROS = {
    "E3": "Txorierri",
    "E3a": "Txorierri",
    "E4": "Bilbao – Bermeo",
    "T0": "Topo",
    "T1": "Topo",
    "L3": "metro",
    "TG1": "tranvía",
    "TG2": "tranvía",
    "41": "tranvía",
    "TR": "tranvía",
    "FE": "funicular",
    "FCC": "prolongaciones de los servicios del metro de Bilbao a Lezama",
}

RAMAS_LEZAMA = {"Gernika", "Zaldibar", "Bermeo", "Traña-Abadiño", "Durango"}


def clase(linea, inicio, fin):
    if linea != "E1":
        exigir(linea in OTROS, "Producto sin clasificar: " + linea)
        if linea == "FCC":
            exigir(
                "Lezama" in (inicio, fin) and (inicio in RAMAS_LEZAMA or fin in RAMAS_LEZAMA),
                "Enlace no identificado en el Txorierri",
            )
        return "excluido", OTROS[linea]
    for pares, estado, motivo in (
        (REGIONALES, "regional", "conexión entre áreas"),
        (LOCALES, "excluido", "servicio de proximidad"),
        (CORTOS, "revisar", "corto entre Durangaldea y el Bajo Deba"),
    ):
        if (inicio, fin) in pares or (fin, inicio) in pares:
            return estado, motivo
    raise ValueError(f"Nuevas cabeceras de la E1: {inicio} – {fin}")


def filas(z, k):
    nombre = k + ".txt"
    exigir(z.namelist().count(nombre) == 1, "Falta o se repite una tabla: " + nombre)
    with z.open(nombre) as f:
        yield from csv.DictReader(io.TextIOWrapper(f, encoding="utf-8-sig", newline=""))


def tabla(z, nombre, k):
    out = {}
    for fila in filas(z, nombre):
        exigir(fila[k] not in out, "Identificador duplicado en " + nombre)
        out[fila[k]] = fila
    return out


def epoca(f):
    ini = date.fromisoformat(f["feed_start_date"])
    fin = date.fromisoformat(f["feed_end_date"])
    exigir(ini <= fin, "Periodo vacío")
    return ini, fin


def paradas(horas, estaciones):
    salida = []
    indices = set()
    for r in sorted(horas, key=lambda x: int(x["stop_sequence"])):
        n = int(r["stop_sequence"])
        exigir(n not in indices, "Secuencia repetida")
        indices.add(n)
        lugar = estaciones[r["stop_id"]]
        clave = lugar["parent_station"] or lugar["stop_id"]
        salida.append(
            (n, clave, estaciones[clave]["stop_name"], r["arrival_time"], r["departure_time"])
        )
    exigir(len(salida) >= 2, "Viaje sin recorrido")
    return salida


def saltos(stops):
    return [
        (x[2], y[2], y[0] - x[0])
        for x, y in zip(stops, stops[1:], strict=False)
        if y[0] != x[0] + 1
    ]


def intervalo(desde, hasta):
    d = desde
    while d <= hasta:
        yield d
        d += timedelta(days=1)


def inventario(fichero):
    with ZipFile(fichero) as z:
        (info,) = filas(z, "feed_info")
        inicio, fin = epoca(info)
        via = tabla(z, "routes", "route_id")
        estaciones = tabla(z, "stops", "stop_id")
        trenes = tabla(z, "trips", "trip_id")
        semanas = tabla(z, "calendar", "service_id")
        excepciones = list(filas(z, "calendar_dates"))
        dias = calendario(semanas.values(), excepciones)
        horarios = defaultdict(list)
        for row in filas(z, "stop_times"):
            exigir(row["trip_id"] in trenes, "Parada de un viaje inexistente")
            horarios[row["trip_id"]].append(row)

    ejemplos = {}
    series = defaultdict(Counter)
    ofertas = defaultdict(Counter)
    cortes = Counter()
    saltos_por_tren = Counter()
    fechas = Counter()
    servicios = Counter()
    v = Counter()
    sentidos = defaultdict(set)
    identidades = {}
    omitidas = []
    for clave, tren in trenes.items():
        ruta = via[tren["route_id"]]
        linea = ruta["route_short_name"]
        exigir(tren["service_id"] in dias, "Calendario sin identificar")
        ds = dias[tren["service_id"]]
        exigir(ds, "Viaje sin días")
        p = paradas(horarios[clave], estaciones)
        nombres = tuple(t[2] for t in p)
        o, d = nombres[0], nombres[-1]
        tipo, motivo = clase(linea, o, d)
        if linea == "FCC":
            exigir(
                MATIKO in nombres
                and "Kukullaga-Etxebarri" in nombres
                and ruta["route_type"] == "2",
                "Enlace de Lezama sin el recorrido del metro",
            )
        sentido = tren["direction_id"]
        ids = tuple(t[1] for t in p)
        # El GTFS invierte el indicador de sentido en algunos festivos.
        # El orden de las estaciones es el que define el sentido comercial.
        patron = (linea, ids)
        sentidos[patron].add(sentido)
        if patron not in ejemplos:
            ejemplos[patron] = (tipo, motivo, nombres)
        exigir(ejemplos[patron] == (tipo, motivo, nombres), "Diferencia entre patrones")
        huecos = saltos(p)
        if linea == "E1":
            exigir(ruta["route_type"] == "2", "La E1 debe ser ferroviaria")
            exigir(len(set(ids)) == len(ids), "Se repite una estación de la E1")
            exigir(
                len(huecos) <= 1 and all(h == ("Zumaia", "Deba", 2) for h in huecos),
                "Salto de secuencia nuevo en la E1",
            )
            if huecos:
                saltos_por_tren[(o, d)] += 1
            for _, i, n, _, _ in p:
                exigir(identidades.setdefault(n, i) == i, "Estación sin correspondencia")
            v[(o, d)] += 1
        secuencia = tuple((i, a, s) for _, i, _, a, s in p)
        for dia in ds:
            fase = "anterior" if dia < CORTE else "posterior" if dia > fin else "periodo"
            fechas[fase, linea] += 1
            if fase != "periodo":
                continue
            exigir(dia >= inicio, "Día previo a la edición")
            series[patron][dia] += 1
            if linea != "E1":
                continue
            ofertas[dia][secuencia] += 1
            servicios[dia, tipo] += 1
            if huecos:
                cortes[dia] += 1
                omitidas.append(
                    (
                        dia.isoformat(),
                        o,
                        d,
                        p[0][4],
                        p[-1][3],
                        next(t[4] for t in p if t[2] == "Zumaia"),
                        next(t[3] for t in p if t[2] == "Deba"),
                    )
                )
    return dict(
        inicio=inicio,
        fin=fin,
        version=info["feed_version"],
        viajes=len(trenes),
        calendarios=len(semanas),
        cambios=Counter(x["exception_type"] for x in excepciones),
        lineas=sorted({x["route_short_name"] for x in via.values()}),
        estaciones=identidades,
        fechas=fechas,
        saltos=saltos_por_tren,
        por_dia=cortes,
        ejemplos=ejemplos,
        series=series,
        ofertas=ofertas,
        servicios=servicios,
        omitidas=omitidas,
        viajes_e1=sum(v.values()),
        sentidos=sentidos,
    )


def minutos(hora):
    h, m = hora.split(":")[:2]
    return int(h) * 60 + int(m)


def cuadro(pdf):
    """Primera página del horario E1 de Pasaia. Los refuerzos van en otro cuadro."""
    pagina = subprocess.check_output(
        ["pdftotext", "-q", "-f", "1", "-l", "1", "-bbox", str(pdf), "-"],
    )
    palabras = [
        (float(w.get("xMin")), float(w.get("yMin")), w.text)
        for w in ElementTree.fromstring(pagina).iter()
        if w.tag.endswith("word")
    ]
    columnas = ["PASAIA", "ZUMAIA", "ARROA", "DEBA"]
    x = [next(a for a, b, t in palabras if t == k and 350 < b < 430) for k in columnas]
    horas = defaultdict(dict)
    for a, b, t in palabras:
        if not (430 < b < 750 and re.fullmatch(r"\d{1,2}:\d\d", t)):
            continue
        for lugar, c in zip(columnas, x, strict=True):
            if abs(a - c) < 9:
                horas[round(b / 10)][lugar] = t
    filas = [tuple(t[k] for k in columnas) for t in horas.values() if set(t) == set(columnas)]
    exigir(len(filas) >= 8, "Comprobar el cuadro de la E1 hacia Bilbao")
    deltas = {tuple(minutos(v) - minutos(d[0]) for v in d) for d in filas}
    exigir(
        deltas == {(0, 54, 58, 68), (0, 54, 58, 67)}
        and [d for d in filas if minutos(d[-1]) - minutos(d[0]) == 67]
        == [("6:35", "7:29", "7:33", "7:42")],
        "Revisar el paso por Arroa en los horarios",
    )
    return filas


def comprobar_falta(salto):
    dia, o, d, salida, _, zumaia, deba = salto
    exigir(
        o == PASAIA and d in (MATIKO, "Durango", "Deba"), "Origen o destino no previsto en Arroa"
    )
    exigir(
        (minutos(zumaia) - minutos(salida), minutos(deba) - minutos(salida)) == (54, 67),
        "Cambió el intervalo de Zumaia a Deba",
    )
    return dia


def resumen(a):
    ofertas = a["ofertas"]
    exigir(
        all(c and max(c.values()) == 1 for c in ofertas.values()), "Circulación repetida en la E1"
    )
    for p in a["omitidas"]:
        comprobar_falta(p)
    n = Counter()
    viajes = Counter()
    for patron, c in a["series"].items():
        linea, _ = patron
        estado = a["ejemplos"][patron][0]
        if linea == "E1":
            n[estado] += 1
            viajes[estado] += sum(c.values())
    dias = intervalo(max(CORTE, a["inicio"]), a["fin"])
    return dict(
        edicion=a["version"],
        desde=a["inicio"],
        hasta=a["fin"],
        lineas=a["lineas"],
        calendarios=a["calendarios"],
        excepciones=a["cambios"],
        viajes=a["viajes"],
        patrones_con_fechas=len(a["series"]),
        viajes_e1=a["viajes_e1"],
        estaciones_e1=len(a["estaciones"]),
        patrones_e1=n,
        trenes_dia_e1=viajes,
        sin_registros_e1=[d for d in dias if not ofertas.get(d)],
        fechas_con_servicio_e1=len(ofertas),
        fechas_fuera_de_la_vigencia_e1=a["fechas"]["posterior", "E1"],
        trenes_dia_e1_anteriores_al_corte=a["fechas"]["anterior", "E1"],
        secuencias_incompletas=sum(a["saltos"].values()),
        saltos_en_periodo=len(a["omitidas"]),
        indicadores_de_sentido_variables_e1=sum(
            len(a["sentidos"][p]) > 1 for p in a["series"] if p[0] == "E1"
        ),
    )


def contrastar(a, b):
    inicio = max(a["inicio"], b["inicio"], CORTE)
    fin = min(a["fin"], b["fin"])
    exigir(inicio <= fin, "Fechas que no se solapan")
    diferencias = []
    for d in intervalo(inicio, fin):
        ant = a["ofertas"].get(d, Counter())
        sig = b["ofertas"].get(d, Counter())
        if not (ant and sig):
            diferencias.append(
                dict(
                    dia=d,
                    estado="falta oferta en al menos una edición",
                    antes=sum(ant.values()),
                    despues=sum(sig.values()),
                )
            )
        elif ant != sig:
            diferencias.append(
                dict(
                    dia=d,
                    estado="cambios de oferta",
                    solo_anterior=sum((ant - sig).values()),
                    solo_nueva=sum((sig - ant).values()),
                )
            )
    return diferencias


def tabla_tsv(out, titulo, filas):
    with out.open("w", newline="") as f:
        writer = csv.writer(f, delimiter="\t", quoting=csv.QUOTE_ALL, lineterminator="\n")
        writer.writerow(titulo.split())
        writer.writerows(filas)


def escribir(a, salida):
    lineas = []
    for patron, c in sorted(a["series"].items()):
        linea, ids = patron
        clase, motivo, n = a["ejemplos"][patron]
        clave = hashlib.sha256((linea + "|" + ",".join(ids)).encode()).hexdigest()[:16]
        lineas.append(
            (
                clave,
                linea,
                clase,
                motivo,
                n[0],
                n[-1],
                len(n),
                len(c),
                sum(c.values()),
                min(c),
                max(c),
                ",".join(sorted(a["sentidos"][patron])) or "—",
                " ".join(ids),
            )
        )
    tabla_tsv(
        salida / "patrones.tsv",
        "patrón línea clasificación criterio origen destino paradas días trenes_día primera última direction_id estaciones_en_orden",
        lineas,
    )
    tabla_tsv(
        salida / "estaciones-e1.tsv",
        "id estación",
        sorted((v, k) for k, v in a["estaciones"].items()),
    )
    tabla_tsv(
        salida / "arroa.tsv",
        "fecha origen destino salida llegada sale_Zumaia llega_Deba",
        sorted(a["omitidas"]),
    )
    cont = a["servicios"]
    tabla_tsv(
        salida / "calendario-e1.tsv",
        "fecha regionales locales por_revisar saltos_en_Arroa estado",
        [
            (
                d,
                cont[d, "regional"],
                cont[d, "excluido"],
                cont[d, "revisar"],
                a["por_dia"][d],
                "con oferta" if a["ofertas"].get(d) else "horario no disponible",
            )
            for d in intervalo(max(CORTE, a["inicio"]), a["fin"])
        ],
    )


def en_visor(directorio, gtfs, a):
    acta = json.loads((directorio / "acta.json").read_bytes())
    huellas = {x["ruta"]: x["sha256"] for x in acta["ficheros"]}

    def leer(k):
        data = (directorio / k).read_bytes()
        exigir(huellas[k] == hashlib.sha256(data).hexdigest(), "Se ha alterado " + k)
        return json.loads(data)

    nodos = leer("index.json")["nodes"]
    operadores = sorted({x["operator_id"].casefold() for x in leer("coverage.json")["datasets"]})
    exigir(
        not set(operadores) & {"et", "euskotren", "eusko trenbideak"},
        "Revisar el cruce al incorporar Euskotren",
    )
    with ZipFile(gtfs) as z:
        estaciones = tabla(z, "stops", "stop_id")
    geod = Geod(ellps="GRS80")
    vecinos = []
    for nombre, codigo in sorted(a["estaciones"].items()):
        v = estaciones[codigo]
        for n in nodos:
            if abs(n["lat"] - float(v["stop_lat"])) > 0.003:
                continue
            metros = geod.inv(n["lon"], n["lat"], float(v["stop_lon"]), float(v["stop_lat"]))[2]
            if metros <= 250:
                vecinos.append([nombre, n["id"], round(metros)])
    return dict(
        commit=acta["commit"],
        operadores=operadores,
        nodos=len(nodos),
        estaciones_e1=len(a["estaciones"]),
        proximidad_250m=vecinos,
    )


def calcular(archivos):
    datos = {k: inventario(archivos[k]) for k in ("pan17", "pan18", "transitous19")}
    resultados = {k: resumen(a) for k, a in datos.items()}
    for uno, dos in (("pan17", "pan18"), ("pan18", "transitous19")):
        resultados[uno + "_a_" + dos] = contrastar(datos[uno], datos[dos])
    horarios = cuadro(archivos["vuelta"])
    resultados["filas_del_cuadro_con_parada_en_Arroa"] = len(horarios)
    return resultados, datos["transitous19"]


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("originales", type=Path)
    cli.add_argument("salida", type=Path)
    cli.add_argument("--visor", type=Path)
    args = cli.parse_args()
    archivos = {}
    catalogo = json.loads((CARPETA / "fuentes.json").read_bytes())
    for k in ("pan17", "pan18", "transitous19", "vuelta"):
        f = catalogo[k]
        p = args.originales / f["fichero"]
        exigir(hashlib.sha256(p.read_bytes()).hexdigest() == f["sha256"], "Revisar edición " + k)
        archivos[k] = p
    res, a = calcular(archivos)
    if args.visor:
        res["visor"] = en_visor(args.visor, archivos["transitous19"], a)
    args.salida.mkdir(parents=True, exist_ok=True)
    (args.salida / "medicion.json").write_text(
        json.dumps(res, ensure_ascii=False, indent=2, default=str) + "\n"
    )
    escribir(a, args.salida)


if __name__ == "__main__":
    main()
