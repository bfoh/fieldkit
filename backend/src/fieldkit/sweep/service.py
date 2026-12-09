"""The serial-number sweep (F-002): every device of one system or a batch read in one pass.

Each device is read with UNDM's own read-only operation (``run_read_only_operation``,
GET_FACTS): the same drivers, the same login, the same rules for production devices and the
same audit entry as "Read information" on its device page. Nothing is changed on a device.
Up to 8 devices are read at a time, each in its own database session.

A device UNDM cannot read over the network (console cable only, staged by hand, no driver) and
an expected entry that matches no device (a server) are left to a person, who types the serial.
"""

from __future__ import annotations

import io
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from fieldkit.db import SweepRun, require_tables
from fieldkit.sweep.compare import Observed, compare, observed_from, summary
from fieldkit.sweep.expected import ExpectedRow, row_from
from undm.db.models import Device, Project
from undm.domain.operations import DeviceOperation
from undm.drivers.base import Capability
from undm.drivers.registry import DriverRegistry
from undm.services import audit, reach
from undm.services import devices as devsvc
from undm.services.errors import NotFoundError, ServiceError
from undm.services.policy import Policy

MAX_PARALLEL = 8
MAX_SERIAL = 120

RESULT_WORDS = {
    "match": "Matches", "different": "Different", "not_listed": "Not in the list",
    "read": "Read", "unreadable": "Not read", "by_hand": "Check by hand",
}
NO_DRIVER = "UNDM has no driver for its model: read its serial on its label and type it."
BY_HAND_GUIDED = "It is staged by hand in its own portal: read its serial there and type it."
CONSOLE_ONLY = ("It is reached over its console cable only: read it from its device page "
                "(Read information) or type its serial.")


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def _observed(device: Device, project: Project, state: str, **kw: Any) -> Observed:
    return Observed(key=f"d:{device.id}", device_id=device.id, device=device.name,
                    system_id=project.id, system=project.name,
                    system_code=project.system_id or "", role=device.role,
                    state=state,  # type: ignore[arg-type]
                    **kw)


def by_hand_reason(device: Device, registry: DriverRegistry) -> str | None:
    """Why UNDM leaves this device to a person, or None when it tries to read it."""
    if device.driver_id not in registry:
        return NO_DRIVER
    if Capability.GUIDED_STAGING in registry.get(device.driver_id).info.capabilities:
        return BY_HAND_GUIDED
    if not [r for r in reach.paths(device, registry) if not r.console]:
        return CONSOLE_ONLY
    return None


def read_device(factory: sessionmaker[Session], device_id: str, registry: DriverRegistry,
                actor: str, policy: Policy | None) -> Observed:
    """Read one device in a session of its own (for the sweep's threads)."""
    with factory() as session:
        device = session.get(Device, device_id)
        if device is None:  # deleted while the sweep ran
            raise NotFoundError("The device was deleted during the sweep.")
        project = device.project
        reason = by_hand_reason(device, registry)
        if reason:
            return _observed(device, project, "by_hand", model=device.model, message=reason)
        try:
            out = devsvc.run_read_only_operation(session, device, DeviceOperation.GET_FACTS,
                                                 registry, actor, policy)
            session.commit()
        except ServiceError as e:
            session.rollback()
            return _observed(device, project, "unreadable", model=device.model,
                             message=e.message, read_at=_now())
        except Exception as e:  # noqa: BLE001 - one device's failure must not end the sweep
            session.rollback()
            return _observed(device, project, "unreadable", model=device.model,
                             message=f"Reading it failed ({type(e).__name__}): {e}",
                             read_at=_now())
        facts = out.get("data") or None
        where = {"via": str(out.get("via") or ""), "address": str(out.get("address") or ""),
                 "read_at": _now()}
        if not facts:
            return _observed(device, project, "unreadable", model=device.model,
                             message=str(out.get("message") or "It did not answer."), **where)
        return _observed(device, project, "read",
                         serial=str(facts.get("serial_number") or ""),
                         model=str(facts.get("model") or device.model),
                         version=str(facts.get("os_version") or ""),
                         hostname=str(facts.get("hostname") or ""), **where)


def run(session: Session, factory: sessionmaker[Session], project_ids: list[str],
        registry: DriverRegistry, actor: str, policy: Policy | None,
        expected: list[ExpectedRow], expected_name: str = "") -> SweepRun:
    """Read every device of the chosen systems and keep what was found with the list."""
    require_tables(session)
    if not project_ids:
        raise ServiceError("Choose at least one system to sweep.")
    projects: list[Project] = []
    for pid in dict.fromkeys(project_ids):
        p = session.get(Project, pid)
        if p is None:
            raise NotFoundError("A chosen system no longer exists; reload the page.")
        projects.append(p)
    devices = [(p, d.id) for p in projects for d in sorted(p.devices, key=lambda d: d.name)]

    def one(item: tuple[Project, str]) -> dict[str, Any]:
        project, device_id = item
        try:
            return read_device(factory, device_id, registry, actor, policy).as_dict()
        except NotFoundError as e:
            return {"key": f"d:{device_id}", "device_id": device_id, "device": "(deleted)",
                    "system_id": project.id, "system": project.name, "system_code": "",
                    "role": "", "state": "unreadable", "message": e.message}

    with ThreadPoolExecutor(max_workers=MAX_PARALLEL) as pool:
        observed = list(pool.map(one, devices))
    sweep = SweepRun(created_by=actor,
                     systems=[{"id": p.id, "name": p.name} for p in projects],
                     observed=observed, expected=[e.as_dict() for e in expected],
                     expected_name=expected_name[:255], typed={})
    session.add(sweep)
    session.flush()
    counts = summary(rows_of(sweep))
    audit.record(session, actor, "fieldkit.sweep", "fieldkit_sweep", sweep.id, details={
        "systems": [p.name for p in projects], "devices": len(observed),
        "expected_rows": len(expected), "expected_list": expected_name or None, **counts})
    return sweep


def rows_of(sweep: SweepRun) -> list[dict[str, Any]]:
    return compare([observed_from(o) for o in sweep.observed],
                   [row_from(e) for e in sweep.expected], dict(sweep.typed or {}))


def view(sweep: SweepRun) -> dict[str, Any]:
    rows = rows_of(sweep)
    return {"id": sweep.id, "created_at": sweep.created_at, "created_by": sweep.created_by,
            "systems": sweep.systems, "expected_name": sweep.expected_name,
            "expected_rows": len(sweep.expected), "rows": rows, "summary": summary(rows)}


def get(session: Session, sweep_id: str) -> SweepRun:
    require_tables(session)
    sweep = session.get(SweepRun, sweep_id)
    if sweep is None:
        raise NotFoundError("Sweep not found")
    return sweep


def recent(session: Session, limit: int = 50) -> list[dict[str, Any]]:
    require_tables(session)
    runs = session.scalars(select(SweepRun).order_by(SweepRun.created_at.desc())
                           .limit(limit)).all()
    return [{"id": s.id, "created_at": s.created_at, "created_by": s.created_by,
             "systems": s.systems, "expected_name": s.expected_name,
             "summary": summary(rows_of(s))} for s in runs]


def type_serial(session: Session, sweep_id: str, key: str, serial: str, actor: str) -> SweepRun:
    """A person's own reading of a serial (from its label, its portal or its console); an
    empty value takes it back."""
    sweep = get(session, sweep_id)
    keys = {r["key"] for r in rows_of(sweep)}
    if key not in keys:
        raise NotFoundError("That row is not part of this sweep.")
    value = " ".join(serial.split())
    if len(value) > MAX_SERIAL:
        raise ServiceError(f"A serial number has at most {MAX_SERIAL} characters.")
    typed = dict(sweep.typed or {})
    if value:
        typed[key] = value
    else:
        typed.pop(key, None)
    sweep.typed = typed
    target_type, target_id = ("device", key[2:]) if key.startswith("d:") else \
        ("fieldkit_sweep", sweep.id)
    audit.record(session, actor, "fieldkit.sweep.serial_typed" if value
                 else "fieldkit.sweep.serial_cleared", target_type, target_id,
                 details={"sweep": sweep.id, "row": key, "serial": value or None})
    return sweep


def export_xlsx(sweep: SweepRun) -> bytes:
    """The sweep as a workbook: what was found, what was expected, the result per row."""
    from openpyxl import Workbook
    from openpyxl.styles import Font

    rows = rows_of(sweep)
    book = Workbook()
    sheet = book.active
    assert sheet is not None
    sheet.title = "Serial numbers"
    bold = Font(bold=True)
    when = sweep.created_at.astimezone(UTC).strftime("%Y-%m-%d %H:%M UTC")
    sheet.append(["FieldKit serial-number sweep"])
    sheet["A1"].font = Font(bold=True, size=13)
    sheet.append(["Systems", ", ".join(s["name"] for s in sweep.systems)])
    sheet.append(["Swept", f"{when} by {sweep.created_by}"])
    sheet.append(["Expected list", sweep.expected_name or "none"])
    sheet.append([])
    header = ["System", "Device", "Role", "Model", "Serial number", "How", "Expected serial",
              "Result", "Note", "Software version", "Reached at", "Read at"]
    sheet.append(header)
    for cell in sheet[sheet.max_row]:
        cell.font = bold
    for r in rows:
        sheet.append([r["system"], r["device"], r["role"], r["model"], r["serial"],
                      {"read": "read", "typed": "typed by hand"}.get(r["how"], ""),
                      r["expected_serial"], RESULT_WORDS[r["result"]],
                      r["note"] or r["message"], r["version"],
                      f"{r['via']} {r['address']}".strip(), r["read_at"]])
    for col, width in zip("ABCDEFGHIJKL", (18, 22, 16, 18, 22, 14, 22, 16, 60, 18, 24, 22),
                          strict=True):
        sheet.column_dimensions[col].width = width
    sheet.freeze_panes = "A7"
    totals = book.create_sheet("Summary")
    totals.append(["Result", "Rows"])
    for cell in totals[1]:
        cell.font = bold
    for key, count in summary(rows).items():
        if key != "total":
            totals.append([RESULT_WORDS[key], count])
    totals.append(["Total", summary(rows)["total"]])
    totals.column_dimensions["A"].width = 18
    out = io.BytesIO()
    book.save(out)
    return out.getvalue()
