from __future__ import annotations

from fastapi import APIRouter, HTTPException

from oniel.api.deps import ConnectionDep
from oniel.api.routers.segments import DateQuery, resolve_date
from oniel.domain.availability import missing_ids, node_operators, unavailable
from oniel.domain.schemas import NodeOut, NodeServicesOut, ServiceHistoryOut
from oniel.repo import datasets_repo, network_repo, services_repo

router = APIRouter(prefix="/nodes", tags=["nodos"])


@router.get("/{node_id}")
async def get_node(node_id: str, conn: ConnectionDep) -> NodeOut:
    node = await network_repo.fetch_node(conn, node_id)
    if node is None:
        raise HTTPException(404, f"No hay ningún nodo con id {node_id}")
    return node


@router.get("/{node_id}/services")
async def get_node_services(
    node_id: str, conn: ConnectionDep, date: DateQuery = None
) -> NodeServicesOut:
    node = await network_repo.fetch_node(conn, node_id)
    if node is None:
        raise HTTPException(404, f"No hay ningún nodo con id {node_id}")
    day = await resolve_date(conn, date)
    return NodeServicesOut(
        node=node,
        date=day,
        calls=await services_repo.calls_at_node(conn, node_id, day),
        missing_operator_ids=missing_ids(
            unavailable(await datasets_repo.fetch_datasets(conn), day),
            node_operators(
                await network_repo.fetch_lines(conn),
                (n.line_id for n in await network_repo.fetch_nodes(conn) if n.id == node_id),
            ),
        ),
        destinations=await services_repo.destinations_from_node(conn, node_id, day),
    )


@router.get("/{node_id}/history")
async def get_node_history(node_id: str, conn: ConnectionDep) -> ServiceHistoryOut:
    """Trenes que paran en el nodo según cada fichero de horarios, en el día de referencia de cada uno."""
    if await network_repo.fetch_node(conn, node_id) is None:
        raise HTTPException(404, f"No hay ningún nodo con id {node_id}")
    return ServiceHistoryOut(id=node_id, points=await services_repo.node_history(conn, node_id))
