"""Exporta la red y los servicios a JSON estático para el visor cuando no hay API.

El visor arranca con ``index.json`` (el índice ligero de toda la red) y pide ``lines/<id>.json``
al abrir cada línea, que trae también sus pasos por tramo. ``alternatives.json`` (trenes por
tramo y si la red cargada les ofrece otro camino) va aparte y tampoco se pide al arrancar. La red entera en una sola respuesta
solo la da la API (``GET /api/network``).
"""

from __future__ import annotations

import datetime as dt
import json
import shutil
from itertools import batched
from pathlib import Path
from typing import Any

import asyncpg
import logfire

from oniel.domain.availability import availability, node_operators, segment_operators
from oniel.domain.schemas import (
    PROJECT_COLUMNS,
    NodeOut,
    NodeServicesOut,
    SegmentServicesOut,
    ServiceHistoryOut,
)
from oniel.repo import cache, datasets_repo, network_repo, services_repo
from oniel.sim.service import public_passes


def safe_name(identifier: str) -> str:
    """Nombre de fichero sin dos puntos: Vite y algunos CDN no sirven rutas con ':'."""
    return identifier.replace(":", "--")


def _write(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, default=str), encoding="utf-8")


def _compact_annotations(notes: list[dict[str, Any]], features: list[dict[str, Any]]) -> None:
    """Los tramos se citan por su posición en el mismo fichero, sin repetir el identificador.

    Solo se modifica la copia JSON. La API y
    las fichas de línea mantienen sus objetos. El visor lee los dos formatos.
    """
    positions = {feature["id"]: i for i, feature in enumerate(features)}
    if len(positions) != len(features):
        raise ValueError("Tramos repetidos en el índice de la red")
    sources: dict[str, dict[str, Any]] = {}
    for note in notes:
        note["segment_ids"] = [positions[segment] for segment in note["segment_ids"]]
        if note["kind"] == "interrupcion":
            # Una obra puede afectar a varias líneas. Solo la primera mención de
            # cada fuente lleva la ficha entera, siempre dentro del mismo índice.
            for i, source in enumerate(note["sources"]):
                key = source["id"]
                if key not in sources:
                    sources[key] = source
                elif sources[key] == source:
                    note["sources"][i] = key
                else:
                    raise ValueError(f"Datos distintos para la fuente {key}")
            # El visor y AnnotationOut reponen los campos opcionales a null.
            # Conservar los valores falsos, los ceros y las listas vacías.
            for key in [k for k, value in note.items() if value is None]:
                del note[key]
        if note["kind"] != "proyecto":
            continue
        for name, columns in PROJECT_COLUMNS:
            # Un campo nuevo nunca puede desaparecer al cambiar el esquema.
            note[name] = [
                [row[key] for key in columns] if row.keys() == set(columns) else row
                for row in note[name]
            ]


async def export_snapshot(
    conn: asyncpg.Connection, out_dir: Path, date: dt.date | None = None
) -> dict[str, Any]:
    """Exporta la instantánea estática dentro de un tramo propio, con sus recuentos."""
    with logfire.span("export snapshot") as span, cache.isolated_reads():
        result = await _export_snapshot(conn, out_dir, date)
        span.set_attributes(
            {
                "date": result["date"],
                "lines": len(result["lines"]),
                "segments": result["segments"],
                "nodes": result["nodes"],
                "annotations": result["annotations"],
                "datasets": len(result["datasets"]),
            }
        )
        return result


async def _export_snapshot(
    conn: asyncpg.Connection, out_dir: Path, date: dt.date | None = None
) -> dict[str, Any]:
    network = await network_repo.fetch_network(conn)
    coverage = await network_repo.fetch_coverage(conn)
    day = date or coverage.reference_date or dt.date.today()
    _write(out_dir / "coverage.json", coverage.model_dump(mode="json"))
    index = await network_repo.fetch_index(conn)
    # El visor estático ya lee annotations. La API mantiene el alias interruptions
    # para las versiones antiguas, sin repetir todo el detalle al descargar el índice.
    contents = index.model_dump(mode="json", exclude={"interruptions"})
    _compact_annotations(contents["annotations"], contents["segment_features"]["features"])
    _write(out_dir / "index.json", contents)
    # Un fichero por línea; la carpeta se rehace entera para que no queden líneas retiradas.
    lines_dir = out_dir / "lines"
    if lines_dir.exists():
        shutil.rmtree(lines_dir)
    for line in network.lines:
        detail = await network_repo.fetch_line_detail(conn, line.id, day)
        assert detail is not None
        _write(lines_dir / f"{safe_name(line.id)}.json", detail.model_dump(mode="json"))
    # Trenes por tramo y alternativa en la red cargada: un fichero propio, que el visor solo pide
    # al abrir la ficha de un tramo o el panel de cobertura.
    alternatives = await network_repo.fetch_segment_alternatives(conn, day)
    _write(out_dir / "alternatives.json", alternatives.model_dump(mode="json"))
    # Histórico compacto, con cada conjunto de datos en su propio día de referencia: los pasos por
    # tramo de cada conjunto (los lee el resumen del refresco de horarios) y, por tramo y por nodo,
    # los trenes de cada conjunto, que es lo que la ficha compara y lo mismo que responde la API
    # en `/history`. La carpeta se rehace entera para que no queden conjuntos retirados.
    history_dir = out_dir / "historico"
    if history_dir.exists():
        shutil.rmtree(history_dir)
    datasets = await datasets_repo.fetch_datasets(conn)
    refs = await datasets_repo.reference_dates(conn)
    segments_history = await services_repo.segment_histories(
        conn, [s.id for s in network.segments], refs
    )
    for segment in network.segments:
        history = ServiceHistoryOut(id=segment.id, points=segments_history[segment.id])
        _write(
            history_dir / "segments" / f"{safe_name(segment.id)}.json",
            history.model_dump(mode="json"),
        )
    # La API de nodos toma la primera pertenencia en el orden de las líneas de la red.
    nodes_by_id: dict[str, NodeOut] = {}
    memberships: dict[str, set[str]] = {}
    for node in network.nodes:
        nodes_by_id.setdefault(node.id, node)
        memberships.setdefault(node.id, set()).add(node.line_id)
    nodes_history = await services_repo.node_histories(conn, list(nodes_by_id), refs)
    for node_id in nodes_by_id:
        history = ServiceHistoryOut(id=node_id, points=nodes_history[node_id])
        _write(history_dir / "nodes" / f"{node_id}.json", history.model_dump(mode="json"))
    for dataset in datasets:
        ref = refs.get(dataset.id)
        if ref is None:
            continue
        _write(
            history_dir / safe_name(dataset.id) / "segment-counts.json",
            {
                "dataset": dataset.model_dump(mode="json"),
                "date": ref.isoformat(),
                "counts": await services_repo.daily_counts(conn, ref, dataset.id),
            },
        )
    # Acotar los pasos residentes en memoria y conservar el orden de las fichas de la API.
    for group in batched(network.segments, 32, strict=False):
        batch_passes = await services_repo.passes_on_segments(conn, [s.id for s in group], day)
        for segment in group:
            passes, kinds = public_passes(segment, batch_passes[segment.id])
            payload = SegmentServicesOut(
                segment=segment,
                date=day,
                passes=passes,
                counts=kinds,
                **availability(datasets, day, location=segment.id).warnings(
                    segment_operators(network.lines, segment.line_id, segment.id)
                ),
                interruptions=[
                    i
                    for i in network.interruptions
                    if segment.id in i.segment_ids and i.active_on(day)
                ],
            )
            _write(
                out_dir / "segments" / f"{safe_name(segment.id)}.json",
                payload.model_dump(mode="json"),
            )
    # Consultar juntas las estaciones sin retener todos los destinos de la red.
    for batch in batched(nodes_by_id.values(), 32, strict=False):
        ids = [n.id for n in batch]
        calls = await services_repo.calls_at_nodes(conn, ids, day)
        destinations = await services_repo.destinations_from_nodes(conn, ids, day)
        for node in batch:
            _write(
                out_dir / "nodes" / f"{node.id}.json",
                NodeServicesOut(
                    node=node,
                    date=day,
                    calls=calls[node.id],
                    destinations=destinations[node.id],
                    **availability(datasets, day, location=node.id).warnings(
                        node_operators(network.lines, memberships[node.id])
                    ),
                ).model_dump(mode="json"),
            )
    # Retira las fichas antiguas después de escribir las nuevas, por ejemplo al dividir un tramo.
    for carpeta, vigentes in (
        ("segments", {safe_name(s.id) for s in network.segments}),
        ("nodes", set(nodes_by_id)),
    ):
        for ficha in (out_dir / carpeta).glob("*.json"):
            if ficha.stem not in vigentes:
                ficha.unlink()
    return {
        "out_dir": str(out_dir),
        "date": day.isoformat(),
        "lines": [line.id for line in network.lines],
        "segments": len(network.segments),
        "nodes": len(network.nodes),
        "annotations": len(network.annotations),
        "interruptions": len(network.interruptions),
        "datasets": [d.id for d in datasets],
    }
