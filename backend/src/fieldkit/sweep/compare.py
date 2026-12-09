"""What a sweep found against what was expected (F-002). Pure: no database, no devices.

Each device read (or not) gives one row; each expected entry that matches no device (a
server, or a device not added to FieldKit) gives a row of its own to be checked by hand. A
serial typed by a person counts like one read, and the row says it was typed.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import asdict, dataclass
from typing import Any, Literal

from fieldkit.sweep.expected import ExpectedRow

ReadState = Literal["read", "unreadable", "by_hand"]
Result = Literal["match", "different", "not_listed", "read", "unreadable", "by_hand"]

RESULTS: tuple[Result, ...] = ("different", "unreadable", "by_hand", "not_listed", "match",
                               "read")


@dataclass(frozen=True)
class Observed:
    """One device of a swept system, as the sweep found it."""

    key: str  # "d:<device id>"
    device_id: str
    device: str
    system_id: str
    system: str
    system_code: str  # the system's letter and digits (B007), "" when not set
    role: str
    state: ReadState
    serial: str = ""
    model: str = ""
    version: str = ""
    hostname: str = ""
    via: str = ""
    address: str = ""
    message: str = ""
    read_at: str = ""

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


def observed_from(data: dict[str, Any]) -> Observed:
    return Observed(**{k: data[k] for k in Observed.__dataclass_fields__ if k in data})


def norm(serial: str) -> str:
    """Serials compared without spaces or case (S/N labels and CLIs print them differently)."""
    return "".join(serial.split()).upper()


def _same(a: str, b: str) -> bool:
    return bool(a) and a.strip().lower() == b.strip().lower()


def _pairs(observed: list[Observed], expected: list[ExpectedRow]
           ) -> tuple[dict[str, int], dict[int, str]]:
    """Which expected entry belongs to which device: by device name (or the hostname it
    reported), within the system named in the entry when it names one."""
    paired: dict[str, int] = {}
    notes: dict[int, str] = {}
    for i, e in enumerate(expected):
        if not e.device:
            notes[i] = "No device name in this entry."
            continue
        found = [o for o in observed
                 if (_same(e.device, o.device) or _same(e.device, o.hostname))
                 and (not e.system or _same(e.system, o.system) or _same(e.system, o.system_code))]
        if len(found) > 1:
            notes[i] = (f"Matches {len(found)} devices of the swept systems: add a System column "
                        "to the list.")
        elif found:
            if found[0].key in paired:
                notes[i] = f"Listed twice: {found[0].device} already has an entry above."
            else:
                paired[found[0].key] = i
    return paired, notes


def compare(observed: list[Observed], expected: list[ExpectedRow],
            typed: dict[str, str]) -> list[dict[str, Any]]:
    """One row per device and per expected entry no device matched, in the order swept."""
    paired, notes = _pairs(observed, expected)
    have_list = bool(expected)
    # Where each serial was seen and where it was expected, to name a swapped unit.
    seen_at: dict[str, str] = {}
    for o in observed:
        value = typed.get(o.key) or (o.serial if o.state == "read" else "")
        if value:
            seen_at.setdefault(norm(value), f"{o.system} / {o.device}")
    expected_at = {norm(e.serial): f"{e.system or '—'} / {e.device}"
                   for e in expected if e.serial}

    def judged(value: str, expect: ExpectedRow | None, where: str) -> tuple[Result, str]:
        if expect is None:
            if not have_list:
                return "read", ""
            elsewhere = expected_at.get(norm(value))
            return "not_listed", (f"Its serial is expected at {elsewhere}." if elsewhere
                                  else "Not in the expected list.")
        if not expect.serial:
            return "different", "The expected list has no serial for it."
        if norm(value) == norm(expect.serial):
            return "match", ""
        hints = []
        elsewhere = expected_at.get(norm(value))
        if elsewhere and elsewhere != where:
            hints.append(f"its serial is expected at {elsewhere}")
        found = seen_at.get(norm(expect.serial))
        if found:
            hints.append(f"the expected serial was found on {found}")
        note = "Swapped? " + "; ".join(hints) + "." if hints else "Not the expected serial."
        return "different", note[0].upper() + note[1:]

    rows: list[dict[str, Any]] = []
    for o in observed:
        i = paired.get(o.key)
        expect = expected[i] if i is not None else None
        value = typed.get(o.key, "")
        how = "typed" if value else ""
        if not value and o.state == "read" and o.serial:
            value, how = o.serial, "read"
        if value:
            result, note = judged(value, expect,
                                  f"{expect.system or '—'} / {expect.device}" if expect else "")
        elif o.state == "read":
            result, note = "unreadable", "It answered but reported no serial number."
        else:
            result, note = o.state, o.message
        rows.append({
            "key": o.key, "device_id": o.device_id, "system": o.system, "device": o.device,
            "role": o.role, "model": o.model or (expect.model if expect else ""),
            "version": o.version, "serial": value, "how": how, "via": o.via,
            "address": o.address, "read_at": o.read_at,
            "expected_serial": expect.serial if expect else "",
            "expected_model": expect.model if expect else "",
            "result": result, "note": note, "message": o.message if how != "read" else "",
        })
    for i, e in enumerate(expected):
        if i in paired.values():
            continue
        key = f"e:{i}"
        value = typed.get(key, "")
        if value:
            result, note = judged(value, e, f"{e.system or '—'} / {e.device}")
        else:
            result = "by_hand"
            note = notes.get(i) or ("Not a device of the swept systems (a server?): check it by "
                                    "hand and type its serial.")
        rows.append({
            "key": key, "device_id": None, "system": e.system, "device": e.device, "role": "",
            "model": e.model, "version": "", "serial": value, "how": "typed" if value else "",
            "via": "", "address": "", "read_at": "", "expected_serial": e.serial,
            "expected_model": e.model, "result": result, "note": note, "message": "",
        })
    return rows


def summary(rows: list[dict[str, Any]]) -> dict[str, int]:
    counts = Counter(r["result"] for r in rows)
    return {r: counts.get(r, 0) for r in RESULTS} | {"total": len(rows)}
