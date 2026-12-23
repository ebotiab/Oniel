"""El regional 37071 cambia de ancho en Vilecha hacia Asturias. No tiene regional de vuelta."""

from datetime import date

EJE = "186"
PARTES = ("111860010:0-613", "061840010:0-428")
NUMERO = "37071"
FECHAS = "2026-12-15 2026-12-19 2026-12-26 2027-01-02 2027-01-09 2027-01-16 2027-01-23"
HUELLA = "b73c55551472b6ca419eecf66ddf58873143ad126f89d8f9bd03aeeadd5b1286"


def reviewed(asof, expected):
    """La vía se acredita en ambos sentidos con la alta velocidad. Media Distancia va en uno.

    Otro regional, otra fecha u otra hora obligan a revisarlo. No se crea ningún tren de vuelta.
    """
    if not date(2026, 12, 16) <= asof <= date(2027, 1, 23):
        return set()
    sentidos = {(r, parte): set() for r in ("AV", "MD") for parte in PARTES}
    regionales = []
    for p in expected.values():
        pasos = [(t, d) for t, d in p["tramos"] if t in PARTES]
        for red in p["ámbito"].split("+"):
            for t, d in pasos:
                if (red, t) in sentidos:
                    sentidos[red, t].add(d)
        if pasos and "MD" in p["ámbito"].split("+"):
            regionales.append((p, pasos))
    if not regionales:
        return set()
    if len(regionales) != 1:
        raise ValueError("Revisar los regionales que cambian de ancho en Vilecha")
    ((tren, pasos),) = regionales
    if (
        tren["huellas"] != [["renfe", NUMERO, HUELLA, FECHAS]]
        or tren["ámbito"] != "MD"
        or pasos != [(t, 1) for t in PARTES]
    ):
        raise ValueError("Ha cambiado el regional 37071")
    if any(sentidos["AV", t] != {-1, 1} for t in PARTES):
        raise ValueError("Falta un sentido de la alta velocidad en el cambiador de Vilecha")
    return {(EJE, t, "MD", 1) for t in PARTES}
