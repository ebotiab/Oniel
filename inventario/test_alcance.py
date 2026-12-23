"""El objetivo nacional no admite vías sin explicar ni metros contados dos veces."""

from collections import Counter
from datetime import date
from unittest import TestCase

from alcance import (
    CRITERIOS,
    SIN_USO,
    comprobar_exclusiones,
    descubierto,
    leer,
    objetivo,
    recorridos,
    usados,
)


def seccion(codigo, eje, metros, contrastado=(), suspendido=()):
    return {
        "sección": codigo,
        "desde": 0,
        "hasta": metros,
        "metros": metros,
        "eje": eje,
        "contrastado": list(contrastado),
        "suspendido": list(suspendido),
    }


class Alcance(TestCase):
    def setUp(self):
        self.geometria = [
            seccion("a", "010", 1000, ["AV"]),
            seccion("b", "100", 2000, ["MD"]),
            seccion("c", "100", 500, suspendido=["MD"]),
            *(seccion(k, k, 10) for k in SIN_USO),
        ]
        self.patrones = {
            "uno": {"ámbito": "AV", "tramos": [["a:0-1000", 1]]},
            "dos": {
                "ámbito": "AV+MD",
                "tramos": [["b:0-2000", 1]],
                "movimientos": [{"tramos": [["a:0-1000", -1]]}],
            },
        }

    def test_cada_vía_excluida_tiene_su_motivo_y_sus_metros(self):
        filas = leer(CRITERIOS)
        resto = Counter({f["línea"]: int(f["metros"]) for f in filas})
        self.assertEqual(sum(comprobar_exclusiones(resto, filas).values()), 1_095_729)
        for cambio in (
            Counter({**resto, "999": 1}),
            Counter({**resto, "220": resto["220"] - 1}),
            Counter({k: v for k, v in resto.items() if k != "220"}),
        ):
            with self.assertRaisesRegex(ValueError, "Revisar las exclusiones"):
                comprobar_exclusiones(cambio, filas)
        with self.assertRaisesRegex(ValueError, "repetidas"):
            comprobar_exclusiones(resto, [*filas, filas[0]])
        with self.assertRaisesRegex(ValueError, "sin motivo"):
            comprobar_exclusiones(resto, [{**filas[0], "motivo": ""}, *filas[1:]])

    def test_mercancías_y_cercanías_las_clasifica_el_gestor(self):
        def tramo(clave, eje, catalogo="tramos"):
            return {"id": f"{clave}:0-7", "catálogo": catalogo, "eje": eje, "longitud_m": "7"}

        secciones = {
            "m": {"TIPO_RED": "Uso mercancías", "COD_LINEA": "222 "},
            "c": {"TIPO_RED": "N.Cercanías", "COD_LINEA": "300 "},
            "r": {"TIPO_RED": "Resto", "COD_LINEA": "220 "},
        }
        tramos = [tramo(k, "") for k in secciones] + [tramo("r", "220"), tramo("ets", "", "ETS")]
        self.assertEqual(
            descubierto(tramos, secciones), ({"220": 7}, {"mercancías": 7, "cercanías": 7})
        )

    def test_cuentan_los_trenes_y_las_suspensiones(self):
        r = objetivo(self.geometria, usados(self.patrones))
        self.assertEqual(r["redes"]["total"], {"objetivo_m": 3500, "verificados_m": 3000})
        self.assertEqual(r["redes"]["AV"]["objetivo_m"], 3000)
        self.assertEqual(r["redes"]["MD"]["objetivo_m"], 3500)
        self.assertEqual(r["pendientes_m"], {"100": 500})
        self.assertEqual(r["sin_uso_m"], dict.fromkeys(sorted(SIN_USO), 10))

    def test_un_eje_que_gana_o_pierde_trenes_obliga_a_revisar(self):
        self.patrones["tres"] = {"ámbito": "MD", "tramos": [["930:0-10", 1]]}
        with self.assertRaisesRegex(ValueError, "930"):
            objetivo(self.geometria, usados(self.patrones))
        del self.patrones["tres"]
        self.geometria.append(seccion("z", "454", 10))
        with self.assertRaisesRegex(ValueError, "454"):
            objetivo(self.geometria, usados(self.patrones))

    def test_una_vía_contrastada_por_otro_eje_no_queda_pendiente(self):
        self.geometria.append(seccion("a", "200", 1000))
        r = objetivo(self.geometria, usados(self.patrones))
        self.assertEqual(r["pendientes_m"], {"100": 500})

    def test_los_recorridos_comunes_se_cuentan_una_vez(self):
        def fila(patron, ambito, hasta):
            return {"patrón": patron, "ámbito": ambito, "hasta": hasta}

        servicios = [
            fila("comun", "AV+MD", "2027-01-24"),
            fila("acabado", "MD", "2026-12-21"),
            fila("anterior", "AV", "2026-12-15"),
            fila("intercity", "otra LD en estudio", "2027-01-24"),
            fila("huelva", "AV", "2027-01-24"),
        ]
        bien = "pendiente de comprobar en producción"
        cotejo = [{"patrón": s["patrón"], "estado": bien} for s in servicios]
        geografia = [
            {
                "patrón": s["patrón"],
                "estado": "sin asignar" if s["patrón"] == "huelva" else "pendiente de revisión",
            }
            for s in servicios
        ]
        r = recorridos(servicios, cotejo, geografia, date(2026, 12, 16), date(2026, 12, 23))
        self.assertEqual((r["total"]["esperados"], r["total"]["completos"]), (3, 2))
        self.assertEqual((r["AV"]["esperados"], r["MD"]["esperados"]), (2, 2))
        self.assertEqual((r["total"]["en_vigor"], r["total"]["en_vigor_completos"]), (2, 1))
        self.assertEqual(
            r["fuera"], {"terminados antes del corte": 1, "Intercity sin alta velocidad": 1}
        )
