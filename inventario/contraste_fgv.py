"""Contraste de la oferta de FGV. No crea trenes ni geometrías para el visor."""

import argparse
import csv
import hashlib
import io
import json
import sqlite3
from collections import Counter, defaultdict
from datetime import date, timedelta
from pathlib import Path
from zipfile import ZipFile

import shapely
from pyproj import Transformer

CORTE = date(2026, 12, 20)
DIAS = "monday tuesday wednesday thursday friday saturday sunday".split()
TRAM = {
    "1": "tren-TRAM urbano y de cercanías",
    "9": "cercanías",
    **dict.fromkeys("2345", "tranvía"),
}
METRO = {**dict.fromkeys("123579", "metro"), **dict.fromkeys(("4", "6", "8", "10"), "tranvía")}
REGISTRO = Path(__file__).parent / "registro" / "fgv-376"


def exigir(ok, msg):
    if not ok:
        raise ValueError(msg)


def calendario(semanas, excepciones):
    fechas = defaultdict(set)
    for sem in semanas:
        d = date.fromisoformat(sem["start_date"].strip())
        fin = date.fromisoformat(sem["end_date"].strip())
        exigir(d <= fin, "Fechas invertidas")
        while d <= fin:
            if sem[DIAS[d.weekday()]].strip() == "1":
                fechas[sem["service_id"]].add(d)
            d += timedelta(days=1)
    cambios = set()
    for e in excepciones:
        d = date.fromisoformat(e["date"].strip())
        s = e["service_id"]
        exigir((s, d) not in cambios and e["exception_type"] in ("1", "2"), "Excepción ambigua")
        cambios.add((s, d))
        if e["exception_type"] == "1":
            fechas[s].add(d)
        else:
            fechas[s].discard(d)
    return fechas


def producto(red, linea):
    grupos = {"Alicante": TRAM, "València": METRO}
    exigir(
        red in grupos and linea in grupos[red], f"Servicio pendiente de clasificar {red} L{linea}"
    )
    return grupos[red][linea]


def leer(origen, red):
    with ZipFile(origen) as z:

        def tabla(n):
            with z.open(n + ".txt") as f:
                yield from csv.DictReader(
                    io.TextIOWrapper(f, encoding="utf-8-sig"), skipinitialspace=True
                )

        def indice(n, k):
            filas = list(tabla(n))
            r = {f[k]: f for f in filas}
            exigir(len(r) == len(filas), "Identificadores repetidos en " + n)
            return r

        rutas = indice("routes", "route_id")
        estaciones = indice("stops", "stop_id")
        viajes = indice("trips", "trip_id")
        fechas = calendario(
            tabla("calendar") if "calendar.txt" in z.namelist() else (), tabla("calendar_dates")
        )
        paradas = defaultdict(list)
        for p in tabla("stop_times"):
            paradas[p["trip_id"]].append(
                (int(p["stop_sequence"]), p["stop_id"], p["arrival_time"], p["departure_time"])
            )
        exigir(set(paradas) == set(viajes), "Viajes sin paradas o paradas huérfanas")
        exigir(
            set(fechas) == {v["service_id"] for v in viajes.values()},
            "Fechas sin viaje o viaje sin fecha",
        )
    por_patron = defaultdict(Counter)
    fechas_patron = defaultdict(set)
    activos = defaultdict(Counter)
    servicios = defaultdict(set)
    ndias = defaultdict(Counter)
    usuarios = set()
    especiales = []
    for i, viaje in viajes.items():
        ruta = rutas[viaje["route_id"]]
        linea = ruta["route_short_name"]
        tipo = producto(red, linea)
        secuencia = sorted(paradas[i])
        ids = tuple(p[1] for p in secuencia)
        exigir(
            len(ids) >= 2
            and len({p[0] for p in secuencia}) == len(ids)
            and all(j in estaciones for j in ids),
            "Paradas no válidas",
        )
        dias = fechas[viaje["service_id"]]
        exigir(bool(dias), "Viaje sin fecha")
        clave = (linea, ids)
        n = por_patron[clave]
        n["fichas"] += 1
        n["tipo" + ruta["route_type"]] += 1
        if (ruta["route_type"] == "1") != (tipo == "metro") and (red, linea) != ("Alicante", "4"):
            especiales.append([linea, i, ids[0], ids[-1], ruta["route_type"]])
        validos = {d for d in dias if d >= CORTE}
        if not validos:
            continue
        usuarios.update(ids)
        n["vigentes"] += 1
        n["circulaciones"] += len(validos)
        fechas_patron[clave].update(validos)
        clave_hora = (linea, tuple(p[1:] for p in secuencia))
        grupo = "Alicante" if red == "Alicante" else "L10" if linea == "10" else tipo
        for d in validos:
            activos[d][clave_hora] += 1
            servicios[d].add(viaje["service_id"])
            ndias[grupo][d] += 1
    resumen = []
    for (linea, ids), n in sorted(por_patron.items()):
        ds = sorted(fechas_patron[linea, ids])
        resumen.append(
            dict(
                red=red,
                linea=linea,
                clase=producto(red, linea),
                origen=estaciones[ids[0]]["stop_name"],
                destino=estaciones[ids[-1]]["stop_name"],
                paradas=len(ids),
                huella=hashlib.sha256(",".join(ids).encode()).hexdigest()[:16],
                tipo0=n["tipo0"],
                tipo1=n["tipo1"],
                fichas=n["fichas"],
                vigentes=n["vigentes"],
                dias=len(ds),
                circulaciones=n["circulaciones"],
                desde=str(ds[0]) if ds else "—",
                hasta=str(ds[-1]) if ds else "—",
            )
        )
    dias = set.union(*fechas.values())
    cobertura = sorted(activos)
    return (
        dict(
            fichas=len(viajes),
            desde=str(min(dias)),
            hasta=str(max(dias)),
            patrones=len(resumen),
            patrones_vigentes=sum(p["dias"] > 0 for p in resumen),
            dias=len(cobertura),
            huecos=(cobertura[-1] - CORTE).days + 1 - len(cobertura),
            dias_con_varios_calendarios=sum(len(v) > 1 for v in servicios.values()),
            paradas=len(usuarios),
            circulaciones=sum(c.total() for c in activos.values()),
            duplicados=sum(c.total() - len(c) for c in activos.values()),
            excepciones_de_modo=sorted(especiales),
        ),
        resumen,
        activos,
        ndias,
        {i: estaciones[i] for i in sorted(usuarios)},
    )


def comparar(a, b):
    comunes = sorted(a.keys() & b.keys())
    exigir(bool(comunes), "Los ficheros no comparten fechas")
    resultado = []
    for d in comunes:
        resultado.append(
            dict(
                fecha=str(d),
                comunes=(a[d] & b[d]).total(),
                solo_operador=(a[d] - b[d]).total(),
                solo_copia=(b[d] - a[d]).total(),
            )
        )
    return resultado


# Recuadros sin sombreado de los cuatro calendarios oficiales, con servicio
# anunciado de 24 horas. Las salidas se comparan por hora local del reloj.
NOCHES_ALICANTE = {
    date(2027, m, d)
    for m, dias in (
        (6, range(20, 25)),
        (7, (2, 3, 9, 10, 16, 17, 23, 24, 30, 31)),
        (8, (6, 7, 13, 14, 20, 21, 27, 28)),
    )
    for d in dias
}
NOCHES_VALENCIA = {
    date(2026, 12, 31),
    *(date(2027, 3, d) for d in range(14, 19)),
    date(2027, 6, 23),
}


def noches(red, activos):
    especiales = NOCHES_ALICANTE if red == "Alicante" else NOCHES_VALENCIA
    totales = defaultdict(Counter)
    for d, viajes in activos.items():
        for (linea, paradas), n in viajes.items():
            hora = int(paradas[0][2].split(":")[0])
            noche = d + timedelta(days=hora // 24 - 1)
            if noche in especiales and 2 <= hora % 24 < 5:
                totales[noche][linea] += n
    return {str(d): dict(totales[d]) for d in sorted(especiales)}


def geometrias(db, capa, consulta):
    tabla = "RedGeneralitat.CatalogoFFCC." + capa
    srid = db.execute("select srs_id from gpkg_contents where table_name=?", (tabla,)).fetchone()
    exigir(srid == (25830,), "CRS inesperado en " + tabla)
    for wkb, info in db.execute("select geom," + consulta.replace("$", '"' + tabla + '"')):
        exigir(wkb[:2] == b"GP", "Cabecera del GeoPackage")
        indice = (wkb[3] >> 1) & 7
        largo = 8 + 8 * (0, 4, 6, 6, 8)[indice]
        yield shapely.from_wkb(wkb[largo:]), info


def contraste_icv(ruta, paradas):
    db = sqlite3.connect(ruta.resolve().as_uri() + "?mode=ro", uri=True)
    try:
        zonas, nombres = zip(
            *geometrias(
                db,
                "EstacionesYOtros",
                "nombre FROM $ WHERE estadofis_cas='En uso' AND estado_cas='Vigente' AND tipo_estfc_cas IN ('Estación','Apeadero')",
            ),
            strict=True,
        )
        ejes, codigos = zip(
            *geometrias(
                db,
                "RedFerrocarrilesGeneralitat",
                "nom_cataleg FROM $ WHERE uso_cas='Pasajeros' AND tipo_link_cas='Troncal' AND explotacion='SI'",
            ),
            strict=True,
        )
    finally:
        db.close()
    xy = Transformer.from_crs(4326, 25830, always_xy=True).transform
    oficiales = shapely.STRtree(zonas)
    lineas = shapely.STRtree(ejes)
    lejanas = []
    cods = set()
    for i, est in paradas.items():
        p = shapely.Point(*xy(float(est["stop_lon"]), float(est["stop_lat"])))
        j = oficiales.nearest(p)
        k = lineas.nearest(p)
        distancia = p.distance(zonas[j])
        distancia_via = p.distance(ejes[k])
        cods.add(codigos[k])
        if distancia > 100 or distancia_via > 100:
            lejanas.append(
                [
                    i,
                    est["stop_name"],
                    nombres[j],
                    round(distancia),
                    codigos[k],
                    round(distancia_via),
                ]
            )
    return dict(
        catalogo=len(zonas), tramos=len(ejes), corredores=sorted(cods), a_mas_de_100m=lejanas
    )


def saltos(red, activos):
    hallazgos = Counter()
    for viajes in activos.values():
        for (linea, paradas), n in viajes.items():
            for a, b in zip(paradas, paradas[1:], strict=False):
                if b[1] < a[2]:
                    hallazgos[linea, a[0], b[0]] += n
    return [[red, *p, n] for p, n in sorted(hallazgos.items())]


def en_visor(directorio, paradas):
    indice = json.loads((directorio / "index.json").read_bytes())
    cobertura = json.loads((directorio / "coverage.json").read_bytes())
    nodos = indice["nodes"]
    operadores = {d["operator_id"].casefold() for d in cobertura["datasets"]}
    exigir(
        not operadores
        & {"fgv", "metrovalencia", "tram", "ferrocarrils de la generalitat valenciana"},
        "Revisar el operador importado",
    )
    xy = Transformer.from_crs(4326, 25830, always_xy=True).transform
    puntos = shapely.points([xy(p["lon"], p["lat"]) for p in nodos])
    arbol = shapely.STRtree(puntos)
    vecinos = []
    for red, ests in paradas.items():
        for i, t in sorted(ests.items()):
            p = shapely.Point(*xy(float(t["stop_lon"]), float(t["stop_lat"])))
            for j in sorted(arbol.query(p, predicate="dwithin", distance=100)):
                vecinos.append(
                    [red, i, t["stop_name"], nodos[j]["id"], round(p.distance(puntos[j]))]
                )
    return dict(nodos=len(nodos), operadores=sorted(operadores), proximidad_100m=vecinos)


def totales(items):
    r = Counter()
    for p in items:
        r[p["linea"]] += p["circulaciones"]
    return dict(sorted(r.items()))


def calcular(ficheros, visor):
    resultado = {"corte": str(CORTE)}
    patrones = []
    operador = {}
    paradas = {}
    for nombre, red in (
        ("alicante", "Alicante"),
        ("valencia", "València"),
        ("transitous", "Alicante"),
    ):
        resumen, ps, activos, grupos, est = leer(ficheros[nombre], red)
        resultado[nombre] = resumen | {"circulaciones_por_linea": totales(ps)}
        if nombre == "transitous":
            resultado["comparacion"] = comparar(operador, activos)
            continue
        if nombre == "alicante":
            operador = activos
        patrones.extend(ps)
        paradas[red] = est
        resultado[nombre].update(
            inicios_02_a_05_en_noches_24h=noches(red, activos),
            saltos_hacia_atras=saltos(red, activos),
            icv=contraste_icv(ficheros["icv"], est),
            servicios_por_dia={
                grupo: dict(sorted(Counter(conteo.values()).items()))
                for grupo, conteo in grupos.items()
            },
        )
        if nombre == "alicante":
            resultado[nombre]["navidad"] = {
                str(d): c.total() for d, c in sorted(activos.items()) if d < date(2027, 1, 1)
            }
    if visor:
        resultado["visor"] = en_visor(visor, paradas)
    return resultado, patrones


def fuentes(carpeta):
    ficha = json.loads((REGISTRO / "fuentes.json").read_bytes())
    rutas = {}
    for k in ("alicante", "valencia", "transitous", "icv"):
        f = ficha[k]
        p = carpeta / f["fichero"]
        exigir(
            hashlib.sha256(p.read_bytes()).hexdigest() == f["sha256"],
            "Cambió la fuente. Revisar de nuevo los servicios de " + k,
        )
        rutas[k] = p
    return rutas


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("originales", type=Path)
    cli.add_argument("salida", type=Path)
    cli.add_argument("--visor", type=Path)
    args = cli.parse_args()
    res, ps = calcular(fuentes(args.originales), args.visor)
    args.salida.mkdir(exist_ok=True, parents=True)
    (args.salida / "medicion.json").write_text(
        json.dumps(res, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    )
    with (args.salida / "patrones.tsv").open("w", newline="") as f:
        tabla = csv.DictWriter(f, fieldnames=list(ps[0]), delimiter="\t", lineterminator="\n")
        tabla.writeheader()
        tabla.writerows(ps)


if __name__ == "__main__":
    main()
