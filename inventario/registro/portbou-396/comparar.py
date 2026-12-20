"""Cruce diario de la R11 en Portbou. Solo usa los dos originales de Renfe."""

import csv
import sys
from datetime import date
from pathlib import Path

from horarios import combine, read_trains
from r11 import VUELTAS

ORIGINALES = Path(__file__).resolve().parents[2] / "originales"
CORTE = date(2026, 12, 20)
INICIO, FIN = date(2026, 12, 22), date(2027, 1, 6)
FESTIVOS = {date.fromisoformat(d) for d in ("2026-12-25", "2026-12-26", "2027-01-01", "2027-01-06")}
# Columnas de Portbou y Cervera de la Marenda del cuadro de Navidad de Rodalies.
# La última hora coincide con la salida del regreso. No indica la llegada.
CUADRO = {"15904": ("10:00", "10:12"), "15916": ("15:52", "16:04"), "15918": ("17:52", "18:04")}


def indexar(fuente, nombre):
    trenes, _, avisos = read_trains(fuente, ORIGINALES / nombre)
    dias = {}
    for tren in combine(trenes, avisos):
        if tren.number not in VUELTAS and tren.number not in VUELTAS.values():
            continue
        for dia in sorted(tren.dates):
            if dia < CORTE:
                continue
            clave = dia, tren.number
            if clave in dias:
                raise ValueError(f"{dia} {tren.number} con varias ofertas en {fuente}")
            dias[clave] = tren
    return dias


def hora(t):
    if t % 60:
        raise ValueError("Revisar los segundos de la parada")
    return f"{t // 3600:02}:{t // 60 % 60:02}"


def comprobar():
    md = indexar("renfe", "google_transit_av_ld_md_2026-12-20.zip")
    reg = indexar("rodalies", "rodalies_2026-12-18.zip")
    if set(reg) - set(md):
        raise ValueError("Hay fechas exclusivas del horario regional")
    ultima = max(d for d, _ in reg)
    vistos = set()
    for (dia, numero), ida in sorted(md.items()):
        if numero not in VUELTAS:
            continue
        vuelta = md[dia, VUELTAS[numero]]
        if ida.sequence[-2:] != ("79315", "79316") or vuelta.sequence != ("79316", "79315"):
            raise ValueError("Revisar los extremos comerciales")
        if not (ida.calls[-1].alighting and vuelta.calls[0].boarding and vuelta.calls[1].alighting):
            raise ValueError("Revisar los permisos del enlace")
        catalana = reg.get((dia, numero))
        llega, sale, cerbere, regreso = "", "", "", ""
        estado = "fuera del periodo regional"
        cuadro = ("", "")
        if catalana:
            if catalana.label != "R11":
                raise ValueError("Revisar el tipo de servicio")
            if catalana.sequence == ida.sequence[:-1]:
                estado = "el regional termina en Portbou"
                llega = hora(catalana.calls[-1].arrival)
            elif catalana.sequence == ida.sequence + ("79315",):
                port, cer, fin = catalana.calls[-3:]
                if (cer.departure, fin.arrival) != (
                    vuelta.calls[0].departure,
                    vuelta.calls[1].arrival,
                ):
                    raise ValueError("La oferta de vuelta no coincide")
                llega, sale = hora(port.arrival), hora(port.departure)
                cerbere, regreso = hora(cer.arrival), hora(cer.departure)
                diferencias = [
                    nombre
                    for nombre, t, u in (
                        ("llegada a Portbou", llega, hora(ida.calls[-2].arrival)),
                        ("salida de Portbou", sale, hora(ida.calls[-2].departure)),
                        ("llegada a Cerbère", cerbere, hora(ida.calls[-1].arrival)),
                    )
                    if t != u
                ]
                estado = ", ".join(diferencias) or "coinciden"
            else:
                raise ValueError(f"Revisar paradas de {numero} el {dia}")
        elif dia <= ultima:
            estado = "solo oferta nacional"
        if numero in CUADRO and INICIO <= dia <= FIN:
            cuadro = CUADRO[numero]
            if (sale, regreso) != cuadro:
                raise ValueError(f"Revisar el cuadro de Navidad el {dia}")
            vistos.add((dia, numero))
        yield (
            dia,
            numero,
            hora(ida.calls[-2].arrival),
            llega,
            hora(ida.calls[-2].departure),
            sale,
            hora(ida.calls[-1].arrival),
            cerbere,
            VUELTAS[numero],
            hora(vuelta.calls[0].departure),
            regreso,
            *cuadro,
            estado,
        )
    esperados = {
        (d, n)
        for pos in range(INICIO.toordinal(), FIN.toordinal() + 1)
        for d in (date.fromordinal(pos),)
        for n in CUADRO
        if n == "15918" or d.weekday() < 5 and d not in FESTIVOS
    }
    if vistos != esperados:
        raise ValueError(f"Revisar las fechas del cuadro de Navidad {vistos ^ esperados}")


if __name__ == "__main__":
    filas = list(comprobar())
    tabla = csv.writer(sys.stdout, delimiter="\t", lineterminator="\n")
    tabla.writerow(
        (
            "fecha",
            "ida",
            "llega_portbou_md",
            "llega_portbou_r11",
            "sale_portbou_md",
            "sale_portbou_r11",
            "llega_cerbère_md",
            "llega_cerbère_r11",
            "vuelta",
            "sale_cerbère_md",
            "sale_cerbère_r11",
            "portbou_navidad",
            "cerbère_navidad",
            "contraste",
        )
    )
    tabla.writerows(filas)
