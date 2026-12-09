"""Serial-number sweep endpoints (F-002), under /api/fieldkit/sweeps."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, File, Request, Response, UploadFile, status
from pydantic import BaseModel, Field

from fieldkit.sweep import expected as exp
from fieldkit.sweep import service as svc
from undm.api.deps import ActorDep, RegistryDep, SessionDep, SettingsDep
from undm.services.policy import Policy

router = APIRouter(prefix="/api/fieldkit/sweeps", tags=["fieldkit: serial-number sweep"])


class ExpectedIn(BaseModel):
    system: str = Field("", max_length=120)
    device: str = Field("", max_length=200)
    serial: str = Field("", max_length=120)
    model: str = Field("", max_length=120)


class SweepIn(BaseModel):
    project_ids: list[str] = Field(min_length=1, max_length=200)
    expected: list[ExpectedIn] = Field(default_factory=list, max_length=exp.MAX_ROWS)
    expected_name: str = Field("", max_length=255)


class TypedIn(BaseModel):
    serial: str = Field("", max_length=svc.MAX_SERIAL + 40)


@router.post("/expected")
async def read_expected(file: Annotated[UploadFile, File()]) -> dict[str, Any]:
    """The rows of an expected list (CSV or XLSX), for the person to check before the sweep.
    Nothing is stored."""
    data = await file.read(exp.MAX_BYTES + 1)
    rows = exp.parse(file.filename or "", data)
    return {"name": file.filename or "", "rows": [r.as_dict() for r in rows]}


@router.post("", status_code=status.HTTP_201_CREATED)
def start(body: SweepIn, request: Request, session: SessionDep, registry: RegistryDep,
          settings: SettingsDep, actor: ActorDep) -> dict[str, Any]:
    sweep = svc.run(session, request.app.state.session_factory, body.project_ids, registry,
                    actor, Policy.from_settings(settings),
                    [exp.ExpectedRow(**e.model_dump()) for e in body.expected],
                    body.expected_name)
    return svc.view(sweep)


@router.get("")
def recent(session: SessionDep) -> list[dict[str, Any]]:
    return svc.recent(session)


@router.get("/{sweep_id}")
def one(sweep_id: str, session: SessionDep) -> dict[str, Any]:
    return svc.view(svc.get(session, sweep_id))


@router.put("/{sweep_id}/rows/{key}/serial")
def type_serial(sweep_id: str, key: str, body: TypedIn, session: SessionDep,
                actor: ActorDep) -> dict[str, Any]:
    return svc.view(svc.type_serial(session, sweep_id, key, body.serial, actor))


@router.get("/{sweep_id}/export.xlsx")
def export(sweep_id: str, session: SessionDep) -> Response:
    sweep = svc.get(session, sweep_id)
    stamp = sweep.created_at.strftime("%Y%m%d-%H%M")
    return Response(svc.export_xlsx(sweep),
                    media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition":
                             f'attachment; filename="fieldkit-serials-{stamp}.xlsx"'})
