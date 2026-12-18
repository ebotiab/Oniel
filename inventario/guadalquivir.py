"""Servicios de Jaén y del valle del Guadalquivir durante las obras del otoño de 2026."""

from dataclasses import replace
from datetime import date

from horarios import Call, Train, combine

# El aviso de Renfe se aplica a las ediciones que hemos cotejado. La fecha final es
# el límite del cuadro comprobado, no una fecha anunciada de vuelta de los trenes.
INICIO = date(2026, 9, 6)
FIN = date(2027, 1, 24)
CORTE = frozenset("03100 03001 50207 50300 50400 50403 50407 50408 50411 50410 56004 56009".split())
CARRETERA = {"13331", "13337", "35276", "35279"}
# Minutos de paso por Valdepeñas y hora del tren en Almuradiel.
ALMURADIEL = {
    "00694": (772, 753),
    "00697": (958, 978),
    "18034": (1184, 1204),
}
OFERTAS = frozenset(
    "35001 35003 35009 35011 35017 35073 35079 38001 38009 38011 38017 38035 38073 38079 38103 38283".split()
)


# El cuadro del Valle de Renfe del 13/10 incluye también ofertas sin
# autobús entre Palma y Córdoba. No son otro tren en la línea 400.
VALLE = frozenset("38015 38030 38031 38032 38103 38120".split())


def en_tren(t: Train):
    if not CORTE.intersection(t.sequence):
        return t
    n = t.number
    if not t.dates or min(t.dates) < INICIO or max(t.dates) > FIN:
        raise ValueError(f"Revisar el calendario de Jaén para {n}")
    if n in CARRETERA or set(t.sequence) <= {"03001", "50300", "50207"}:
        return None
    if n in ALMURADIEL:
        vecino, hora = ALMURADIEL[n]
        i = t.sequence.index("50102")
        parada = t.calls[i]
        sale = n == "00694"
        observado = parada.arrival if sale else parada.departure
        if observado != vecino * 60 or "50202" in t.sequence:
            raise ValueError(f"Revisar el transbordo en Almuradiel de {n}")
        extremo = Call("50202", hora * 60, hora * 60, sale, not sale)
        calls = (extremo,) + t.calls[i:] if sale else t.calls[: i + 1] + (extremo,)
    else:
        if n in {f"1803{i}" for i in range(8)}:
            enlace = "50202"
        elif n in {"13202", "13203", "13208", "13221", "13232", "13233"}:
            enlace = "50413"
        elif n in OFERTAS or n in {
            "13001",
            "13003",
            "13009",
            "13011",
            "13017",
            "13035",
            "13073",
            "13079",
            "13083",
        }:
            enlace = "50500"
        else:
            raise ValueError(f"Comprobar el modo del servicio {n} en la zona de Jaén")
        if t.sequence.count(enlace) != 1:
            raise ValueError(f"Falta un transbordo único de {n}")
        i = t.sequence.index(enlace)
        c = t.calls[i]
        if t.sequence[0] in ("03100", "50407"):
            calls = (replace(c, arrival=c.departure, alighting=False),) + t.calls[i + 1 :]
        elif t.sequence[-1] in ("03100", "50407"):
            calls = t.calls[:i] + (replace(c, departure=c.arrival, boarding=False),)
        else:
            raise ValueError(f"Comprobar el sentido de {n}")
    if len(calls) < 2 or any(c.stop in CORTE for c in calls):
        raise ValueError(f"Quedan paradas de carretera para {n}")
    return replace(t, calls=calls)


def mismo_tren(oferta: Train, principal: Train):
    """El billete puede cubrir solo parte del tren y omitir la hora de llegada."""
    if oferta.sequence[0] not in principal.sequence:
        return False
    i = principal.sequence.index(oferta.sequence[0])
    fin = i + len(oferta.calls)
    if principal.sequence[i:fin] != oferta.sequence:
        return False
    for j, (x, y) in enumerate(zip(oferta.calls, principal.calls[i:fin], strict=True)):
        if j and x.arrival != y.arrival:
            # Cuadro del Valle. En Posadas se publica solo la salida del regional.
            solo_salida = (
                x.stop == "50504" and x.arrival == x.departure == y.departure == y.arrival + 60
            )
            palma = (oferta.number, x.stop, x.arrival, y.arrival) == (
                "38079",
                "50506",
                35580,
                35520,
            )
            if not (solo_salida or palma):
                return False
        if j + 1 < len(oferta.calls) and x.departure != y.departure:
            if (oferta.number, x.stop, x.departure, y.departure) != (
                "38283",
                "50500",
                59580,
                59760,
            ):
                return False
    return True


def contrastar(originales, incidencias):
    """Quitar la carretera antes de comparar las variantes del billete de tren.

    Un autobús con más paradas no debe decidir los permisos de subida en el tren.
    Las dos ofertas de 13035 o 13083 coinciden en minutos y paradas desde Córdoba.
    """
    partes = []
    recortados = set()
    candidatos = set()
    for t in originales:
        real = en_tren(t)
        if real is None:
            candidatos.update((t.number, d) for d in t.dates)
            continue
        partes.append(real)
        if t is not real:
            recortados.update((t.number, d) for d in t.dates)
    trenes = combine(partes, incidencias)
    principales = {}
    ofertas = []
    salida = []
    for t in trenes:
        if t.number in OFERTAS and any((t.number, d) in recortados for d in t.dates):
            if not all((t.number, d) in recortados for d in t.dates):
                raise ValueError(f"Cambio de oferta de {t.number}")
            ofertas.append(t)
        elif t.number in VALLE and t.sequence in (
            ("50506", "50504", "50500"),
            ("50500", "50504", "50506"),
        ):
            ofertas.append(t)
        else:
            if t.number.startswith("130"):
                for dia in t.dates:
                    if (t.number, dia) in principales:
                        raise ValueError(f"Dos trenes {t.number} el {dia}")
                    principales[t.number, dia] = t
            salida.append(t)
    incidencias["solo carretera en el plan de Jaén"] += len(candidatos - recortados)
    incidencias["transbordo en Almuradiel, Córdoba o Alcolea"] += sum(
        n not in OFERTAS for n, _ in recortados
    )
    for oferta in ofertas:
        numero = "130" + oferta.number[-2:]
        for dia in oferta.dates:
            tren = principales.get((numero, dia))
            if tren is None or not mismo_tren(oferta, tren):
                raise ValueError(f"Revisar el enlace de {oferta.number} con {numero} el {dia}")
        if any((oferta.number, d) in recortados for d in oferta.dates):
            incidencias["tarifa con tramo común en el mismo regional de Andalucía"] += len(
                oferta.dates
            )
        else:
            incidencias["billete del Valle en el mismo regional de Cádiz"] += len(oferta.dates)
    return salida
