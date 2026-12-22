"""Cruce temporal y espacial de la 842. Las fechas son de circulación en Madrid."""

import argparse
import hashlib
import json
import sys
from datetime import date, datetime
from itertools import pairwise
from pathlib import Path

AQUI = Path(__file__).resolve().parent
RAIZ = AQUI.parents[1]
sys.path.insert(0, str(RAIZ))
import conxo  # noqa: E402
from horarios import read_trains  # noqa: E402

CONSULTA = "2026-12-22"
GTFS = "google_transit_av_ld_md_2026-12-19.zip"
HUELLA = "45dbadd991f5648eef68554c65aa91369730ebe79667e6ffefac937df430ff08"


def guardar(ruta, datos):
    ruta.write_text(json.dumps(datos, ensure_ascii=False, indent=2) + "\n")


def directo():
    doc = json.loads((AQUI / "renfe.json").read_bytes())
    tramos, arbol = conxo.catalogo()
    registros = []
    for p in doc["posiciones"]:
        zona = conxo.localizar(tramos, arbol, list(tramos), p)
        if zona is not None:
            registros.append((datetime.fromisoformat(p["consulta"]), *zona, p["viaje"]))
    paso = conxo.elegir(registros, "04384")
    if not paso:
        raise ValueError("Falta el paso del 20 en la captura directa")
    (dato,) = (p for p in doc["posiciones"] if p["consulta"] == paso[2].isoformat())
    return dato, datetime.fromtimestamp(int(dato["cabecera"]), conxo.ZONA)


def cruzar():
    entrega = RAIZ / "originales" / GTFS
    if hashlib.sha256(entrega.read_bytes()).hexdigest() != HUELLA:
        raise ValueError("Se necesita el GTFS de Renfe vigente el 20 y el 21")
    servicios, _, _ = read_trains("renfe", entrega)
    if any(t.number == "04515" and date(2026, 12, 20) in t.dates for t in servicios):
        raise ValueError("Revisar la excepción del 04515 el día 20")
    dato, cabecera = directo()
    filas = []
    pasos = conxo.pasos(AQUI)
    if set(pasos) != {
        (date(2026, 12, 20), "04384"),
        (date(2026, 12, 21), "04384"),
        (date(2026, 12, 21), "04515"),
    }:
        raise ValueError("Revisar el conjunto de observaciones")
    for (dia, numero), (viaje, a, b, c, d, alternativa) in pasos.items():
        (tren,) = (t for t in servicios if t.number == numero and dia in t.dates)
        origen, destino = ("22100", "23008") if numero == "04515" else ("23008", "22100")
        ((salida, llegada),) = (
            (s, t) for s, t in pairwise(tren.calls) if (s.stop, t.stop) == (origen, destino)
        )
        if not (
            salida.departure < a.hour * 3600 + a.minute * 60 + a.second
            and c.hour * 3600 + c.minute * 60 + c.second < llegada.arrival
        ):
            raise ValueError("Observación fuera del intervalo entre paradas")
        fila = dict(
            fecha=dia.isoformat(),
            numero=numero,
            viaje_posiciones=viaje,
            viaje_gtfs=tren.trip,
            origen=origen,
            salida=salida.departure,
            destino=destino,
            llegada=llegada.arrival,
            antes=a.isoformat(),
            enlace=b.isoformat(),
            despues=c.isoformat(),
            distancia_m=d,
            otra_seccion_m=alternativa,
        )
        if dia.day == 20:
            if (
                dato["viaje"] != viaje
                or abs((datetime.fromisoformat(dato["consulta"]) - b).total_seconds()) > 60
            ):
                raise ValueError("Revisar el contraste con el fichero del operador")
            fila.update(consulta_directa=dato["consulta"], cabecera_directa=cabecera.isoformat())
        filas.append(fila)
    return filas


def configurar():
    conxo.INICIO = date(2026, 12, 20)
    conxo.FIN = date(2026, 12, 21)
    conxo.NOMBRE = f"conxo-renfe_{CONSULTA}.csv.gz"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--extraer", type=Path, help="Carpeta con los dos CSV comprimidos de Valfiguer"
    )
    parser.add_argument("--destino", type=Path, help="Carpeta nueva para reconstruir el extracto")
    args = parser.parse_args()
    configurar()
    if args.extraer or args.destino:
        if not (args.extraer and args.destino):
            parser.error("Indicar los originales y el destino juntos")
        conxo.extraer(args.extraer, args.destino)
        path = args.destino / "fuentes.json"
        registro = json.loads(path.read_bytes())
        registro["consulta"] = CONSULTA
        guardar(path, registro)
        print(registro["sha256_csv"])
        return
    filas = cruzar()
    if filas != json.loads((AQUI / "resultados.json").read_bytes()):
        raise ValueError("Han cambiado las observaciones o su correspondencia")
    for f in filas:
        print(f["enlace"], f["numero"], f["viaje_gtfs"])


if __name__ == "__main__":
    main()
