"""Especificaciones curadas (data/curated/*.json): líneas, fuentes y anotaciones de red."""

from __future__ import annotations

import datetime as dt
import json
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from oniel.domain.annotations import ANNOTATION_KINDS, Scope
from oniel.domain.attributes import (
    ATTRIBUTE_RULES,
    ELECTRIFICATIONS,
    AttributeScalar,
    value_matches,
)

NodeKind = Literal["estacion", "paet", "pb", "bifurcacion", "cambiador", "referencia"]
NodeRank = Literal["principal", "secundario"]


class Position(BaseModel):
    lon: float | None = None
    lat: float | None = None
    km: float | None = None

    @model_validator(mode="after")
    def _one_of(self) -> Position:
        has_coords = self.lon is not None and self.lat is not None
        if has_coords == (self.km is not None):
            raise ValueError("una posición lleva lon/lat o km, no ambas cosas ni ninguna")
        return self


class NodeSpec(BaseModel):
    id: str
    name: str
    kind: NodeKind
    adif_code: str | None = None
    #: «principal» se dibuja siempre; «secundario» se atenúa y se oculta en el esquema compacto.
    rank: NodeRank = "principal"
    #: El nodo lo define otra línea (por ejemplo una estación común): esta línea solo lo
    #: incorpora a su kilometraje y no sobrescribe su nombre, posición ni descripción.
    shared: bool = False
    #: Ajuste cartográfico al eje publicado de otra vía de la misma estación.
    anchor_geometry: bool = False
    #: Línea propietaria del tramo que llega desde el nodo anterior.
    segment_owner: str | None = None
    #: La ficha titular recorre el tramo desde este nodo hasta el anterior.
    segment_reversed: bool = False
    source_id: str | None = None
    position: Position
    reference_pk_km: float | None = None
    description: str | None = None
    details: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _shared_needs_coords(self) -> NodeSpec:
        if self.anchor_geometry and not self.shared:
            raise ValueError("solo se ancla la geometría a un nodo compartido")
        if self.shared and self.position.km is not None:
            raise ValueError(f"el nodo compartido {self.id} necesita lon/lat para situarlo")
        return self


class ConnectionSpec(BaseModel):
    """Una vía que no está cargada y se dibuja a trazos desde un nodo de la línea.

    ``name`` dice qué es y adónde lleva con los nombres que conoce el visitante; el nombre que le
    da Adif, cuando es otro, va en ``official_name`` y no se enseña. Si la conexión llega a otro
    nodo cargado, de esta línea o de otra, lo declara en ``to_node_id`` y dice en
    ``towards_back`` adónde lleva vista desde él: así sale también en su ficha y en su esquema.
    El croquis (``sketch``) acaba entonces en ese nodo; `oniel-data validate` lo comprueba.
    """

    model_config = ConfigDict(extra="forbid")

    id: str
    node_id: str
    name: str
    towards: str
    to_node_id: str | None = None
    towards_back: str | None = None
    official_name: str | None = None
    status: Literal["no_cargada", "disponible"] = "no_cargada"
    sketch: list[tuple[float, float]] = Field(default_factory=list)

    @model_validator(mode="after")
    def _both_ends_or_one(self) -> ConnectionSpec:
        if (self.to_node_id is None) != (self.towards_back is None):
            raise ValueError(
                f"la conexión {self.id} declara to_node_id y towards_back a la vez o ninguno"
            )
        if self.to_node_id == self.node_id:
            raise ValueError(f"la conexión {self.id} empieza y acaba en el mismo nodo")
        return self


class ViaLine(BaseModel):
    """Un trecho del camino hasta una parada que está en otra línea cargada: el tren entra en la
    línea ``line`` por el nodo ``node`` y sigue por ella hasta el nodo del trecho siguiente o,
    en el último, hasta la parada."""

    line: str
    node: str

    #: Distancia de referencia para estimar el tiempo entre dos agujas con itinerario incierto.
    distance_only: bool = False
    #: La vía cargada llega solo hasta esta salida, antes de la parada exterior.
    external_exit: str | None = Field(default=None, min_length=1)
    #: Referencia a una conexión a trazos. Solo para repartir el tiempo
    #: entre las líneas contiguas, sin atribuir tramos a la parte sin cargar.
    connection_after: str | None = Field(default=None, min_length=1)


class StopMapping(BaseModel):
    node: str | None = None
    exits: list[str] = Field(default_factory=list)
    #: Solo con ``exits``: la parada es un nodo de otra línea cargada y este es el camino hasta
    #: ella desde la salida, línea a línea. Lo normal es un solo trecho (se escribe como un
    #: objeto); un tren que cruza una tercera línea antes de llegar lleva una lista. Permite
    #: repartir el tiempo con la distancia por esas líneas en vez de la línea recta, y explicar
    #: en el visor por dónde sigue el tren.
    via: list[ViaLine] = Field(default_factory=list)
    #: Una parada exterior puede alcanzarse por dos ramas. Cada cadena empieza
    #: en su propia salida y termina en la misma parada de la otra línea.
    via_by_exit: dict[str, list[ViaLine]] = Field(default_factory=dict)
    #: Se conocen los dos extremos del enlace, pero no el itinerario entre ellos.
    #: La distancia en línea recta solo sirve para estimar la hora en los tramos conocidos.
    unconfirmed_access: bool = False
    #: Solo con ``exits`` y sin ``via``: kilómetros de vía desde la salida hasta la parada, cuando
    #: una fuente los da y el camino no está cargado (de la bifurcación de Albacete a Elche AV,
    #: por los puntos kilométricos de la línea). El reparto del tiempo los usa en vez de la línea
    #: recta, y un tren que cruza la línea sin parar puede fijarse con ellos.
    track_km: float | None = Field(default=None, gt=0)
    #: Solo con dos ``exits`` o más: la parada queda a un lado de la línea, y el tren que para en
    #: ella deja la línea por la salida más cercana a su parada anterior y vuelve por la más
    #: cercana a la siguiente, sin recorrer los tramos que hay entre las dos (Mérida, a la que se
    #: entra por la bifurcación Granja-Las Encinas y de la que se sale hacia el enlace de La Isla).
    aside: bool = False

    @field_validator("via", mode="before")
    @classmethod
    def _one_or_many(cls, value: object) -> object:
        if value is None:
            return []
        return [value] if isinstance(value, dict | ViaLine) else value

    @model_validator(mode="after")
    def _one_of(self) -> StopMapping:
        if (self.node is None) == (not self.exits):
            raise ValueError("una parada se asigna a un nodo o a una lista de salidas")
        if self.unconfirmed_access and (
            len(self.exits) != 1 or not self.via or self.via[0].node == self.exits[0]
        ):
            raise ValueError(
                "un acceso sin confirmar exige una salida y otra entrada distinta en «via»"
            )
        if self.via and self.node is not None:
            raise ValueError("«via» solo tiene sentido en una parada que es salida de la línea")
        if self.track_km is not None and (self.node is not None or self.via):
            raise ValueError(
                "«track_km» solo tiene sentido en una parada que es salida de la línea y no"
                " lleva «via»"
            )
        if self.aside and len(self.exits) < 2:
            raise ValueError("«aside» solo tiene sentido en una parada con dos salidas o más")
        if self.via_by_exit:
            if self.via or self.track_km is not None:
                raise ValueError("«via_by_exit» no admite «via» ni «track_km»")
            if len(self.via_by_exit) < 2 or sorted(self.exits) != sorted(self.via_by_exit):
                raise ValueError("«via_by_exit» debe cubrir todas las salidas, sin repetirlas")
            for node, hops in self.via_by_exit.items():
                if not hops or hops[0].node != node:
                    raise ValueError(f"el camino por {node} debe empezar en esa misma salida")
            # Comprobar también la cadena completa de cada rama con las reglas de «via».
            self.paths()
        for i, hop in enumerate(self.via):
            if hop.connection_after and (i + 1 == len(self.via) or hop.external_exit):
                raise ValueError("la conexión necesita una línea a continuación")
            if hop.external_exit is not None and (
                i != len(self.via) - 1 or hop.external_exit == hop.node or hop.distance_only
            ):
                raise ValueError(
                    "la salida exterior debe cerrar el último trecho recorrido de «via»"
                )
        lines = [v.line for v in self.via]
        if any(a == b for a, b in zip(lines, lines[1:], strict=False)):
            raise ValueError("«via» repite la misma línea en dos trechos seguidos")
        return self

    def paths(self) -> list[StopMapping]:
        """Asignaciones de una sola cadena, en el orden de las salidas."""
        if self.via_by_exit:
            return [StopMapping(exits=[node], via=self.via_by_exit[node]) for node in self.exits]
        return [self] if self.via else []


class OperatorSpec(BaseModel):
    id: str
    name: str
    role: Literal["operador", "administrador_infraestructura"]
    source_id: str | None = None
    #: Solo para operadores de trenes que circulan por la línea: ``no_publicado`` si no publican
    #: sus horarios en un formato abierto y, por tanto, sus trenes no se cargan ni se cuentan;
    #: ``no_oficial`` si sus trenes se cargan de una compilación que no publica el operador.
    timetable: Literal["cargado", "no_publicado", "no_oficial"] = "cargado"

    @property
    def has_timetable(self) -> bool:
        """Si sus trenes están cargados, sea de una fuente oficial o no."""
        return self.timetable != "no_publicado"


class GeometryPart(BaseModel):
    """Camino entre dos puntos de OSM, sucesión de tramos de Adif o eje GeoJSON recortado.

    Las vías son las de una relación (``relation_id``) o, si el fichero no trae ninguna, las que
    llevan una misma etiqueta ``ref`` (``way_ref``; el enlace de Monforte del Cid son las vías con
    ``ref=048``). Una vía de andén sin etiqueta se identifica por su número de OSM (``way_id``).
    """

    model_config = ConfigDict(populate_by_name=True)

    source_id: str
    file: str
    relation_id: int | None = None
    way_ref: str | None = None
    way_id: int | None = Field(default=None, gt=0)
    #: Códigos CODTRAMO de la tramificación común en el orden de recorrido.
    adif_sections: list[str] | None = Field(default=None, min_length=1)
    #: Una línea GeoJSON ya recortada por el gestor o por el proceso de preparación.
    geojson_id: str | None = Field(default=None, min_length=1)
    #: La parte empieza y acaba justo a la altura de ``from`` y de ``to``, y no en el vértice de
    #: OSM más cercano a cada uno: para un trazado corto, en el que esos metros se notan.
    trim: bool = False
    from_point: tuple[float, float] = Field(alias="from")
    to_point: tuple[float, float] = Field(alias="to")

    @model_validator(mode="after")
    def _one_of(self) -> GeometryPart:
        options = (self.relation_id, self.way_ref, self.way_id, self.geojson_id, self.adif_sections)
        if sum(v is not None for v in options) != 1:
            raise ValueError(
                "una parte de la geometría lleva relation_id, way_ref, way_id, geojson_id o adif_sections"
            )
        if self.adif_sections is not None:
            if len(set(self.adif_sections)) != len(self.adif_sections):
                raise ValueError("tramo de Adif repetido en la misma parte")
            if any(
                len(key) != 9 or not key.isascii() or not key.isdigit()
                for key in self.adif_sections
            ):
                raise ValueError("cada CODTRAMO de Adif debe tener nueve cifras")
        if self.geojson_id is not None and self.trim:
            raise ValueError("el eje GeoJSON ya debe estar recortado a sus extremos")
        return self


class GeometrySource(BaseModel):
    """O una relación OSM encadenada en el orden de sus miembros, o varias partes trazadas."""

    source_id: str
    file: str | None = None
    relation_id: int | None = None
    parts: list[GeometryPart] = Field(default_factory=list)

    @model_validator(mode="after")
    def _one_of(self) -> GeometrySource:
        single = self.file is not None and self.relation_id is not None
        if single == bool(self.parts):
            raise ValueError("geometry_source lleva file+relation_id o una lista de parts")
        return self


class AttributeSection(BaseModel):
    """El valor de un atributo de tramo entre dos nodos de la línea, en cualquier orden.

    Todos los tramos que quedan entre ``from_node`` y ``to_node`` reciben ``value``. Dos secciones
    del mismo atributo no pueden pisarse. ``source_id`` es una fuente de ``sources.json`` y
    ``checked_on``, el día en que el valor se contrastó con ella; ``note`` es para quien mantiene
    el fichero y no se publica. Lo que cada atributo exige está en
    ``oniel.domain.attributes.ATTRIBUTE_RULES``.
    """

    model_config = ConfigDict(extra="forbid")

    attribute: str = Field(pattern=r"^[a-z][a-z0-9_]*$")
    from_node: str
    to_node: str
    value: AttributeScalar
    source_id: str | None = None
    checked_on: dt.date | None = None
    note: str | None = None

    @model_validator(mode="after")
    def _consistent(self) -> AttributeSection:
        where = f"la sección de «{self.attribute}» {self.from_node}–{self.to_node}"
        if self.from_node == self.to_node:
            raise ValueError(f"{where} empieza y termina en el mismo nodo")
        if isinstance(self.value, str) and not self.value.strip():
            raise ValueError(f"{where} no tiene valor")
        rule = ATTRIBUTE_RULES.get(self.attribute)
        if rule is not None and not value_matches(self.value, rule.value_type):
            raise ValueError(
                f"{where} vale {self.value!r} y el atributo es de tipo {rule.value_type.__name__}"
            )
        if rule is not None and rule.values is not None and self.value not in rule.values:
            admitted = ", ".join(sorted(rule.values))
            raise ValueError(f"{where} vale {self.value!r} y el atributo solo admite: {admitted}")
        if rule is not None and rule.sourced and not (self.source_id and self.checked_on):
            raise ValueError(f"{where} no dice su fuente o el día en que se comprobó")
        return self


class PkRestart(BaseModel):
    """Nodo en el que la numeración de puntos kilométricos vuelve a empezar.

    Una línea de Oniel puede juntar dos líneas de Adif, cada una con su kilometraje (de
    Linares-Baeza a Moreda, el de la línea 410; de Moreda a Granada, el de la 416, que empieza en
    cero en Moreda). Los nodos que siguen a ``node`` comparan su PK de referencia con ``pk_km``
    más la distancia medida desde ese nodo. Si los PK disminuyen en el sentido de la ficha,
    se resta la distancia. El propio nodo conserva el PK de la numeración anterior.
    """

    model_config = ConfigDict(extra="forbid")

    node: str
    pk_km: float = 0.0
    pk_decreasing: bool = False


class ZoneSpec(BaseModel):
    """Una zona en la que el visor agrupa las líneas (data/curated/zonas.json).

    Es una clasificación propia de Oniel, no un dato con fuente. ``cities`` son las ciudades de
    la zona, de la más grande a la menos: el visor nombra las que tienen estación cargada.
    """

    model_config = ConfigDict(extra="forbid")

    id: str
    name: str
    sort_order: int
    cities: list[str] = Field(default_factory=list)


class LineSpec(BaseModel):
    id: str
    name: str
    short_name: str | None = None
    sort_order: int = 1
    #: Zona en la que el visor lista la línea; un id de ``zonas.json``. La del extremo más alejado
    #: de Madrid o, si la línea no pasa por Madrid, la zona en la que está.
    zone: str
    mode: str = "ferrocarril"
    infrastructure_manager: str
    gauge_mm: int | None = None
    electrification: str | None = None
    max_speed_kmh: int | None = None
    #: Número de vías de la línea entera; las secciones del atributo ``tracks`` lo cambian por
    #: tramos. Si falta, las secciones tienen que cubrir toda la línea.
    tracks: int | None = None
    opened_on: str | None = None
    reference_length_km: float | None = None
    #: PK de referencia del origen de la línea, cuando su numeración no empieza en cero (la de
    #: Manzanares a Ciudad Real continúa la de Madrid: Manzanares es el PK 197,3).
    pk_origin_km: float = 0.0
    #: Los PK disminuyen cuando la ficha sigue el sentido contrario al de la numeración.
    pk_decreasing: bool = False
    #: Nodos en los que la numeración vuelve a empezar, si la línea junta varias de Adif.
    pk_restarts: list[PkRestart] = Field(default_factory=list)
    #: Diferencia admitida entre el PK de referencia y el kilómetro medido sobre la geometría.
    pk_tolerance_km: float = 1.5
    status: Literal["disponible", "prevista"] = "disponible"
    description: str | None = None
    geometry_source: GeometrySource
    verification_source_id: str | None = None
    #: Id de la línea de la que esta es un baipás: une dos nodos de aquella por otro camino, que
    #: evita lo que hay entre ellos (el de Zaragoza rodea Zaragoza-Delicias). Sus trenes no se
    #: eligen con un filtro propio: son los de aquella línea que no paran ni salen de ella entre
    #: los dos nodos (``oniel.sim.passes.Bypass``).
    bypass_of: str | None = None
    #: Id de la línea de la que esta cuelga por ser un enlace: una vía corta que une un nodo de
    #: aquella con un nodo de otra línea (el de Monforte del Cid une la línea de Murcia con la de
    #: Alicante). El visor la lista bajo aquella y el comparador la cuenta como parte suya, pero,
    #: a diferencia de un baipás, elige sus trenes con su propio filtro y sus asignaciones.
    link_of: str | None = None
    #: Nodo contiguo de la principal hacia el que se incorpora el enlace, si se conoce.
    link_towards: str | None = None
    link_reversal_at: str | None = None

    @field_validator("electrification")
    @classmethod
    def _electrification(cls, value: str | None) -> str | None:
        if value is not None and value not in ELECTRIFICATIONS:
            raise ValueError(f"electrificación {value!r} fuera del criterio admitido")
        return value


class SlowRun(BaseModel):
    """Dos paradas seguidas entre las que hay otra vía, paralela y más lenta, que no está cargada.

    Un viaje que las lleva seguidas y tarda ``min_minutes`` o más de una a otra va por esa otra
    vía: no recorre esta línea (de Valladolid a Burgos, 36 a 47 minutos por la alta velocidad y
    67 o más por la convencional).
    """

    model_config = ConfigDict(extra="forbid")

    stop_ids: tuple[str, str]
    min_minutes: int = Field(gt=0)


class ResumedService(BaseModel):
    """Servicio íntegro en ambos sentidos a partir de la edición de la reapertura."""

    model_config = ConfigDict(extra="forbid")
    product: str = Field(min_length=1)
    stop_ids: list[str] = Field(min_length=2)
    since: dt.date

    @model_validator(mode="after")
    def _distinct(self) -> ResumedService:
        if len(set(self.stop_ids)) != len(self.stop_ids):
            raise ValueError("una parada repetida en el servicio restablecido")
        return self


class CorridorFilter(BaseModel):
    description: str = ""
    required_stop_ids: list[str] = Field(default_factory=list)
    any_of_stop_ids: list[str] = Field(default_factory=list)
    #: Mínimo de paradas distintas del viaje que sean nodos de la línea.
    min_node_stops: int = 0
    exclude_stop_ids: list[str] = Field(default_factory=list)
    #: Parejas (o series) de paradas que, si el viaje las lleva seguidas en ese orden o en el
    #: inverso, lo hacen entrar aunque no cumpla lo anterior: sirve para los trenes que recorren
    #: la línea entre dos estaciones sin parar entre ellas, cuando eso los distingue de los de una
    #: línea paralela (de Sevilla a Córdoba sin paradas solo se va por la alta velocidad).
    consecutive_stop_ids: list[list[str]] = Field(default_factory=list)
    #: Parejas de paradas seguidas que, si el viaje tarda demasiado entre ellas, lo dejan fuera:
    #: va por una vía paralela que no está cargada. Se aplica a lo que entra por el filtro y por
    #: ``consecutive_stop_ids``; una regla de recorrido manda sobre ello, como sobre las paradas
    #: excluidas.
    slow_runs: list[SlowRun] = Field(default_factory=list)
    #: Una edición anterior puede anunciar el horario ordinario mientras rige el plan
    #: sustitutivo. El relevo se fija con active_from, sin prolongar ningún calendario.
    resumed_services: list[ResumedService] = Field(default_factory=list)

    @model_validator(mode="after")
    def _runs_have_two_stops(self) -> CorridorFilter:
        if any(len(run) < 2 or len(set(run)) != len(run) for run in self.consecutive_stop_ids):
            raise ValueError("cada serie de consecutive_stop_ids lleva dos paradas distintas o más")
        return self


class RouteObservation(BaseModel):
    """Una circulación identificada por su operador, número, día y sentido entre las paradas."""

    operator_id: str
    train_number: str
    date: dt.date
    from_stop_id: str
    source_id: str


class RouteOverride(BaseModel):
    """Viajes que recorren esta línea solo en parte de su recorrido y siguen por otra línea cargada,
    o que la cruzan sin parar en ella entre paradas de otras líneas.

    Un viaje encaja si su horario lleva ``consecutive_stop_ids`` seguidas, en ese orden o en el
    inverso. La regla se escribe en el sentido de esa secuencia: para un viaje en sentido
    contrario, ``from_stop_id`` y ``to_stop_id`` se intercambian. Los viajes que encajan entran
    en la línea aunque no pasen el filtro de corredor, y solo se resuelven con las paradas desde
    ``from_stop_id`` hasta ``to_stop_id`` (por defecto, desde el origen o hasta el destino). Si
    una de esas dos paradas no es un nodo de la línea, el tren sale o entra por la salida que le
    da su asignación. ``stop_mappings`` sustituye, solo para estos viajes, la asignación general
    de las paradas que indique.
    """

    id: str
    description: str
    consecutive_stop_ids: list[str] = Field(min_length=2)
    #: Dos servicios pueden tener las mismas paradas y seguir líneas paralelas.
    #: El número se contrasta junto con la secuencia, también en sentido inverso.
    train_numbers: list[str] | None = Field(default=None, min_length=1)
    #: Limita un desvío temporal a los viajes acreditados, en su edición.
    trip_ids: list[str] | None = Field(default=None, min_length=1)
    #: Un trip_id puede repetirse en otro fichero sin el tren que lleva esas plazas.
    shared_ticket_only: bool = False
    from_stop_id: str | None = None
    to_stop_id: str | None = None
    stop_mappings: dict[str, StopMapping] = Field(default_factory=dict)
    #: Con esta lista solo se atribuyen pasos en los días y sentidos observados.
    observations: list[RouteObservation] | None = None
    #: Entre estas dos bifurcaciones las fuentes no distinguen el itinerario.
    #: Se conservan las paradas del viaje y los pasos fuera de la zona dudosa.
    unresolved_between_nodes: tuple[str, str] | None = None
    #: Sustituye el paso por un tramo con los mismos extremos, solo el día acreditado o, con
    #: ``usual_source_id``, todos los días.
    replaces_segment: str | None = Field(default=None, min_length=1)
    #: Vía habitual de estos números en el sentido de la secuencia, según esta fuente. En el
    #: sentido contrario la regla no se aplica: cada sentido suele llevar su propia vía.
    usual_source_id: str | None = Field(default=None, min_length=1)

    @model_validator(mode="after")
    def _consistent(self) -> RouteOverride:
        if self.usual_source_id:
            if not self.replaces_segment or not self.train_numbers or self.observations is not None:
                raise ValueError(
                    f"la vía habitual {self.id} necesita el tramo que sustituye y los números de"
                    " tren, sin observaciones por fecha"
                )
        elif self.replaces_segment and (not self.observations or not self.trip_ids):
            raise ValueError(f"la variante {self.id} necesita viajes y observaciones")
        for observation in self.observations or ():
            if (
                not self.from_stop_id
                or not self.to_stop_id
                or observation.from_stop_id not in (self.from_stop_id, self.to_stop_id)
            ):
                raise ValueError(
                    f"la observación de {self.id} necesita las dos paradas y el sentido"
                )
        if len(set(self.consecutive_stop_ids)) != len(self.consecutive_stop_ids):
            raise ValueError(f"la regla {self.id} repite paradas en consecutive_stop_ids")
        for ref in (self.from_stop_id, self.to_stop_id):
            if ref is not None and ref not in self.consecutive_stop_ids:
                raise ValueError(
                    f"la regla {self.id}: la parada {ref} tiene que estar en consecutive_stop_ids"
                )
        if self.from_stop_id is not None and self.from_stop_id == self.to_stop_id:
            raise ValueError(f"la regla {self.id} empieza y termina en la misma parada")
        if self.from_stop_id is None and self.to_stop_id is None and not self.stop_mappings:
            raise ValueError(f"la regla {self.id} no cambia nada: ni tramo ni asignaciones")
        return self

    def mapping_for(self, stop_id: str, general: dict[str, StopMapping]) -> StopMapping | None:
        return self.stop_mappings.get(stop_id) or general.get(stop_id)


class NetworkSpec(BaseModel):
    line: LineSpec
    operators: list[OperatorSpec]
    nodes: list[NodeSpec]
    attribute_sections: list[AttributeSection] = Field(default_factory=list)
    connections: list[ConnectionSpec] = Field(default_factory=list)
    stop_mappings: dict[str, StopMapping] = Field(default_factory=dict)
    corridor_filter: CorridorFilter = Field(default_factory=CorridorFilter)
    route_overrides: list[RouteOverride] = Field(default_factory=list)

    @model_validator(mode="before")
    @classmethod
    def _no_track_sections(cls, data: Any) -> Any:
        # La forma anterior se retiró: aceptarla en silencio dejaría la línea entera con el valor
        # por defecto y sin sus tramos de vía única.
        if isinstance(data, dict) and "track_sections" in data:
            raise ValueError(
                "track_sections ya no existe: el número de vías se declara en attribute_sections"
                ' con "attribute": "tracks" y el número en "value"'
            )
        return data

    @model_validator(mode="after")
    def _consistent(self) -> NetworkSpec:
        ids = {n.id for n in self.nodes}
        if len(ids) != len(self.nodes):
            raise ValueError("ids de nodo repetidos")
        for i, node in enumerate(self.nodes):
            if node.segment_reversed and not node.segment_owner:
                raise ValueError(f"{node.id}: solo se puede invertir un tramo compartido")
            if node.segment_owner is not None and (
                i == 0
                or node.segment_owner == self.line.id
                or not node.shared
                or not self.nodes[i - 1].shared
            ):
                raise ValueError(
                    f"el tramo compartido hasta {node.id} necesita dos nodos compartidos"
                )
        for c in self.connections:
            if c.node_id not in ids:
                raise ValueError(f"la conexión {c.id} apunta a un nodo desconocido {c.node_id}")
        self._check_mappings(self.stop_mappings, ids, "la parada")
        for restart in self.line.pk_restarts:
            if restart.node not in ids:
                raise ValueError(f"pk_restarts apunta a un nodo desconocido {restart.node}")
        for t in self.attribute_sections:
            for ref in (t.from_node, t.to_node):
                if ref not in ids:
                    raise ValueError(
                        f"la sección de «{t.attribute}» {t.from_node}–{t.to_node} apunta a un"
                        f" nodo desconocido {ref}"
                    )
        if self.line.bypass_of is not None and self.line.link_of is not None:
            raise ValueError(
                f"la línea {self.line.id} se declara baipás y enlace a la vez: es una cosa o la otra"
            )
        if self.line.bypass_of is not None:
            if self.line.bypass_of == self.line.id:
                raise ValueError(f"la línea {self.line.id} se declara baipás de sí misma")
            if self.stop_mappings or self.route_overrides:
                raise ValueError(
                    f"la línea {self.line.id} es un baipás: sus trenes son los de"
                    f" {self.line.bypass_of} que no paran entre sus dos extremos, y no lleva"
                    " stop_mappings ni route_overrides"
                )
        if self.line.link_reversal_at and (not self.line.link_of or self.line.link_towards):
            raise ValueError("la inversión necesita un enlace con dos brazos hasta la estación")
        if self.line.link_towards and not self.line.link_of:
            raise ValueError("solo un enlace puede declarar un sentido de incorporación")
        if self.line.link_of == self.line.id:
            raise ValueError(f"la línea {self.line.id} se declara enlace de sí misma")
        rule_ids = [r.id for r in self.route_overrides]
        if len(set(rule_ids)) != len(rule_ids):
            raise ValueError("ids de regla de recorrido repetidos en route_overrides")
        for r in self.route_overrides:
            if r.unresolved_between_nodes:
                a, b = r.unresolved_between_nodes
                if (
                    a == b
                    or a not in ids
                    or b not in ids
                    or r.observations is not None
                    or not (r.train_numbers or r.trip_ids)
                ):
                    raise ValueError(
                        f"la regla {r.id} necesita dos nodos distintos de la línea y viajes concretos para el intervalo sin confirmar"
                    )
            self._check_mappings(r.stop_mappings, ids, f"la regla {r.id}: la parada")
            for boundary in (r.from_stop_id, r.to_stop_id):
                if boundary is not None and r.mapping_for(boundary, self.stop_mappings) is None:
                    raise ValueError(
                        f"la regla {r.id}: la parada {boundary} no tiene asignación en stop_mappings"
                    )
        return self

    def _check_mappings(self, mappings: dict[str, StopMapping], ids: set[str], what: str) -> None:
        for stop_id, m in mappings.items():
            for ref in [m.node, *m.exits]:
                if ref is not None and ref not in ids:
                    raise ValueError(f"{what} {stop_id} apunta a un nodo desconocido {ref}")
            if any(v.line == self.line.id for path in m.paths() for v in path.via):
                raise ValueError(f"{what} {stop_id}: «via» apunta a esta misma línea")

    @property
    def node_stop_ids(self) -> frozenset[str]:
        """Paradas GTFS que son nodos de la línea (no salidas hacia fuera)."""
        return frozenset(s for s, m in self.stop_mappings.items() if m.node is not None)


class SourceSpec(BaseModel):
    id: str
    name: str
    publisher: str
    url: str | None = None
    license: str | None = None
    license_url: str | None = None
    retrieved_on: str | None = None
    coverage: str | None = None
    notes: str | None = None
    file: str | None = None


class AdditionalCall(BaseModel):
    """Parada del horario regional que no figura en una oferta de extremo a extremo."""

    model_config = ConfigDict(extra="forbid")
    between: tuple[str, str]
    stop_id: str = Field(min_length=1)
    arrival_s: int = Field(ge=0)
    departure_s: int = Field(ge=0)
    pickup_type: Literal[0, 1]
    drop_off_type: Literal[0, 1]

    @model_validator(mode="after")
    def _consistent(self) -> AdditionalCall:
        if self.stop_id in self.between or self.arrival_s > self.departure_s:
            raise ValueError("parada adicional incoherente")
        return self


class RegionalOffer(BaseModel):
    """Trenes de otra edición oficial para fechas concretas de ese mismo periodo."""

    model_config = ConfigDict(extra="forbid")
    file: str = Field(pattern=r"^[a-z0-9_-]+\.zip$")
    route: str = Field(min_length=1)
    trips: list[str] = Field(min_length=1)


class RegionalRevision(RegionalOffer):
    """Oferta regional contrastada con un aviso para el mismo tren nacional."""

    number: str = Field(min_length=1)
    previous_origin: str = Field(min_length=1)
    previous_departure_s: int = Field(ge=0)
    origin: str = Field(min_length=1)
    destination: str = Field(min_length=1)
    departure_s: int = Field(ge=0)
    arrival_s: int = Field(ge=0)
    except_dates: list[dt.date] = Field(default_factory=list)
    # Días que el fichero regional no alcanza y que respalda el cuadro citado en «notice».
    notice_dates: list[dt.date] = Field(default_factory=list)
    notice: str = Field(min_length=1)


class RailTerminal(BaseModel):
    """Extremo del tren en un transbordo. Horas de la oferta conjunta y del tren en segundos."""

    model_config = ConfigDict(extra="forbid")
    stop_id: str = Field(min_length=1)
    # Número comercial -> (hora del fichero nacional, hora ferroviaria contrastada).
    times: dict[str, tuple[int, int]] = Field(min_length=1)
    # Si el transbordo falta en el GTFS, la primera hora corresponde a su
    # parada vecina en el lado del tren. La segunda es la del transbordo.
    adjacent_stop_id: str | None = Field(default=None, min_length=1)


class SharedSection(BaseModel):
    """Una oferta de un tramo del mismo tren, con sus propias horas de enlace."""

    model_config = ConfigDict(extra="forbid")
    train_number: str = Field(min_length=1)
    # Parada intermedia del tren que no figura en el billete de enlace.
    # Se exige el código y se cotejan los dos segundos del horario completo.
    train_only_stop: tuple[str, int, int] | None = None
    # Una diferencia horaria localizada, solo si se ha cotejado en las dos ofertas.
    difference: tuple[str, tuple[int, int], tuple[int, int]] | None = None
    # Un billete regional puede autorizar paradas que el de larga distancia
    # reserva a la subida (o a la bajada). Se coteja el extremo completo.
    regional_pickups: tuple[str, ...] = ()
    regional_drop_offs: tuple[str, ...] = ()

    @model_validator(mode="after")
    def _access(self) -> SharedSection:
        calls = self.regional_pickups + self.regional_drop_offs
        if calls and (
            self.regional_pickups
            and self.regional_drop_offs
            or self.train_only_stop
            or self.difference
            or len(set(calls)) != len(calls)
            or not all(calls)
        ):
            raise ValueError("Acceso regional incompatible con el tramo compartido")
        return self


class CancelledTrain(BaseModel):
    """Tren que el horario publicado excluye expresamente en una fecha."""

    model_config = ConfigDict(extra="forbid")
    number: str = Field(min_length=1)
    origin: str = Field(min_length=1)
    destination: str = Field(min_length=1)
    departure_s: int = Field(ge=0)
    arrival_s: int = Field(ge=0)


class ConfirmedDeparture(BaseModel):
    """Salida cotejada con otro cuadro y, cuando consta, la hora de llegada."""

    model_config = ConfigDict(extra="forbid")
    stop_id: str = Field(min_length=1)
    arrival_s: int = Field(ge=0)
    original_s: int = Field(ge=0)
    departure_s: int = Field(ge=0)

    confirmed_arrival_s: int | None = Field(default=None, ge=0)
    at_origin: bool = False

    @model_validator(mode="after")
    def _consistent(self) -> ConfirmedDeparture:
        llegada = self.arrival_s if self.confirmed_arrival_s is None else self.confirmed_arrival_s
        if (
            self.arrival_s > self.original_s
            or llegada > self.departure_s
            or (
                self.at_origin
                and (self.arrival_s != self.original_s or llegada != self.departure_s)
            )
            or self.original_s == self.departure_s
        ):
            raise ValueError("salida confirmada incoherente")
        return self


class RegionalSeat(BaseModel):
    """Una oferta de Media Distancia en plazas de otro tren, sin unir los permisos."""

    model_config = ConfigDict(extra="forbid")
    regional_number: str = Field(min_length=1)
    ticket_product: Literal["Regional", "Media Distancia", "Avant"] = "Regional"
    train_number: str = Field(min_length=1)
    # La misma oferta puede viajar en trenes distintos en fechas disjuntas.
    other_train_numbers: tuple[str, ...] = ()
    product: str = Field(min_length=1)
    stops: tuple[str, ...] = Field(min_length=2)

    @property
    def train_numbers(self) -> tuple[str, ...]:
        return self.train_number, *self.other_train_numbers


class TripChange(BaseModel):
    """Excepción documentada para viajes concretos de una edición del GTFS."""

    model_config = ConfigDict(extra="forbid")
    source_id: str = Field(min_length=1)
    trip_ids: list[str]
    # Los extremos se dan en el orden de las paradas o en el contrario.
    # En un traslado completo se escribe «todo» expresamente.
    road: Literal["todo"] | list[str] | None = Field(default=None, min_length=1)
    # Un aviso puede afectar a fines de semana separados de un mismo viaje.
    road_dates: tuple[dt.date, ...] | None = Field(default=None, min_length=1)
    terminal: RailTerminal | None = None
    # Exprésalo cuando el fichero da la llegada y salida de ambos medios
    # en la misma parada. Se descarta la hora que corresponde al autobús.
    transfer_stop: str | None = Field(default=None, min_length=1)
    # Si hay desvío, el tren sigue, pero deja de hacer una parada intermedia.
    skipped_stop: str | None = Field(default=None, min_length=1)
    # Cuando el aviso numera con un solo tren dos ofertas que se solapan,
    # se indica el número que continúa y el punto en que enlazan.
    extension_of: str | None = Field(default=None, min_length=1)
    join_at: str | None = Field(default=None, min_length=1)
    # Un billete puede acabar en otro tren. La oferta se corta en el enlace
    # solo si las llegadas restantes coinciden con las del segundo tren.
    transfer_to: str | None = Field(default=None, min_length=1)
    additional_call: AdditionalCall | None = None
    cancelled_train: CancelledTrain | None = None
    confirmed_departure: ConfirmedDeparture | None = None
    regional_offer: RegionalOffer | None = None
    regional_revision: RegionalRevision | None = None
    regional_seat: RegionalSeat | None = None
    # Se puede acotar a parte de los días del viaje, incluidos ambos extremos.
    period: tuple[dt.date, dt.date] | None = None
    # Otras ofertas de conexión pueden repetir el mismo tren. Se comprueba
    # la coincidencia del trayecto conservado cada día antes de descontarlo.
    same_rail_as: str | None = Field(default=None, min_length=1)
    shared_section: SharedSection | None = None

    @model_validator(mode="after")
    def _consistent(self) -> TripChange:
        actions = (
            # Un billete puede cubrir solo parte de otro tren, sin autobús en los extremos.
            self.road if self.road is not None else self.shared_section,
            self.skipped_stop or self.transfer_to,
            self.extension_of,
            self.additional_call,
            self.cancelled_train,
            self.confirmed_departure,
            self.regional_offer,
            self.regional_revision,
            self.regional_seat,
        )
        if sum(x is not None for x in actions) != 1:
            raise ValueError("cada cambio debe indicar un único tipo de excepción")
        if bool(self.join_at) != bool(self.extension_of or self.transfer_to):
            raise ValueError("el enlace requiere el tren y la parada común")
        if self.road_dates is not None:
            if self.road is None or self.period is not None:
                raise ValueError("los días de autobús requieren carretera y excluyen el periodo")
            if tuple(sorted(set(self.road_dates))) != self.road_dates:
                raise ValueError("los días de autobús deben ser únicos y estar ordenados")
        if self.transfer_stop and (
            not isinstance(self.road, list)
            or self.terminal
            or self.same_rail_as
            or self.shared_section
        ):
            raise ValueError("la hora del transbordo requiere un único trayecto de tren")
        if self.shared_section and (self.road == "todo" or self.same_rail_as or self.terminal):
            raise ValueError("la oferta compartida requiere un tramo ferroviario que cotejar")
        if self.terminal and (
            not isinstance(self.road, list) or not self.period or self.same_rail_as
        ):
            raise ValueError("el horario del extremo requiere un transbordo acotado en el tiempo")
        if self.regional_offer:
            # Una lanzadera independiente no tiene un tren nacional al que añadir días.
            references = 0 if self.regional_offer.route == "R13" else 1
            if self.period or len(self.trip_ids) != references:
                raise ValueError("revisar los viajes de referencia y el calendario regional")
        elif not self.trip_ids:
            raise ValueError("falta el viaje al que se aplica el cambio")
        if self.regional_seat:
            seat = self.regional_seat
            if (
                self.period
                or len(self.trip_ids) != len(set(self.trip_ids))
                or seat.regional_number in seat.train_numbers
                or len(set(seat.train_numbers)) != len(seat.train_numbers)
                or not all(n.strip() for n in seat.train_numbers)
                or not all(seat.stops)
            ):
                raise ValueError("Revisar el tren y la oferta regional de cada variante")
        if self.cancelled_train and (
            len(self.trip_ids) != 1 or not self.period or self.period[0] != self.period[1]
        ):
            raise ValueError("la supresión requiere un solo viaje y un día exacto")
        if self.regional_revision and not self.period:
            raise ValueError("la revisión regional necesita su vigencia")
        if self.confirmed_departure and not self.period:
            raise ValueError("la salida confirmada necesita su vigencia")
        if self.additional_call and not self.period:
            raise ValueError("la parada adicional necesita su vigencia")
        if self.same_rail_as and (self.road is None or self.road == "todo"):
            raise ValueError("no hay tramo ferroviario que cotejar")
        if self.period and self.period[0] > self.period[1]:
            raise ValueError("intervalo de días invertido")
        return self


class FeedSpec(BaseModel):
    """Un fichero de horarios que carga `import all` (clave ``feeds`` de sources.json).

    Cada fichero es un conjunto de datos: se guarda con su fuente, su operador y el día en que se
    descargó, y los anteriores siguen en la lista mientras se quiera conservar su histórico.
    """

    model_config = ConfigDict(extra="forbid")

    #: Ruta relativa a ``data/``, con la fecha de descarga en el nombre.
    file: str
    source_id: str
    operator_id: str
    retrieved_on: dt.date
    #: Si el histórico llega incompleto, conservar hasta la víspera la edición anterior.
    active_from: dt.date | None = None
    #: Último día contrastado al autorizar un refresco parcial. No cambia el calendario.
    confirmed_expiry: dt.date | None = None
    #: Cada recorte solo sirve para los identificadores de esta edición.
    trip_changes: list[TripChange] = Field(default_factory=list)
    #: Nombre con el que se rotulan todos los trenes del fichero, cuando el que trae no le dice
    #: nada al visitante (el de Ouigo los llama «TGV», la categoría de la UIC).
    product: str | None = None
    #: Prefijo que el fichero antepone a los códigos de estación de Adif en sus ``stop_id`` (el de
    #: Ouigo usa el código UIC: «0071» y el código de Adif). Se quita al leerlo, de modo que sus
    #: paradas son las mismas que las de los demás ficheros y valen las mismas asignaciones.
    stop_id_prefix: str | None = None
    #: Códigos de parada que el fichero trae distintos del de Adif, con el de Adif que les
    #: corresponde (la compilación de Iryo escribe 37700 para Puertollano, que es 37300). Se
    #: cambian al leerlo, de modo que valen las asignaciones de todas las líneas.
    stop_id_aliases: dict[str, str] = Field(default_factory=dict)
    #: ``false`` si el fichero usa los códigos de estación de Adif pero con sus propios nombres y
    #: coordenadas (Iryo o SNCF): sus trenes se cargan, y el nombre y la
    #: posición de las paradas asignadas los siguen poniendo los ficheros oficiales.
    names_stops: bool = True
    #: Campo que contiene el número comercial; SNCF lo publica en trip_headsign.
    #: Si la compañía no publica número, se identifica la salida por línea y hora.
    train_number_field: Literal["trip_short_name", "trip_headsign", "route_departure"] = (
        "trip_short_name"
    )


#: Tipos de geometría GeoJSON que admite una anotación con geometría propia.
GEOMETRY_TYPES = ("Point", "LineString", "MultiLineString", "Polygon", "MultiPolygon")


#: Caja en la que tiene que caer una geometría propia: la península y sus vecinos.
GEOMETRY_BOUNDS = (-12.5, 34.0, 6.0, 46.0)


def _positions(coordinates: Any) -> list[tuple[float, float]]:
    """Las posiciones (longitud, latitud) de unas coordenadas GeoJSON, a cualquier profundidad."""
    if (
        isinstance(coordinates, list)
        and len(coordinates) >= 2
        and all(isinstance(v, int | float) and not isinstance(v, bool) for v in coordinates)
    ):
        return [(float(coordinates[0]), float(coordinates[1]))]
    if isinstance(coordinates, list) and coordinates:
        return [p for part in coordinates for p in _positions(part)]
    raise ValueError("coordenadas mal formadas")


class MilestoneSpec(BaseModel):
    """Un hito fechado de una anotación, con la fuente que da la fecha."""

    model_config = ConfigDict(extra="forbid")

    #: Lo que se sabe de la fecha: el año, el mes o el día (``AAAA``, ``AAAA-MM`` o ``AAAA-MM-DD``).
    date: str = Field(pattern=r"^\d{4}(-(0[1-9]|1[0-2])(-(0[1-9]|[12]\d|3[01]))?)?$")
    #: Qué pasó, en una frase neutra.
    text: str = Field(min_length=1)
    #: Id de ``sources.json``; tiene que estar entre las fuentes de la anotación.
    source_id: str


class AnnotationSpec(BaseModel):
    """Algo que pasa sobre la red entre dos fechas según una fuente (data/curated/anotaciones.json).

    El tipo (``kind``) es uno de los declarados en ``oniel.domain.annotations.ANNOTATION_KINDS``,
    que fija sus estados válidos, los alcances que admite y qué campos exige. El alcance es uno de
    tres: de ``from_node`` a ``to_node``, dos nodos de ``line_id`` en el orden de su kilometraje,
    con todos los tramos que quedan entre ambos; un nodo (``node_id``); o una ``geometry`` propia,
    para lo que no cuelga de la red cargada. Las fechas son días completos: la anotación está
    vigente desde ``start_date`` y deja de estarlo el día ``ended_on``.
    """

    model_config = ConfigDict(extra="forbid")

    id: str
    kind: str
    status: str
    line_id: str | None = None
    from_node: str | None = None
    to_node: str | None = None
    node_id: str | None = None
    #: Geometría GeoJSON en WGS 84 (longitud, latitud).
    geometry: dict[str, Any] | None = None
    start_date: dt.date | None = None
    #: Previsión de fin publicada por la fuente, como fecha o como texto («otoño de 2027»).
    expected_end_date: dt.date | None = None
    expected_end_text: str | None = None
    #: Día en que terminó (en una interrupción, el día en que se reanudó la circulación).
    ended_on: dt.date | None = None
    #: Nombre propio de lo anotado, cuando lo tiene («Variante de Loja»).
    title: str | None = Field(default=None, min_length=1)
    #: Motivo o descripción en una frase neutra.
    reason: str | None = Field(default=None, min_length=1)
    #: Precisión opcional: hasta dónde llegan los trenes, qué sigue en servicio.
    note: str | None = None
    #: Hitos fechados, del más antiguo al más reciente, cada uno con la fuente que da su fecha.
    milestones: list[MilestoneSpec] = Field(default_factory=list)
    #: Ids de ``sources.json``; la primera es la fuente principal, la que se cita junto a la fecha.
    source_ids: list[str] = Field(min_length=1)
    #: Día de la última comprobación en las fuentes.
    checked_on: dt.date

    @property
    def scope(self) -> Scope:
        if self.geometry is not None:
            return "geometria"
        return "nodo" if self.node_id is not None else "tramo"

    @property
    def label(self) -> str:
        """Cómo se nombra la entrada en los mensajes: «la interrupción <id>»."""
        kind = ANNOTATION_KINDS.get(self.kind)
        return f"{kind.label if kind else 'la anotación'} {self.id}"

    @model_validator(mode="after")
    def _consistent(self) -> AnnotationSpec:
        label = self.label
        kind = ANNOTATION_KINDS.get(self.kind)
        if kind is None:
            raise ValueError(
                f"{label} es de un tipo sin declarar, {self.kind};"
                f" los declarados son: {', '.join(ANNOTATION_KINDS)}"
            )
        if self.status not in kind.statuses:
            raise ValueError(
                f"{label} tiene un estado que su tipo no admite, {self.status};"
                f" los válidos son: {', '.join(kind.statuses)}"
            )
        stretch = (self.line_id, self.from_node, self.to_node)
        given = [
            name
            for name, present in (
                ("tramo", any(v is not None for v in stretch)),
                ("nodo", self.node_id is not None),
                ("geometria", self.geometry is not None),
            )
            if present
        ]
        if len(given) != 1:
            raise ValueError(
                f"{label} necesita un único alcance: line_id con from_node y to_node, node_id"
                " o geometry"
            )
        if given[0] == "tramo" and any(v is None for v in stretch):
            raise ValueError(f"{label} necesita line_id, from_node y to_node")
        if self.scope not in kind.scopes:
            raise ValueError(
                f"{label} tiene un alcance que su tipo no admite, {self.scope};"
                f" los válidos son: {', '.join(kind.scopes)}"
            )
        if self.geometry is not None and (
            self.geometry.get("type") not in GEOMETRY_TYPES or not self.geometry.get("coordinates")
        ):
            raise ValueError(
                f"{label}: geometry tiene que ser una geometría GeoJSON con coordenadas"
                f" ({', '.join(GEOMETRY_TYPES)})"
            )
        if self.geometry is not None:
            try:
                positions = _positions(self.geometry["coordinates"])
            except ValueError as error:
                raise ValueError(f"{label}: geometry tiene {error}") from None
            west, south, east, north = GEOMETRY_BOUNDS
            if not all(west <= lon <= east and south <= lat <= north for lon, lat in positions):
                raise ValueError(
                    f"{label}: geometry tiene puntos fuera de la península; las coordenadas"
                    " van como longitud y latitud"
                )
        dates = [m.date for m in self.milestones]
        if dates != sorted(dates):
            raise ValueError(f"{label}: los hitos van del más antiguo al más reciente")
        for m in self.milestones:
            if m.source_id not in self.source_ids:
                raise ValueError(
                    f"{label}: el hito de {m.date} cita la fuente {m.source_id}, que no está"
                    " entre sus source_ids"
                )
            if m.date[:10] > self.checked_on.isoformat():
                raise ValueError(f"{label}: el hito de {m.date} es posterior a la comprobación")
        for name in kind.required:
            if getattr(self, name) is None:
                raise ValueError(f"{label} no tiene {name}, que su tipo exige")
        if self.title is None and self.reason is None:
            raise ValueError(f"{label} necesita title o reason")
        if self.from_node is not None and self.from_node == self.to_node:
            raise ValueError(f"{label} empieza y termina en el mismo nodo")
        if len(set(self.source_ids)) != len(self.source_ids):
            raise ValueError(f"{label} repite fuentes")
        start = self.start_date
        expected = self.expected_end_date
        if start is not None and expected is not None and expected < start:
            raise ValueError(f"{label} prevé terminar antes de empezar")
        if self.status == "programada" and (start is None or expected is None or expected <= start):
            raise ValueError(f"{label}: una interrupción programada necesita dos fechas distintas")
        if (self.status in kind.ended_statuses) != (self.ended_on is not None):
            raise ValueError(
                f"{label}: el estado {self.status} no encaja con ended_on;"
                f" lo llevan los estados {', '.join(sorted(kind.ended_statuses))} y solo ellos"
            )
        if self.ended_on is not None:
            if start is not None and self.ended_on < start:
                raise ValueError(f"{label} termina antes de empezar")
            if self.ended_on > self.checked_on:
                raise ValueError(f"{label} termina después de la fecha de consulta")
        return self

    def active_on(self, day: dt.date) -> bool:
        started = self.start_date is None or self.start_date <= day
        end = self.expected_end_date if self.status == "programada" else self.ended_on
        return started and (end is None or day < end)


class AnnotationsFile(BaseModel):
    model_config = ConfigDict(extra="forbid")

    annotations: list[AnnotationSpec]

    @model_validator(mode="after")
    def _unique_ids(self) -> AnnotationsFile:
        ids = [a.id for a in self.annotations]
        if len(set(ids)) != len(ids):
            raise ValueError("ids de anotación repetidos")
        return self


def load_network_spec(path: Path) -> NetworkSpec:
    return NetworkSpec.model_validate(json.loads(path.read_text(encoding="utf-8")))


def load_annotations(path: Path) -> list[AnnotationSpec]:
    raw = json.loads(path.read_text(encoding="utf-8"))
    return AnnotationsFile.model_validate(raw).annotations


def load_zones(path: Path) -> list[ZoneSpec]:
    """Zonas del registro, en el orden en que se enseñan; ni el id ni el orden pueden repetirse."""
    raw = json.loads(path.read_text(encoding="utf-8"))
    zones = sorted((ZoneSpec.model_validate(z) for z in raw["zones"]), key=lambda z: z.sort_order)
    for field in ("id", "sort_order"):
        values = [getattr(z, field) for z in zones]
        if len(values) != len(set(values)):
            raise ValueError(f"zonas.json repite un valor de {field}")
    return zones


def load_sources(path: Path) -> list[SourceSpec]:
    raw = json.loads(path.read_text(encoding="utf-8"))
    return [SourceSpec.model_validate(s) for s in raw["sources"]]


def load_feeds(path: Path) -> list[FeedSpec]:
    """Ficheros de horarios declarados en sources.json, del más antiguo al más reciente.

    Cada uno tiene que citar una fuente registrada y no puede repetirse.
    """
    raw = json.loads(path.read_text(encoding="utf-8"))
    feeds = [FeedSpec.model_validate(f) for f in raw.get("feeds", [])]
    known = {s["id"] for s in raw["sources"]}
    for feed in feeds:
        if feed.source_id not in known:
            raise ValueError(f"{feed.file} cita la fuente {feed.source_id}, que no está registrada")
    files = [f.file for f in feeds]
    if len(set(files)) != len(files):
        raise ValueError("ficheros de horarios repetidos en feeds")
    return sorted(feeds, key=lambda f: (f.retrieved_on, f.file))
