"""Reproduce la proyección sin sumar dos veces los ciclos de datos compartidos."""

import csv
import json
import math
import statistics
from collections import Counter
from datetime import datetime
from itertools import pairwise
from pathlib import Path

HERE = Path(__file__).parent
SPECIAL = set(
    "206 270-fr 677000 508 136 158 186 800 810 740 762 770 780 790 430-sur 428 240".split()
)


def read(path: str) -> list[dict[str, str]]:
    with (HERE / path).open() as source:
        return list(csv.DictReader(source, delimiter="\t"))


def revisiones(ejes, plan):
    """Asignar una vez cada eje parcial, incluidas las dudas de itinerario sin déficit de metros."""
    abiertos = set()
    conocidos = set()
    for fila in ejes:
        codigo = fila["id"]
        if codigo in conocidos:
            raise ValueError(f"Eje repetido: {codigo}")
        conocidos.add(codigo)
        objetivo, coincidente, revisado = (
            int(fila[campo + "_m"]) for campo in ("referencia", "coincidencia", "revisado")
        )
        if not (0 <= revisado <= coincidente <= objetivo and objetivo > 0):
            raise ValueError(f"Longitudes incoherentes para {codigo}")
        if coincidente > 0 and revisado < objetivo and objetivo - coincidente < 30_000:
            abiertos.add(codigo)
    asignacion = {}
    grupos = set()
    activos = set()
    for fila in plan:
        grupo = fila["grupo"]
        codigos = fila["ejes"].split()
        if not grupo or grupo in grupos or not codigos or not fila["comprobación"].strip():
            raise ValueError(f"Revisar el grupo {grupo}")
        grupos.add(grupo)
        for codigo in codigos:
            if codigo not in conocidos or codigo in asignacion:
                raise ValueError(f"Eje desconocido o repetido en las revisiones: {codigo}")
            asignacion[codigo] = grupo
            if codigo in abiertos:
                activos.add(grupo)
    if pendientes := abiertos - asignacion.keys():
        raise ValueError(f"Ejes parciales sin plan: {sorted(pendientes)}")
    return abiertos, activos


def fin_comprobado(entrega, directorio=HERE):
    """Última comprobación de la entrega, sin sumar las esperas que se solapan."""
    registrado = datetime.fromisoformat(entrega["verificación_madrid"])
    if registrado.tzinfo is None:
        raise ValueError("Falta la zona horaria en la entrega")
    version = entrega["versión"]
    carpeta = directorio / version[:7]
    horas = [registrado]
    # Las entregas antiguas y los cambios exclusivos del visor pueden carecer
    # de cotejo de horarios. Conservamos las horas originales en los TSV.
    # Las consultas específicas a la API pueden terminar después del visor
    # y del cotejo general. Cada entrega guarda esas consultas con su propio nombre.
    for archivo in carpeta.glob("*.json"):
        nombre = archivo.stem
        datos = json.loads(archivo.read_text())
        if nombre not in ("servicios", "visor", "mapa"):
            if not isinstance(datos, dict) or "consultado" not in datos:
                continue
            if datos.get("commit") != version:
                raise ValueError(f"{archivo} corresponde a otra versión")
        if datos.get("commit") not in (None, version):
            raise ValueError(f"{archivo} corresponde a otra versión")
        if nombre == "servicios":
            referencias = [datos.get("fin")]
        elif nombre == "visor":
            referencias = [datos.get(vista, {}).get("fin") for vista in ("escritorio", "movil")]
        elif nombre == "mapa":
            referencias = [x.get("comprobado") for x in datos.get("equipos", [])]
        else:
            referencias = [datos["consultado"]]
        for valor in referencias:
            if not valor:
                continue
            fecha = datetime.fromisoformat(valor)
            if fecha.tzinfo is None:
                raise ValueError(f"Falta la zona horaria en {archivo}")
            horas.append(fecha.astimezone(registrado.tzinfo))
    return max(horas).replace(microsecond=0)


def hasta_verificar(ciclos, finales):
    """Desde la apertura de cada PR hasta el último control en producción."""
    duraciones = []
    for fila in ciclos:
        inicio = datetime.fromisoformat(fila["apertura_madrid"])
        fin = finales[fila["PR"]]
        if fin < inicio:
            raise ValueError("La comprobación precede a la apertura de la PR")
        duraciones.append(round((fin - inicio).total_seconds()))
    return duraciones


def pendientes(plan, entregas, grupos, ejes_abiertos):
    """Una incidencia cubierta vale un turno aunque hayan hecho falta varias PR."""
    finalizadas = {r["incidencia"] for r in entregas if r["pr"] and r["verificación_madrid"]}
    zonas = {e: f["grupo"] for f in grupos for e in f["ejes"].split() if e in ejes_abiertos}
    tareas = set()
    ramas = set()
    pendientes = []
    cubiertas = set()
    for fila in plan:
        numero = fila["incidencia"]
        rama = fila["rama"]
        if (
            not numero.isdigit()
            or numero in tareas
            or not rama.startswith("codex/")
            or rama in ramas
            or not fila["trabajo"].strip()
        ):
            raise ValueError(f"Tarea o rama ausente o repetida en {numero}")
        tareas.add(numero)
        ramas.add(rama)
        if numero in finalizadas:
            continue
        pendientes.append(numero)
        if eje := fila["grupo_cubierto_por_completo"]:
            if (
                eje not in zonas
                or zonas[eje] in cubiertas
                or list(zonas.values()).count(zonas[eje]) != 1
            ):
                raise ValueError(f"Revisar el cruce entre la entrega {numero} y el eje {eje}")
            cubiertas.add(zonas[eje])
    return pendientes, cubiertas


def proyectar(intervalos, cantidad, cubiertas, minimo, maximo, auditoria, por_zona):
    """Comparar dos calendarios de trabajo. Reservar la auditoría una sola vez."""
    muestra = intervalos[-20:]
    if len(muestra) != 20 or min(muestra) <= 0 or not 0 <= cubiertas <= cantidad:
        raise ValueError("Muestra o solapamiento inválido")
    # El cuartil inclusivo se mantiene dentro de la muestra de tiempos positivos.
    p25, _, p75 = statistics.quantiles(muestra, n=4, method="inclusive")
    cola = (cantidad * round(p25), cantidad * round(p75))
    # El resto de grupos puede investigarse mientras se verifica la cola.
    # El escenario lento separa ese trabajo cuando exige otras entregas.
    bajo = max(minimo, cola[0] + auditoria)
    alto = cola[1] + maximo - por_zona * cubiertas
    if bajo > alto:
        raise ValueError("Previsión invertida")
    return bajo, alto, cola


def estimate() -> None:
    families = read("preparacion-123/familias.tsv")
    ejes = read("revision-144/ejes.tsv")
    parciales, revisiones_activas = revisiones(ejes, read("plan_parciales.tsv"))
    print("Parciales", len(parciales), "grupos", len(revisiones_activas))
    pending = {row["id"] for row in ejes if int(row["coincidencia_m"]) == 0}
    seen: set[str] = set()
    groups: Counter[str] = Counter()
    for family in families:
        axes = set(family["ejes"].split())
        if axes.isdisjoint(pending):
            continue
        if not (axes <= pending) or seen & axes:
            raise ValueError(f"Revisar el reparto de {axes}")
        seen |= axes
        n = int(family["tramos"])
        if axes & SPECIAL or n > 20:
            groups["compleja"] += 1
        elif n <= 3:
            groups["breve"] += 1
        else:
            groups["media"] += 1
    if seen != pending:
        raise ValueError(f"Sin grupo para {pending - seen}")
    # Una primera coincidencia no cubre el resto de un corredor. Se asigna un
    # turno propio a las prolongaciones grandes, aparte de los ajustes locales.
    # Se contrasta el acceso común asturiano en el estudio de la rampa de Pajares.
    extensions = {
        row["id"]
        for row in ejes
        if int(row["coincidencia_m"]) > 0
        and int(row["referencia_m"]) - int(row["coincidencia_m"]) >= 30_000
    }
    extra = {"130" if code == "984" else code for code in extensions}
    print("Prolongaciones", len(extra), sorted(extensions))
    rows = {r["pr"]: r for r in read("entregas.tsv")}
    ids = (
        "382",
        "384",
        "387",
        "389",
        "392",
        "395",
        "397",
        "401",
        "412",
        "413",
        "416",
        "418",
        "423",
        "426",
        "430",
        "434",
        "438",
        "447",
        "449",
        "450",
        "451",
        "452",
        "454",
        "456",
        "459",
        "465",
        "468",
        "470",
        "475",
        "477",
        "479",
        "481",
        "486",
        "487",
        "490",
        "491",
        "492",
        "493",
        "495",
        "498",
        "500",
        "503",
        "507",
        "509",
        "511",
        "512",
        "514",
        "518",
        "521",
        "524",
        "526",
        "527",
        "532",
        "534",
        "539",
        "544",
        "546",
        "550",
        "551",
        "553",
        "555",
        "557",
        "558",
        "560",
        "562",
        "565",
        "568",
        "569",
        "571",
        "575",
        "577",
        "579",
        "580",
        "581",
        "583",
        "585",
        "586",
        "588",
        "591",
        "593",
        "595",
        "596",
        "597",
        "600",
        "601",
        "603",
        "605",
        "606",
        "608",
        "611",
        "614",
        "617",
        "619",
        "621",
        "623",
        "627",
        "634",
        "646",
        "650",
        "653",
        "656",
        "659",
        "661",
        "662",
        "663",
        "666",
        "669",
        "670",
        "673",
        "675",
        "678",
        "680",
        "683",
        "685",
        "687",
        "689",
        "705",
        "721",
        "728",
        "734",
        "736",
        "739",
        "741",
        "742",
        "745",
        "748",
        "749",
        "750",
        "751",
        "754",
        "760",
        "761",
        "762",
        "764",
        "766",
        "767",
        "768",
        "769",
        "773",
        "774",
        "775",
        "776",
        "777",
        "778",
        "779",
        "780",
        "781",
    )
    finales = {k: fin_comprobado(v) for k, v in rows.items() if k}
    dates = [finales[key] for key in ids]
    minutes = [(b - a).total_seconds() / 60 for a, b in pairwise(dates)]
    cadence = round(statistics.median(minutes))
    turn = max(finales["392"], datetime.fromisoformat("2026-12-16T19:24:42+01:00"))
    end = dates[ids.index("395")]
    quick = round((end - turn).total_seconds() / 60)
    start = datetime.fromisoformat(rows["395"]["inicio_madrid"])
    gross = round((end - start).total_seconds() / 60)
    border_turn = max(end, datetime.fromisoformat("2026-12-16T20:07:04+01:00"))
    border = dates[ids.index("397")]
    border_start = datetime.fromisoformat(rows["397"]["inicio_madrid"])
    print(
        "Dos ramales y dos accesos fronterizos. Turno y duración completa (s)",
        [
            (int((e - t).total_seconds()), int((e - s).total_seconds()))
            for e, t, s in [(end, turn, start), (border, border_turn, border_start)]
        ],
    )
    cycles = read("preparacion-1/ciclos.tsv")
    print(
        "Ciclos desde apertura (s)",
        len(cycles),
        statistics.median(hasta_verificar(cycles, finales)),
    )
    print(
        "Intervalos entre entregas de datos (min)",
        [round(n, 2) for n in minutes],
        cadence,
    )
    print("Ejes", len(pending), "grupos", sum(groups.values()))
    tasks = [
        ("Ramales y accesos", groups["breve"], quick, gross),
        ("Corredores medios", groups["media"], 55, gross),
        ("Corredores complejos", groups["compleja"], 100, 2 * gross),
        ("Ampliaciones", len(extra), 100, 2 * gross),
        ("Revisiones", len(revisiones_activas), cadence, 132),
        ("Horarios e incidencias", 2, cadence, 132),
        ("Otros operadores", 1, 100, 2 * gross),
        ("Auditoría", 1, 73, 132),
    ]
    first = last = 0
    for name, count, low, high in tasks:
        first += count * low
        last += count * high
        print(name, count, low, high)
    por_hacer, cubiertas = pendientes(
        read("plan_entregas.tsv"), read("entregas.tsv"), read("plan_parciales.tsv"), parciales
    )
    print("Cálculo por grupos", first, last)
    first, last, cola = proyectar(minutes, len(por_hacer), len(cubiertas), first, last, 73, 132)
    print("Preparadas", len(por_hacer), *cola)
    print("Pendientes", *por_hacer)
    print("Zonas en la cola", len(cubiertas), sorted(cubiertas))
    print("Minutos", first, last)
    print("Horas", first // 60, math.ceil(last / 60))


if __name__ == "__main__":
    estimate()
