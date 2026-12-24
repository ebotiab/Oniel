"""Cruce de los tres servicios entre el Duranguesado y el Bajo Deba de la E1."""

from collections import Counter
from datetime import date

DURANGO = "Durango"
EIBAR = "Eibar"
ELGOIBAR = "Elgoibar"
ESTACIONES = (
    DURANGO,
    "Traña-Abadiño",
    "Berriz",
    "Zaldibar",
    "Ermua",
    "Errotabarri-Ermua",
    "San Lorentzo-Ermua",
    "Unibertsitatea-Eibar",
    "Amaña-Eibar",
    "Ardantza-Eibar",
    EIBAR,
    "Azitain-Eibar",
    ELGOIBAR,
)


def diciembre(*dias):
    return {date(2026, 12, d) for d in dias}


# Minuto de salida en cada parada, también en los puntos de cruce. Durango se
# alcanza a las 07:58:59 en la copia y el cuadro indica 07:58.
IDA = "06:09 06:11 06:16 06:21 06:31 06:32 06:34 06:36 06:38 06:39 06:41 06:43 06:51"
VUELTA = "07:19 07:27 07:29 07:31 07:33 07:34 07:36 07:38 07:39 07:48 07:52 07:56 07:58"
ESPECIAL = "20:41 20:43 20:45 20:46 20:48 20:50 20:51 21:01 21:05 21:09 21:11"
SERVICIOS = {
    (DURANGO, ELGOIBAR): (ESTACIONES, IDA, diciembre(21, 22, 23, 24, 28, 29, 30, 31)),
    (ELGOIBAR, DURANGO): (
        ESTACIONES[::-1],
        VUELTA,
        diciembre(20, 27) | {date(2027, 1, d) for d in (3, 10, 17, 24)},
    ),
    (EIBAR, DURANGO): (ESTACIONES[10::-1], ESPECIAL, diciembre(24, 31)),
}


def dias_nuevos(desde):
    # La edición del 23 incorpora cuatro fechas. Se señala el festivo del 6
    # como pendiente hasta comprobar el programa que aplica el operador.
    if desde == date(2026, 12, 23):
        return {date(2027, 1, n) for n in (4, 5, 6, 7)}
    # La del 24 completa enero y pasa el 6 a horario de festivo.
    if desde == date(2026, 12, 24):
        enero = (date(2027, 1, n) for n in range(4, 30))
        return {d for d in enero if d.weekday() < 5 and d.day != 6}
    return set()


def fechas(servicio, desde, hasta):
    dias = SERVICIOS[servicio][2]
    if servicio == (DURANGO, ELGOIBAR):
        dias = dias | dias_nuevos(desde)
    # El último domingo de enero aparece en la edición del 22 de diciembre.
    if servicio == (ELGOIBAR, DURANGO):
        dias = dias | {date(2027, 1, 31)}
    return {d for d in dias if desde <= d <= hasta}


def identificar(nombres, horas, dias, desde=date(2026, 12, 19), hasta=date(2027, 1, 24)):
    clave = nombres[0], nombres[-1]
    servicio = SERVICIOS.get(clave)
    if not servicio:
        raise ValueError(f"Sentido sin comprobar en la E1 {clave}")
    paradas, minutos, _ = servicio
    calendario = fechas(clave, desde, hasta)
    if tuple(nombres) != paradas or " ".join(horas) != minutos:
        raise ValueError(f"Revisar el cuadro de la E1 {clave}")
    if not dias or not set(dias) <= calendario:
        raise ValueError(f"Revisar las fechas del servicio de la E1 {clave}")
    return [(clave, d) for d in dias]


def revisar(trenes, estaciones, desde=date(2026, 12, 19), hasta=date(2027, 1, 24)):
    """Compara también los trenes cortos con el trayecto ordinario hasta Matiko."""
    esperados = Counter((k, d) for k in SERVICIOS for d in fechas(k, desde, hasta))
    vistos = Counter()
    largos = Counter()
    prefijos = set()
    for tren in trenes:
        nombres = [
            estaciones[estaciones[t.stop].get("parent_station") or t.stop]["stop_name"]
            for t in tren.calls
        ]
        horas = [f"{t.departure // 3600:02}:{t.departure % 3600 // 60:02}" for t in tren.calls]
        clave = nombres[0], nombres[-1]
        if clave in SERVICIOS:
            vistos.update(identificar(nombres, horas, tren.dates, desde, hasta))
        if nombres[0] == EIBAR and horas[0] == "20:41":
            if nombres[-1] == "Matiko-Bilbao":
                largos.update(tren.dates)
            elif nombres[-1] != DURANGO:
                raise ValueError("Revisar el destino desde Eibar")
            prefijos.add(
                tuple(
                    (n, t.arrival, t.departure)
                    for n, t in zip(nombres[:11], tren.calls[:11], strict=True)
                )
            )
    if vistos != esperados:
        raise ValueError("Faltan circulaciones de la E1 o aparecen duplicadas")
    if len(prefijos) != 1 or largos != Counter(
        d for d in diciembre(21, 22, 23, 28, 29, 30) | dias_nuevos(desde) if desde <= d <= hasta
    ):
        raise ValueError("No se confirma el primer tramo del tren de Eibar a Matiko")


def cuadros(ida, vuelta):
    """Cotejar los minutos con los cuadros enlazados en la ficha de Euskotren."""
    import hashlib
    import json
    import subprocess
    from pathlib import Path

    root = Path(__file__).parent
    fuentes = json.loads((root / "registro/euskotren-375/fuentes.json").read_text())
    for nombre, ruta, minutos in (("ida", ida, IDA), ("vuelta", vuelta, VUELTA)):
        if hashlib.sha256(Path(ruta).read_bytes()).hexdigest() != fuentes[nombre]["sha256"]:
            raise ValueError(f"Otra edición del cuadro de {nombre}")
        salida = subprocess.run(
            ["pdftotext", "-layout", str(Path(ruta).resolve()), "-"],
            capture_output=True,
            check=True,
        )
        paginas = [p for p in salida.stdout.decode().split("\f") if p.strip()]
        secuencia = " ".join(h.lstrip("0") for h in minutos.split())
        if len(paginas) != 2 or not all(" ".join(p.split()).count(secuencia) == 1 for p in paginas):
            raise ValueError(f"No se localizan las horas de {nombre} en ambas páginas")
        print(nombre, minutos)


def main():
    import argparse
    import json
    from pathlib import Path

    from horarios import read_trains

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ida", type=Path)
    parser.add_argument("vuelta", type=Path)
    args = parser.parse_args()
    cuadros(args.ida, args.vuelta)
    root = Path(__file__).parent
    fuentes = json.loads((root / "fuentes.json").read_text())
    viajes, estaciones, errores = read_trains(
        "euskotren", root / fuentes["euskotren-20261221"]["archivo"]
    )
    if errores:
        raise ValueError(errores)
    revisar(viajes, estaciones)
    for (a, b), (_, _, dias) in SERVICIOS.items():
        print(a, b, len(dias), *sorted(dias))


if __name__ == "__main__":
    main()
