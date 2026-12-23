"""Referencia de longitud y conectividad construida solo con catálogos de gestores.

La ruta de menor longitud sirve para encontrar incoherencias. No acredita por
sí sola el itinerario de ningún tren, ni siquiera cuando tiene dos paradas.
"""

from __future__ import annotations

import csv
import gzip
import hashlib
import itertools
import json
from collections import defaultdict
from dataclasses import dataclass, field, replace
from zipfile import ZipFile

import networkx as nx
import shapely
from pyproj import Transformer
from shapely import LineString, Point
from shapely.ops import substring

import acceso_alacant
import anden_antequera
import bilbao_pasaia
import clot
import eje_atlantico as atlantico
import espeluy
import extremadura
import jalon
import llamaquique
import miranda
import olmedo
import pravia
import romanos
import salida_avila
import santiago
import topo_bidasoa
from accesos import andenes_malaga, cadiz_stop, city_stop, enlace_los_prados, salida_ciudad_real
from agujas import accesos_050, verificar_agujas
from albacete import ALACANT, albacete
from altsasu import altsasu
from atlantico import redondela
from atocha import accesos, sierra
from cerrato import BURGOS, RAMAL, SOTO, approach
from granada import Contraste036, granada
from guadarrama import anden_valladolid, guadarrama
from horarios import ROOT, rows
from leon import VILECHA, junctions
from levante import levante
from lugo import betanzos, coruna, pobra
from majarabique import AGUJA, CRUCE, EXTREMOS, MAJA
from majarabique import acceso as acceso_majarabique
from orihuela import contraste as orihuela
from pertus import perthus
from pinar import pinar
from portbou import approaches, metres
from principe_pio import salida_pio
from rosales import enlace as enlace_rosales
from sagrera import alignment, girona, replace_lateral
from sagunt import contraste as sagunt
from torralba import delicias, torralba
from travesia_madrid import travesia
from trubia import AGUJA as TRUBIA
from trubia import PASO as SOTO_762
from trubia import contraste as acceso_trubia
from valencia import diversions
from zafra import bifurcacion as salida_zafra
from zafra import huelva as acceso_huelva
from zumarraga import zumarraga

TO_GRID = Transformer.from_crs(4326, 25830, always_xy=True).transform
ALIASES = {
    "37300": "37700",
    "límite-bidasoa": topo_bidasoa.LIMITE,
    "límite-miño": "22403",
    "límite-portbou": "C7931",
    "79316": "C7931",
    "límite-pertús": "LFP-frontera",
}


def project(feature):
    return shapely.transform(
        shapely.geometry.shape(feature["geometry"]), TO_GRID, interleaved=False
    )


def villallana(path):
    """Tramo de vía I orientado de sur a norte, incluido el túnel."""
    with gzip.open(path) as f:
        elements = json.load(f)["elements"]
    nodes = {n["id"]: TO_GRID(n["lon"], n["lat"]) for n in elements if n["type"] == "node"}
    ways = {w["id"]: w for w in elements if w["type"] == "way"}
    if ways[12528314]["tags"].get("tunnel") != "yes":
        raise ValueError("Revisar el túnel de Villallana")
    order = []
    for key in (428597885, 12528312, 12528314, 12528311, 1476111097):
        ids = ways[key]["nodes"]
        if not order:
            order.extend(ids[::-1])
        elif ids[0] == order[-1]:
            order.extend(ids[1:])
        elif ids[-1] == order[-1]:
            order.extend(ids[-2::-1])
        else:
            raise ValueError(f"Se ha abierto la vía en {key}")
    return LineString([nodes[k] for k in order])


def checked_path(records, name, base=ROOT):
    source = records[name]
    path = base / source["archivo"]
    data = path.read_bytes()
    if path.suffix == ".gz":
        data = gzip.decompress(data)
    if hashlib.sha256(data).hexdigest() != source["sha256"]:
        raise ValueError(f"{name}: la huella no coincide con la de la fuente")
    return path


def features(records, prefix, key, base=ROOT):
    dest = {}
    for name in sorted(records):
        if name == prefix or name.startswith(prefix + "-"):
            with gzip.open(checked_path(records, name, base)) as raw:
                for feature in json.load(raw)["features"]:
                    ident = feature["properties"][key]
                    if ident in dest:
                        raise ValueError(f"{prefix}: identificador repetido {ident}")
                    dest[ident] = feature
    if not dest:
        raise ValueError(f"Falta el catálogo {prefix}")
    return dest


@dataclass(frozen=True)
class Section:
    source: str
    key: str
    line: str
    origin: str
    destination: str
    length: int
    gauge: str
    path: LineString | None
    kind: str = ""
    contraste_ign: LineString | None = None
    via_712: LineString | None = None
    granada: Contraste036 | None = None
    san_nicolas: tuple[LineString, LineString] | None = None
    clot: clot.Paso | None = None
    extremo_468: Point | None = None

    @property
    def eje_de_reparto(self):
        # En Alacant la línea de referencia de Adif continúa más de cien
        # metros pasada la topera. El reparto de su LONGITUD acaba en la vía 5.
        return self.contraste_ign if self.key == ALACANT else self.path


@dataclass(frozen=True)
class Part:
    section: Section
    a: str
    b: str
    start: int
    end: int

    @property
    def key(self):
        return f"{self.section.key}:{self.start}-{self.end}"

    @property
    def length(self):
        return self.end - self.start

    @property
    def geometry(self):
        path = self.section.eje_de_reparto
        if path is None:
            return None
        return substring(
            path, self.start / self.section.length, self.end / self.section.length, normalized=True
        )


def divide(section, via):
    """Prorratea sobre LONGITUD (m). Redondea progresivas para conservar la suma."""
    locators = [(0, section.origin), (section.length, section.destination)]
    if section.eje_de_reparto is None and via:
        raise ValueError(f"No se puede dividir {section.key} sin trazado")
    for station, point in via.items():
        offset = round(section.eje_de_reparto.project(point, normalized=True) * section.length)
        if offset <= 0 or offset >= section.length:
            raise ValueError(f"Parada fuera del intervalo {section.key} {station}")
        locators.append((offset, station))
    for (x, a), (y, b) in itertools.pairwise(sorted(locators)):
        if x == y or a == b:
            raise ValueError(f"Paradas coincidentes en {section.key} {a} {b}")
        yield Part(section, a, b, x, y)


@dataclass
class Network:
    names: dict[str, str] = field(default_factory=dict)
    points: dict[str, Point] = field(default_factory=dict)
    sections: dict[str, Section] = field(default_factory=dict)
    parts: dict[str, Part] = field(default_factory=dict)
    graph: nx.MultiGraph = field(default_factory=nx.MultiGraph)
    issues: list[tuple] = field(default_factory=list)

    def add(self, section, via):
        if section.key in self.sections or section.length <= 0:
            raise ValueError(f"Tramo duplicado o sin longitud {section.key}")
        self.sections[section.key] = section
        for part in divide(section, via):
            self.parts[part.key] = part
            self.graph.add_edge(
                part.a,
                part.b,
                key=part.key,
                length=part.length,
                line=section.line,
                gauge=section.gauge,
                kind=section.kind,
            )

    def load_adif(self, records, stations, base=ROOT):
        deps = features(records, "dependencias", "COD_DEPEND", base)
        lines = features(records, "tramos", "CODTRAMO", base)
        via = defaultdict(dict)
        for key, d in deps.items():
            self.names[key] = d["properties"]["NOMBRE"]
            self.points[key] = project(d)
        trubia, shared762, soto762, castropol = acceso_trubia(
            checked_path(records, "osm-trubia", base),
            project(lines["087400090"]),
            project(lines["087620005"]),
            project(lines["087600015"]),
            self.points["05308"],
            TO_GRID,
        )
        self.names[TRUBIA] = "Aguja de Trubia"
        self.points[TRUBIA] = trubia
        self.names[SOTO_762] = "Paso por Soto Udrión en la 762"
        self.points[SOTO_762] = soto762
        via["087600015"][TRUBIA] = trubia
        ends = {r["properties"][k] for r in lines.values() for k in ("DEPORIGEN", "DEPDESTINO")}
        for key in sorted(stations - ends):
            if key not in deps:
                continue
            d = deps[key]["properties"]
            code = d["COD_TRAMO"]
            if d["COD_ESTADO"] != "EX" or code not in lines:
                self.issues.append(("dependencia sin servicio", key, code))
                continue
            # V68 sitúa Castropol en Las Campas. El punto de Renfe dista
            # 119 m del eje. Se usa el punto de parada en la vía de la 740.
            if key == "05299":
                self.points[key] = castropol
                self.issues.append(("parada de OSM en lugar de la coordenada duplicada", key, code))
            # Las dos fuentes dan Güeñes entre Aranguren e Irauregui. La
            # referencia 070 acaba en Aranguren, a más de un km de la parada.
            if key == "05471" and code == "087800070":
                self.issues.append(("pertenece al tramo siguiente", key, code, "087800080"))
                code = "087800080"
            via[code][key] = self.points[key]
            # Dependencias comunes a dos líneas. El código de la dependencia
            # identifica una sola sección. También paran los regionales por
            # Recoletos y los de vía métrica de Bilbao-La Concordia.
            if key == "18002":
                via["039000010"][key] = self.points[key]
            # La Corredoria. Los cuatro regionales 71820 a 71823 paran
            # entre Oviedo y Parque Principado en la vía métrica de la 770.
            if key == "15217":
                via["087700010"][key] = self.points[key]
            if key == "13206":
                via["087800100"][key] = self.points[key]
        # En esta ventana la polilínea V68 aún sigue el desvío provisional.
        # Los PK y la longitud siguen siendo los del gestor en ambos cortes.
        checked_path(records, "icgc-sagrera", base)
        south, north = replace_lateral(
            project(lines["120500225"]),
            project(lines["120500235"]),
            alignment(checked_path(records, "osm-sagrera-1", base), "1"),
            alignment(checked_path(records, "osm-sagrera-2", base), "2"),
            self.points["04320"],
        )
        changed = {"120500225": south, "120500235": north}
        puntos_maja, extremos_maja = acceso_majarabique(
            checked_path(records, "osm-majarabique", base),
            {key: project(lines[key]) for key in [*EXTREMOS, "140100180", "044000210"]},
            TO_GRID,
        )
        self.names.update(
            {
                MAJA: "Bifurcación de Majarabique",
                AGUJA: "Aguja de Los Naranjos",
                CRUCE: "Desvío a San Jerónimo",
            }
        )
        self.points.update(puntos_maja)
        for key, node in [("140100180", MAJA), ("044000210", AGUJA), ("044420010", CRUCE)]:
            via[key][node] = self.points[node]
        control_ign = guadarrama(
            checked_path(records, "ign-080-guadarrama", base),
            project(lines["110800020"]),
            project(lines["110800030"]),
        )
        control_ign.update(
            accesos(lambda k: checked_path(records, k, base), lambda k: project(lines[k]))
        )
        sierra(checked_path(records, "ign-010-sierra-cordoba", base), project(lines["140100130"]))
        verificar_agujas(lambda k: checked_path(records, k, base), lambda k: project(lines[k]))
        via_712 = altsasu(lambda k: checked_path(records, k, base), lambda k: project(lines[k]))
        control_ign.update(
            levante(lambda k: checked_path(records, k, base), lambda k: project(lines[k]))
        )
        accesos_050(lambda k: checked_path(records, k, base), lambda k: project(lines[k]))
        control_ign.update(
            albacete(lambda k: checked_path(records, k, base), lambda k: project(lines[k]))
        )
        control_granada = granada(
            lambda k: checked_path(records, k, base), lambda k: project(lines[k])
        )
        control_ign.update(
            orihuela(
                lambda k: checked_path(records, k, base), lambda k: project(lines[k]), self.points
            )
        )
        control_ign["026100150"] = sagunt(
            lambda k: checked_path(records, k, base), lambda k: project(lines[k])
        )
        control_ign["019100040"] = salida_pio(
            lambda k: checked_path(records, k, base), project(lines["019100040"])
        )
        control_ign.update(
            travesia(lambda k: checked_path(records, k, base), lambda k: project(lines[k]))
        )
        control_ign.update(
            pinar(lambda k: checked_path(records, k, base), lambda k: project(lines[k]))
        )
        for clave, recorrido in (
            (salida_avila.AVILA, salida_avila.avila),
            (salida_avila.ALAMEDILLA, salida_avila.salamanca),
        ):
            control_ign[clave] = recorrido(
                lambda k: checked_path(records, k, base), lambda k: project(lines[k])
            )
        control_ign.update(
            llamaquique.estaciones(
                lambda k: checked_path(records, k, base), lambda k: project(lines[k]), self.points
            )
        )
        control_ign["011000410"] = zumarraga(
            lambda k: checked_path(records, k, base), project(lines["011000410"])
        )
        control_ign["022000140"] = torralba(
            checked_path(records, "ign-200-torralba", base), project(lines["022000140"])
        )
        control_ign["022000260"] = delicias(checked_path(records, "ign-200-casetas", base))
        control_ign["110800080"] = anden_valladolid(
            checked_path(records, "ign-080-valladolid", base)
        )
        changed.update(
            diversions(
                lambda name: checked_path(records, name, base),
                lambda key: project(lines[key]),
                self.points,
            )
        )
        girona(checked_path(records, "ign-girona", base), project(lines["120500290"]))
        changed.update(
            approach(
                lambda name: checked_path(records, name, base),
                lambda key: project(lines[key]),
                self.points,
                via,
                TO_GRID,
            )
        )
        changed.update(
            junctions(
                lambda name: checked_path(records, name, base),
                lambda key: project(lines[key]),
                self.points,
                via,
                TO_GRID,
            )
        )
        self.names[VILECHA] = "Aguja de la vía ibérica de Vilecha"
        self.names[SOTO] = "Aguja de Soto de Cerrato"
        self.names[BURGOS] = "Bifurcación Soto de Cerrato, lado de Burgos"
        self.names[RAMAL] = "Aguja del cambiador de Villamuriel"
        # El origen cartográfico de la 804 está en la estación, sobre la
        # plataforma de la 800. Medir sólo una vez el acceso a los andenes.
        aguja = "aguja-804"
        pos, shared804 = betanzos(
            checked_path(records, "osm-804-betanzos", base),
            checked_path(records, "osm-804-inversion", base),
            project(lines["068000180"]),
            project(lines["068040010"]),
            TO_GRID,
        )
        self.names[aguja] = "Aguja de Betanzos"
        self.points[aguja] = pos
        via["068000180"][aguja] = pos
        red = "aguja-824"
        pos, shared824 = redondela(
            checked_path(records, "osm-variantes-atlantico", base),
            project(lines["068100060"]),
            project(lines["068240004"]),
            TO_GRID,
        )
        self.names[red] = "Aguja de entrada a Redondela"
        self.points[red] = pos
        via["068100060"][red] = pos
        # Adif usa 50700 para el extremo de tres tramos. La parada
        # comercial de los trenes de Extremadura se encuentra en la 516.
        # Llegan a la 400 al sur de los andenes, por la aguja 3841128625.
        rosales = "aguja-rosales"
        lora = "rosales-400"
        aguja_sur, anden = enlace_rosales(
            checked_path(records, "osm-516-rosales", base),
            checked_path(records, "osm-400-rosales", base),
            project(lines["045160070"]),
            project(lines["044000200"]),
            TO_GRID,
        )
        self.names[rosales] = "Aguja de Los Rosales"
        self.names[lora] = "Los Rosales en la línea 400"
        self.points[lora] = self.points["50700"]
        self.points[rosales] = aguja_sur
        self.points["50700"] = anden
        via["044000200"][rosales] = aguja_sur
        via["045160070"]["50700"] = anden
        zafra = "aguja-512"
        pos = salida_zafra(
            checked_path(records, "osm-512-zafra", base),
            project(lines["045160020"]),
            project(lines["045120010"]),
            TO_GRID,
        )
        self.names[zafra] = "Bifurcación de Zafra"
        self.points[zafra] = pos
        via["045160020"][zafra] = pos
        sur = "aguja-huelva"
        limite = "limite-512"
        enlace, cola = acceso_huelva(
            checked_path(records, "osm-512-zafra", base),
            checked_path(records, "osm-512-huelva", base),
            checked_path(records, "osm-440-huelva", base),
            project(lines["045120060"]),
            project(lines["044400090"]),
            TO_GRID,
        )
        self.names[sur] = "Aguja de Huelva Mercancías"
        self.names[limite] = "Fin cartográfico de la 512 en Huelva Mercancías"
        self.points[sur] = enlace
        self.points[limite] = Point(cola.coords[0])
        via["044400090"][sur] = enlace
        self.add(
            Section(
                "osm-512-huelva",
                "OSM-512-HU",
                "512",
                limite,
                sur,
                round(cola.length),
                "I",
                cola,
                "E",
            ),
            {},
        )

        # En la 130 Adif dibuja la vía exterior entre Villallana y Ujo.
        # Se mide la otra solo entre los dos extremos del desdoblamiento.
        exterior = project(lines["061300170"])
        tunnel = villallana(checked_path(records, "osm-villallana", base))
        sur, norte = "villallana-sur", "ujo-sur"
        for nombre, desc, indice, paso in (
            (sur, "Villallana", 299, 1),
            (norte, "Entrada de Ujo", 469, -1),
        ):
            punto = Point(exterior.coords[indice])
            siguiente = Point(exterior.coords[indice + paso])
            if not punto.distance(tunnel) <= 6 < siguiente.distance(tunnel):
                raise ValueError(f"Ha cambiado la vía de Villallana en {nombre}")
            self.names[nombre] = desc
            self.points[nombre] = punto
            via["061300170"][nombre] = punto
        lo, hi = (tunnel.project(self.points[k]) for k in (sur, norte))
        if not lo < hi:
            raise ValueError("Se ha invertido la vía de Villallana")
        arco = substring(tunnel, lo, hi)
        self.add(
            Section(
                "osm-villallana",
                "130-VILLALLANA-I",
                "130-I",
                sur,
                norte,
                round(arco.length),
                "I",
                arco,
            ),
            {},
        )

        # En la 132 solo se mide el arco por Olloniego que se separa de la
        # plataforma doble de la 130. Son referencias cartográficas y no agujas.
        directa = project(lines["061300190"])
        for nombre, desc, tramo, indice, paso in (
            ("padrun-sur", "El Padrún Sur", "061320020", -57, -1),
            ("padrun-norte", "El Padrún Norte", "061320010", 4, 1),
        ):
            coords = project(lines[tramo]).coords
            punto = Point(coords[indice])
            siguiente = Point(coords[indice + paso])
            # Último vértice a menos de cinco metros antes de la separación.
            if not punto.distance(directa) <= 5 < siguiente.distance(directa):
                raise ValueError(f"Ha cambiado la plataforma de El Padrún en {nombre}")
            self.names[nombre] = desc
            self.points[nombre] = punto
            via[tramo][nombre] = punto
            via["061300190"][nombre] = punto

        # La V68 agrupa los dos extremos del enlace de La Isla en B3750 y
        # sitúa San Nicolás 1,1 km después de la aguja en servicio. Conservar
        # ambos límites del catálogo, pero identificar los desvíos físicos.
        def rail(source, way, first, last):
            with gzip.open(checked_path(records, source, base)) as f:
                items = json.load(f)["elements"]
            nodes = {v["id"]: TO_GRID(v["lon"], v["lat"]) for v in items if v["type"] == "node"}
            track = next(w for w in items if w["type"] == "way" and w["id"] == way)
            ids = track["nodes"]
            if ids[0] != first:
                ids = ids[::-1]
            if (
                (ids[0], ids[-1]) != (first, last)
                or track["tags"].get("railway") != "rail"
                or track["tags"].get("gauge") != "1668"
            ):
                raise ValueError(f"Ha cambiado el enlace de Montijo o La Isla en {way}")
            return LineString([nodes[i] for i in ids])

        def switch(name, label, coords, section):
            point = Point(coords)
            if point.distance(project(lines[section])) > 12:
                raise ValueError(f"No se reconoce la aguja de {label}")
            self.names[name] = label
            self.points[name] = point
            via[section][name] = point

        isla = rail("osm-la-isla", 1072829437, 444122516, 950814276)
        switch("la-isla-520", "La Isla, vía convencional", isla.coords[0], "045200145")
        east = project(lines["045200147"])
        start = Point(east.coords[0])
        if start.distance(isla) > 5 or not 1100 < isla.project(start) < 1125:
            raise ValueError("Revisar el inicio de la 520 al sur del enlace de La Isla")
        branch = substring(isla, 0, isla.project(start))
        self.add(
            Section(
                "osm-la-isla",
                "520-LI",
                "520-LI",
                "la-isla-520",
                "B3750",
                round(branch.length),
                "I",
                branch,
            ),
            {},
        )
        for code, way, first, last, a, b, s, t in [
            (
                "520-ME",
                1340034051,
                12395568478,
                12395568477,
                "montijo-este-av",
                "montijo-este-520",
                "150260110",
                "045200147",
            ),
            (
                "520-MO",
                1340034052,
                12395568479,
                12395568480,
                "montijo-oeste-520",
                "montijo-oeste-av",
                "045200148",
                "150260120",
            ),
        ]:
            link = rail("osm-montijo", way, first, last)
            switch(a, a.replace("-", " ").capitalize(), link.coords[0], s)
            switch(b, b.replace("-", " ").capitalize(), link.coords[-1], t)
            self.add(Section("osm-montijo", code, code, a, b, round(link.length), "I", link), {})
        with gzip.open(checked_path(records, "osm-san-nicolas", base)) as raw:
            ways = {
                w["id"]: w["tags"].get("railway")
                for w in json.load(raw)["elements"]
                if w["type"] == "way" and w.get("tags")
            }
        if any(ways[k] != "construction" for k in (1340595070, 1072829439, 1340595092)):
            raise ValueError("Revisar el estado de la variante en San Nicolás")
        join = rail("osm-san-nicolas", 1340595094, 9842695131, 5481366964)
        shared = rail("osm-san-nicolas", 1587338719, 5481366964, 14436228193)
        desde_guadiana = rail("osm-san-nicolas", 1072835215, 1672594774, 5481366964)
        llegada = (desde_guadiana, join)
        if not desde_guadiana.intersection(join).equals(Point(join.coords[-1])):
            raise ValueError("Revisar las dos llegadas a San Nicolás")
        if (
            join.coords[-1] != shared.coords[0]
            or not 1110 < shared.project(self.points["B3760"]) < 1140
        ):
            raise ValueError("Revisar el acceso común a Badajoz")
        for code in ("045200157", "150260130"):
            switch("san-nicolas-comun", "Aguja de San Nicolás", join.coords[-1], code)
        atlanticas, compartido_angueira, urzaiz = atlantico.trazados(
            lambda k: checked_path(records, k, base), lambda k: project(lines[k])
        )
        if changed.keys() & atlanticas.keys():
            raise ValueError("Dos correcciones para una misma sección del Eje Atlántico")
        llegadas_santiago = santiago.trazados(
            lambda k: checked_path(records, k, base),
            lambda k: project(lines[k]),
            atlanticas[atlantico.OSEBE],
        )
        if (
            atlanticas.keys() & llegadas_santiago.keys() != {atlantico.OSEBE}
            or changed.keys() & llegadas_santiago.keys()
        ):
            raise ValueError("Revisar el límite de la 824 en Río Sar")
        changed.update(atlanticas)
        changed.update(llegadas_santiago)
        self.points["B0862"] = Point(llegadas_santiago[santiago.CONXO].coords[0])
        self.points["B0902"] = Point(llegadas_santiago[santiago.CONXO].coords[-1])
        zamora, desvio, cambio, golosa, aguja_zamora, valorio, traslado = olmedo.trazados(
            lambda k: checked_path(records, k, base),
            lambda k: project(lines[k]),
        )
        if changed.keys() & zamora.keys():
            raise ValueError("Dos correcciones para una sección de Medina o Zamora")
        changed.update(zamora)
        plasencia, desplazamiento, agujas_jalon = jalon.trazados(
            lambda k: checked_path(records, k, base),
            lambda k: project(lines[k]),
        )
        if changed.keys() & plasencia.keys():
            raise ValueError("Correcciones solapadas en el Jalón")
        changed.update(plasencia)
        self.points.update(agujas_jalon)
        accesos_pravia, parada_pravia = pravia.contrastar(
            lambda k: checked_path(records, k, base),
            lambda k: project(lines[k]),
            self.points["05325"],
        )
        if changed.keys() & accesos_pravia.keys():
            raise ValueError("Correcciones solapadas en Pravia")
        changed.update(accesos_pravia)
        self.points["05325"] = parada_pravia
        anden = anden_antequera.contrastar(
            lambda k: checked_path(records, k, base), project(lines[anden_antequera.SECCION])
        )
        control_clot = clot.preparar(
            lambda k: checked_path(records, k, base), lambda k: project(lines[k])
        )
        romanos.exigir(lambda k: checked_path(records, k, base), lambda k: project(lines[k]))
        tramos_extremadura, chaparral, ajuste_chaparral = extremadura.contrastar(
            lambda k: checked_path(records, k, base),
            lambda k: project(lines[k]),
            shared,
            self.points["B3760"],
        )
        if changed.keys() & tramos_extremadura.keys():
            raise ValueError("Correcciones solapadas en Extremadura")
        changed.update(tramos_extremadura)
        self.points["B3500"] = chaparral
        viajeros, junta, ajuste_bilbao = miranda.contrastar(
            lambda k: checked_path(records, k, base), lambda k: project(lines[k])
        )
        if changed.keys() & viajeros.keys():
            raise ValueError("Correcciones solapadas en Miranda de Ebro")
        changed.update(viajeros)
        self.names[miranda.AGUJA] = "Aguja de Haro en Miranda de Ebro"
        self.points[miranda.AGUJA] = junta
        via[miranda.TRONCO][miranda.AGUJA] = junta
        rama, aguja_336, fraccion_336 = acceso_alacant.contrastar(
            lambda k: checked_path(records, k, base),
            project(lines[acceso_alacant.ENTRADA]),
            control_ign[ALACANT],
        )
        if acceso_alacant.ENTRADA in changed or ALACANT in changed:
            raise ValueError("Correcciones solapadas en la vía 5 de Alacant")
        changed[acceso_alacant.ENTRADA] = rama
        self.names[acceso_alacant.AGUJA] = "Aguja de la vía ibérica de Alacant"
        self.points[acceso_alacant.AGUJA] = aguja_336
        via[ALACANT][acceso_alacant.AGUJA] = aguja_336
        espeluy.contrastar(lambda k: checked_path(records, k, base), lambda k: project(lines[k]))
        self.names[olmedo.AGUJA] = "Bifurcación de Medina AV hacia Salamanca"
        self.points[olmedo.AGUJA] = desvio
        via[olmedo.MEDINA][olmedo.AGUJA] = desvio
        self.points.update(
            {"08241": cambio, "B3200": golosa, "B3019": aguja_zamora, "B3021": valorio}
        )
        for key, r in lines.items():
            p = r["properties"]
            a, b = p["DEPORIGEN"], p["DEPDESTINO"]
            path = changed[key] if key in changed else project(r)
            if p["COD_ESTADO"] != "EX" or a == b or a not in deps or b not in deps:
                raise ValueError(f"Tramo incoherente {key}")
            if key == acceso_alacant.ENTRADA:
                if (a, b) != ("B6405", "60911"):
                    raise ValueError("Revisar el límite de la rama ibérica desde Murcia")
                b = acceso_alacant.AGUJA
            if key == miranda.ENTRADA:
                if (a, b) != ("B8100", "11200"):
                    raise ValueError("Revisar el límite de la rama de Haro")
                b = miranda.AGUJA
            if key in extremos_maja:
                if (a, b) != EXTREMOS[key]:
                    raise ValueError("Revisar los límites de la línea en Majarabique")
                a, b, path = extremos_maja[key]
            if key == "061440010":
                # La referencia arranca al este de la estación, dentro de
                # la plataforma que ya se cuenta al llegar por la 130.
                if (a, b) != ("15301", "16400"):
                    raise ValueError("Revisar el origen de la línea 144")
                checked_path(records, "osm-144-aviles", base)
                shared = path.project(self.points[a])
                trunk = project(lines["061300250"])
                if not (240 < shared < 260 and path.distance(self.points[a]) < 15):
                    raise ValueError("Revisar la posición de Villabona en la 144")
                if any(
                    trunk.distance(path.interpolate(i)) > 30 for i in range(0, round(shared) + 1, 5)
                ):
                    raise ValueError(
                        "Revisar la parte de la 144 que comparte la entrada de Villabona"
                    )
                common_metres = round(p["LONGITUD"] * shared / path.length)
                path = substring(path, shared, path.length)
            if key == "087620005":
                if (a, b) != ("05311", "05308"):
                    raise ValueError("Revisar la salida de Trubia hacia Pravia")
                common_metres = round(p["LONGITUD"] * shared762 / path.length)
                path = substring(path, shared762, path.length)
                a, b = TRUBIA, SOTO_762
            if key == pravia.FERROL and (a, b) != ("05245", "05325"):
                raise ValueError("Revisar el acceso de la 740 a Pravia")
            if key == "087620010":
                if (a, b) != ("05308", "05325"):
                    raise ValueError("Revisar el paso por Soto de la vía hacia Pravia")
                a = SOTO_762
            if key == "068040010":
                if (a, b) != ("20400", "21010"):
                    raise ValueError("Revisar la línea de Ferrol")
                common_metres = round(p["LONGITUD"] * shared804 / path.length)
                path = substring(path, shared804, path.length)
                a = aguja
            if key == "068240004":
                if (a, b) != ("22300", "B2230"):
                    raise ValueError("Revisar las vías que llegan a Redondela")
                common_metres = round(p["LONGITUD"] * shared824 / path.length)
                path = substring(path, shared824, path.length)
                a = red
            if key in {"044000190", "044000200", "045160070"}:
                if (a, b) != {
                    "044000190": ("50600", "50700"),
                    "044000200": ("50700", "50709"),
                    "045160070": ("40119", "50700"),
                }[key]:
                    raise ValueError(f"Revisar el extremo de Los Rosales en {key}")
                if key == "044000190":
                    b = lora
                elif key == "044000200":
                    a = lora
                else:
                    # El extremo dibujado cae 22 m después de la aguja.
                    # Ajustamos el punto de unión y conservamos LONGITUD.
                    b = rosales
                    path = substring(path, 0, path.project(aguja_sur))
            if key == "045120060":
                if (a, b) != ("42020", "43023"):
                    raise ValueError("Revisar el extremo de la 512 en Huelva")
                b = limite
            if key == "045120010":
                if (a, b) != ("40100", "42005"):
                    raise ValueError("Revisar la primera sección de la línea de Huelva")
                a = zafra
            if key == "061840010":
                if (a, b) != ("08205", "B1507"):
                    raise ValueError("Revisar el acceso de Vilecha")
                b = VILECHA
            if key in {"111580010", "111700010"}:
                if a != "B0817":
                    raise ValueError(f"Revisar dependencia de Cerrato en {key}")
                a = RAMAL if key == "111580010" else SOTO
                if key == "111700010":
                    if b != "B0815":
                        raise ValueError("Revisar extremo de la 170")
                    b = BURGOS
            if Point(path.coords[0]).distance(self.points[a]) > Point(path.coords[-1]).distance(
                self.points[a]
            ):
                path = path.reverse()
            if key == olmedo.CAMBIO:
                if (a, b) != ("08240", "08241"):
                    raise ValueError("Revisar el acceso al cambiador de Medina")
                a = olmedo.AGUJA
            if key == olmedo.MIXTA and (a, b, p["COD_ANCHO_"]) != ("B3019", "B3021", "MI"):
                raise ValueError("Revisar la vía común de Zamora a Valorio")
            if key == "068000140":
                path = pobra(checked_path(records, "osm-800-lugo-vuelta", base), path, TO_GRID)
            for place, point in [
                (a, Point(path.coords[0])),
                (b, Point(path.coords[-1])),
                *[(s, path) for s in via[key]],
            ]:
                distance = point.distance(self.points[place])
                if distance > 100:
                    self.issues.append(("desvío de coordenadas (m)", place, key, round(distance)))
            section = Section(
                "tramos",
                key,
                p["COD_LINEA"][:3],
                a,
                b,
                p["LONGITUD"],
                p["COD_ANCHO_"],
                path,
                p["COD_TIPO_R"],
                contraste_ign=control_ign.get(key),
                via_712=via_712 if key == "017120010" else None,
                granada=control_granada.get(key),
                clot=control_clot.get(key),
                extremo_468=anden if key == anden_antequera.SECCION else None,
            )
            if key == acceso_alacant.ENTRADA:
                # A partir de la aguja la 336 comparte la 330 hasta la vía 5.
                section = replace(section, length=round(section.length * fraccion_336))
            if key == miranda.ENTRADA:
                # A partir de la aguja la 700 comparte la 100 hasta 11200.
                section = replace(section, length=round(path.length))
            if key == extremadura.GUADIANA:
                section = replace(section, san_nicolas=llegada)
            if key in ajuste_chaparral:
                section = replace(section, length=section.length + ajuste_chaparral[key])
            if key == miranda.SALIDA:
                section = replace(section, length=section.length + ajuste_bilbao)
            if key in desplazamiento:
                section = replace(section, length=section.length + desplazamiento[key])
            if key == jalon.IBERICA:
                # A7070 queda 516 m después de la incorporación física. Ese
                # tramo ya se mide en la 200 y solo entra una vez en el total.
                section = replace(section, length=round(path.length))
            if key in {"061440010", "068040010", "068240004", "087620005"}:
                section = replace(section, length=section.length - common_metres)
            if key in extremos_maja:
                section = replace(section, length=round(path.length))
            if key == "111700010":
                # Solo la plataforma entre las dos agujas. V68 sigue al este
                # sobre la 080 y al oeste sobre la 084.
                section = replace(section, length=round(path.length))
            if key == "111580010":
                # V68 extiende la geometría hasta B1401 y el origen cae
                # en el tramo común de la 084. Medir solo la rama UIC.
                section = replace(section, length=round(path.length))
            if key in (atlantico.ULLA, atlantico.PADRON, atlantico.OSEBE):
                diferencia = compartido_angueira if key == atlantico.OSEBE else -compartido_angueira
                section = replace(section, length=section.length + diferencia)
            if key in (olmedo.CAMBIO, olmedo.GOLOSA):
                # La referencia de cada brazo se ciñe a sus agujas y al
                # cambiador, sin prolongarla sobre la 982 o la 120.
                section = replace(section, length=round(path.length))
            if key in (olmedo.LLEGADA, olmedo.SALIDA):
                diferencia = traslado if key == olmedo.SALIDA else -traslado
                section = replace(section, length=section.length + diferencia)
            if key == atlantico.VIGO:
                if (a, b) != ("08223", "08224"):
                    raise ValueError("Revisar el extremo de la 850 en Vigo-Urzáiz")
                end = "fondo-850"
                self.names[end] = "Extremo cartográfico de la 850 en Vigo-Urzáiz"
                self.points[end] = Point(path.coords[0])
                via[key][a] = urzaiz
                section = replace(section, origin=end)
                self.issues.append(
                    (
                        "desde el extremo de la línea hasta la parada en Vigo-Urzáiz",
                        a,
                        key,
                        round(section.length * path.project(urzaiz, normalized=True)),
                    )
                )
            if key in {"068000210", "068220150"}:
                if b != "31412" or a != {"068000210": "B2052", "068220150": "B3141"}[key]:
                    raise ValueError("Revisar los extremos en A Coruña")
                code = p["COD_LINEA"][:3]
                place = coruna(checked_path(records, "osm-coruna", base), path, code, TO_GRID)
                end = f"fondo-{code}"
                self.names[end] = f"Extremo cartográfico de la {code} en A Coruña"
                self.points[end] = Point(path.coords[-1])
                via[key][b] = place
                section = replace(section, destination=end)
                self.issues.append(
                    (
                        "desde la topera hasta la referencia de Adif",
                        b,
                        key,
                        section.length
                        - round(section.length * path.project(place, normalized=True)),
                    )
                )
            if key in {"044300120", "044360005"}:
                # Las dos fichas de Los Prados están separadas. Desde Álora se
                # entra en la 436 por el extremo de la 430. La cola de la 436
                # hacia la estación queda disponible en el grafo, fuera del eje.
                join = "enlace-430-436"
                point = enlace_los_prados(project(lines["044300120"]), project(lines["044360005"]))
                self.names[join] = "Enlace de la 430 con la 436, Los Prados"
                self.points[join] = point
                if key == "044300120":
                    if (a, b) != ("54405", "54412"):
                        raise ValueError("Revisar la 430 desde Álora")
                    section = replace(section, destination=join)
                else:
                    if (a, b) != ("54413", "54412"):
                        raise ValueError("Revisar la 436 en Málaga")
                    end = "extremo-436"
                    self.names[end] = "Extremo de la referencia de la 436 en Málaga"
                    self.points[end] = Point(path.coords[0])
                    call = andenes_malaga(checked_path(records, "osm-malaga-436", base), path)
                    section = replace(section, origin=end)
                    via[key][a] = call
                    via[key][join] = point
                    self.issues.extend(
                        [
                            (
                                "desde el origen de la 436 hasta las paradas",
                                a,
                                key,
                                round(section.length * path.project(call, normalized=True)),
                            ),
                            (
                                "de la unión de la 430 a Los Prados, lado de Fuengirola",
                                b,
                                key,
                                section.length
                                - round(section.length * path.project(point, normalized=True)),
                            ),
                        ]
                    )
            if key == "045200010":
                if (a, b) != ("37200", "B4005"):
                    raise ValueError("Se necesita revisar la salida de Ciudad Real")
                origin = "tope-520"
                self.names[origin] = "Topera de Ciudad Real, línea 520"
                self.points[origin] = Point(path.coords[0])
                place = salida_ciudad_real(checked_path(records, "osm-ciudad-real-520", base), path)
                via[key][a] = place
                section = replace(section, origin=origin)
                self.issues.append(
                    (
                        "desde la topera hasta la parada",
                        a,
                        key,
                        round(section.length * path.project(place, normalized=True)),
                    )
                )
            if key == "045220030":
                # V68 termina en el fondo de la estación. La parada de viajeros
                # está antes. Conservar todo el catálogo, incluido el sobrante.
                if (a, b) != ("94005", "37200"):
                    raise ValueError("Se necesita revisar el extremo de la línea 522")
                end = "tope-522"
                self.names[end] = "Topera de Ciudad Real, línea 522"
                self.points[end] = Point(path.coords[-1])
                place = city_stop(checked_path(records, "osm-ciudad-real-522", base), path)
                via[key][b] = place
                section = replace(section, destination=end)
                self.issues.append(
                    (
                        "desde la parada hasta la topera",
                        b,
                        key,
                        round(section.length * (1 - path.project(place, normalized=True))),
                    )
                )
            if key == "044000350":
                # La polilínea llega a la nave antigua. Conservar su fondo
                # sin convertir en recorrido comercial el espacio tras la parada.
                if (a, b) != ("51407", "51405"):
                    raise ValueError("Se necesita revisar el extremo de la línea 400")
                checked_path(records, "pnoa-cadiz-400", base)
                place = cadiz_stop(checked_path(records, "osm-cadiz-400", base), path)
                end = "fondo-400"
                self.names[end] = "Extremo cartográfico de la 400 en Cádiz"
                self.points[end] = Point(path.coords[-1])
                via[key][b] = place
                section = replace(section, destination=end)
                self.issues.append(
                    (
                        "desde la parada hasta la nave antigua",
                        b,
                        key,
                        section.length
                        - round(section.length * path.project(place, normalized=True)),
                    )
                )
            self.add(section, via[key])

    def load_ets(self, records, base=ROOT):
        eje, paradas = bilbao_pasaia.recorrido(lambda k: checked_path(records, k, base), base)
        via = {}
        for clave, nombre, punto in paradas:
            if clave in self.points:
                raise ValueError(f"Estación duplicada en la E1 {clave}")
            self.names[clave] = nombre
            self.points[clave] = punto
            if clave not in ("ETS-2597", "ETS-2667"):
                via[clave] = punto
        self.add(
            Section(
                "osm-e1-7353812",
                "ETS-E1",
                "E1",
                "ETS-2597",
                "ETS-2667",
                round(eje.length),
                "ME",
                eje,
            ),
            via,
        )

    def load_bidasoa(self, records, base=ROOT):
        eje, paradas = topo_bidasoa.recorrido(
            lambda k: checked_path(records, k, base), self.points["ETS-2667"]
        )
        for clave, nombre, p in paradas:
            if clave in self.points:
                raise ValueError(f"Parada repetida en la línea del Bidasoa {clave}")
            self.points[clave] = p
            self.names[clave] = nombre
        self.add(
            Section(
                "osm-10025159",
                "ETS-BID",
                "BID",
                "ETS-2667",
                topo_bidasoa.LIMITE,
                round(eje.length),
                "ME",
                eje,
            ),
            {k: p for k, _, p in paradas[:-1]},
        )

    def load_fgc(self, records, base=ROOT):
        with ZipFile(checked_path(records, "fgc", base)) as z:
            points = sorted(
                (int(r["shape_pt_sequence"]), float(r["shape_pt_lon"]), float(r["shape_pt_lat"]))
                for r in rows(z, "shapes")
                if r["shape_id"] == "100060"
            )
            stops = {r["stop_id"]: r for r in rows(z, "stops") if r.get("location_type") == "1"}
        path = LineString([TO_GRID(x, y) for _, x, y in points])
        # La primera parte ya figura en el catálogo, 78400–A7510, línea 206.
        cut = path.project(self.points["A7510"])
        if cut <= 0 or path.distance(self.points["A7510"]) > 100:
            raise ValueError("No se localiza el límite de gestión de Lleida")
        path = substring(path, cut, path.length)
        via = {}
        for code, r in stops.items():
            if code == "LE":
                continue
            station = "FGC-" + code
            self.names[station] = r["stop_name"]
            self.points[station] = Point(TO_GRID(float(r["stop_lon"]), float(r["stop_lat"])))
            if code != "PS":
                via[station] = self.points[station]
        self.add(
            Section("fgc", "FGC-RL2", "RL2", "A7510", "FGC-PS", round(path.length), "I", path), via
        )

    def load_lfp(self, records, base=ROOT):
        with checked_path(records, "rfig", base).open(encoding="utf-8", newline="") as src:
            rows = [r for r in csv.reader(src, delimiter="\t") if r[1].startswith("I001.")]
        if len(rows) != 1 or rows[0][-1] != "19,8":
            raise ValueError("Revisar el límite de la concesión del Pertús")
        path = perthus(
            {
                k: checked_path(records, k, base)
                for k in (
                    "ign-ferrocarril-llers",
                    "ign-frontera-pertus",
                    "icgc-tunel-pertus",
                    "icgc-tunel-pertus-oeste",
                )
            },
            self.points["04313"],
        )
        self.names["LFP-frontera"] = "Frontera del Pertús"
        self.points["LFP-frontera"] = Point(path.coords[-1])
        self.add(
            Section("rfig", "LFP-I001", "I001", "04313", "LFP-frontera", 19800, "U", path, "A"), {}
        )

    def load_portbou(self, records, base=ROOT):
        normal, iberian = approaches(
            {
                k: checked_path(records, k, base)
                for k, v in records.items()
                if "portbou" in k and "archivo" in v
            }
        )
        local = self.sections["022700155"]
        if local.gauge != "I" or local.path.hausdorff_distance(iberian) > 25:
            raise ValueError("Revisar el cruce entre la 270 y el extremo de ancho ibérico")
        self.names["SNCF-portbou"] = "Frontera de Portbou por la vía de ancho estándar"
        self.points["SNCF-portbou"] = Point(normal.coords[-1])
        self.add(
            Section(
                "sncf-portbou-voies",
                "677000-ES",
                "677000",
                "79315",
                "SNCF-portbou",
                metres(normal),
                "U",
                normal,
            ),
            {},
        )

    @classmethod
    def read(cls, stations, base=ROOT):
        records = json.loads((base / "fuentes.json").read_text())
        model = cls()
        model.load_adif(records, stations, base)
        model.load_fgc(records, base)
        model.load_ets(records, base)
        model.load_bidasoa(records, base)
        model.load_lfp(records, base)
        model.load_portbou(records, base)
        for key in sorted(stations - set(model.graph)):
            model.issues.append(("parada sin correspondencia", key))
        return model


def rail_codes(sequence):
    # La estación histórica de León de ancho métrico figura fuera de servicio.
    # El acceso hasta La Asunción es sustitutivo. No genera vía ni longitud.
    return tuple(ALIASES.get(k, k) for k in sequence if k != "05778")
