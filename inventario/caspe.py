"""Cruce independiente de los cuadros de la R15 de octubre y diciembre con ambos GTFS.

Las horas son controles puntuales del cuadro, no una fuente de nuevas circulaciones.
Si cambia el horario o la versión descartada se exige revisar el contraste.
"""

from datetime import date

CASPE = "71204"
RIBA_ROJA = "71209"
QUINTO = "71105"
PASSEIG = "71802"


def minutos(valor):
    h, m = map(int, valor.split(":"))
    return (h * 60 + m) * 60


def horario(t, codigos, horas):
    llamadas = [c for c in t.calls if c.stop in codigos]
    if [c.stop for c in llamadas] != codigos or [c.departure for c in llamadas] != [
        minutos(h) for h in horas.split()
    ]:
        raise ValueError(f"Revisar el cuadro de Caspe para el {t.number}")
    return llamadas


def corregir_passeig(t, huella):
    """Desde el fin del desvío, el 30501 sale un minuto después de llegar."""
    if t.number != "17501" or not t.dates or min(t.dates) < date(2026, 12, 22):
        return
    if max(t.dates) > date(2027, 1, 6):
        raise ValueError("Revisar la vigencia del 17501 por Caspe")
    i = [c[0] for c in huella].index(PASSEIG)
    if huella[i] != (PASSEIG, minutos("08:55"), minutos("08:55"), True, False):
        raise ValueError("Cambio de hora del 17501 en Passeig de Gràcia")
    huella[i] = (PASSEIG, minutos("08:55"), minutos("08:56"), True, False)


def version_de_navidad(t, f, d):
    """Fragmentos sin continuación que reproducen la oferta anterior al temporal."""
    if not date(2026, 12, 24) <= d <= date(2027, 1, 8):
        raise ValueError("Revisar las fechas de los fragmentos de la R15")
    estaciones = [CASPE, "71206", "71207", "71208", RIBA_ROJA]
    if t.number == "15032":
        regional = "07:03 07:19 07:27 07:36 07:46"
        nacional = "08:17 08:33 08:41 08:50 09:01"
    else:
        estaciones.reverse()
        regional = "20:24 20:35 20:44 20:53 21:08"
        nacional = "20:46 20:57 21:06 21:15 21:30"
    if list(t.sequence) != estaciones or "79400" not in f.sequence:
        raise ValueError("Comprobar el alcance del regional de Caspe")
    horario(t, estaciones, regional)
    horario(f, estaciones, nacional)


def versiones_de_enero(t, f, d):
    """Compara también los trenes con el mismo número y distinto horario."""
    estaciones = "71400 71307 71303 71302 71300 71211 71210 71209 71208 71207 71206 71204".split()
    if t.number == "17505":
        fin = date(2027, 1, 15)
        nacional = "17:35 17:45 18:11 18:19 18:34 18:48 19:01 19:11 19:23 19:33 19:42 19:58"
        regional = "17:35 17:44 18:07 18:14 18:27 18:37 18:45 18:57 19:09 19:19 19:28 19:44"
    else:
        fin = date(2027, 1, 8)
        estaciones.reverse()
        nacional = "17:46 18:00 18:08 18:17 18:27 18:36 18:46 19:03 19:18 19:30 19:54 20:06"
        regional = "18:00 18:14 18:22 18:31 18:42 18:48 18:58 19:11 19:25 19:35 19:54 20:06"
    if d > fin or QUINTO not in t.sequence or t.number != f.number:
        raise ValueError("Nueva versión de la R15 por Quinto")
    if t.sequence not in (f.sequence[: len(t.sequence)], f.sequence[-len(t.sequence) :]):
        raise ValueError("Revisar las paradas de la R15 en enero")
    horario(t, estaciones, regional)
    horario(f, estaciones, nacional)
