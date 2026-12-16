from __future__ import annotations

import datetime as dt
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query
from pydantic import StringConstraints

from oniel.api.deps import ConnectionDep
from oniel.domain.schemas import ServiceDetail
from oniel.repo import services_repo

router = APIRouter(prefix="/services", tags=["servicios"])


ServiceId = Annotated[str, StringConstraints(min_length=1, max_length=256)]


@router.get("")
async def get_services(
    conn: ConnectionDep,
    date: Annotated[dt.date, Query(description="Día del horario comercial que se consulta")],
    ids: Annotated[list[ServiceId], Query(min_length=1, max_length=20)],
) -> list[ServiceDetail | None]:
    """En el orden solicitado, una ficha por viaje o null si no figura ese día."""
    found = await services_repo.fetch_services(conn, ids, date)
    by_id = {
        key: ServiceDetail(**service.model_dump(), stops=stops)
        for key, (service, stops) in found.items()
    }
    return [by_id.get(key) for key in ids]


@router.get("/{service_id}")
async def get_service(
    service_id: str,
    conn: ConnectionDep,
    date: Annotated[
        dt.date | None, Query(description="Día del horario comercial que se consulta")
    ] = None,
) -> ServiceDetail:
    found = await services_repo.fetch_service(conn, service_id, date)
    if found is None:
        raise HTTPException(404, f"No hay ningún servicio con id {service_id}")
    service, stops = found
    return ServiceDetail(**service.model_dump(), stops=stops)
