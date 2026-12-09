"""The expected serial numbers of a batch, from a CSV or XLSX file (F-002).

The file needs a header row naming at least a device column and a serial column; a system and
a model column are optional. Header names are matched without case, in English or German.
Serial numbers are kept as written: their format depends on the device.
"""

from __future__ import annotations

import csv
import io
from dataclasses import asdict, dataclass
from typing import Any

from undm.services.errors import ServiceError

MAX_BYTES = 5 * 1024 * 1024
MAX_ROWS = 5000
HEADER_SEARCH = 10  # the header row may follow a title or a few notes

ALIASES: dict[str, tuple[str, ...]] = {
    "system": ("system", "system name", "systemname", "system id", "zone", "zone id"),
    "device": ("device", "device name", "devicename", "name", "hostname", "host",
               "gerät", "geraet", "gerätename", "komponente", "component"),
    "serial": ("serial", "serial number", "serialnumber", "serial no", "serial no.", "s/n",
               "sn", "seriennummer", "serien-nr.", "serien-nr", "seriennr"),
    "model": ("model", "modell", "type", "typ", "product", "produkt"),
}


@dataclass(frozen=True)
class ExpectedRow:
    system: str
    device: str
    serial: str
    model: str = ""

    def as_dict(self) -> dict[str, str]:
        return asdict(self)


def row_from(data: dict[str, Any]) -> ExpectedRow:
    return ExpectedRow(str(data.get("system", "")), str(data.get("device", "")),
                       str(data.get("serial", "")), str(data.get("model", "")))


def _norm(text: object) -> str:
    return " ".join(str(text or "").replace("_", " ").split()).strip().lower()


def _columns(header: list[object]) -> dict[str, int] | None:
    found: dict[str, int] = {}
    for i, cell in enumerate(header):
        name = _norm(cell)
        for key, names in ALIASES.items():
            if key not in found and name in names:
                found[key] = i
    return found if "device" in found and "serial" in found else None


def _rows(table: list[list[object]]) -> list[ExpectedRow]:
    found = next(((i, c) for i, c in ((i, _columns(h)) for i, h in
                                      enumerate(table[:HEADER_SEARCH])) if c is not None), None)
    if found is None:
        raise ServiceError(
            "No header row with a device column and a serial column was found in the first "
            f"{HEADER_SEARCH} rows. Name them, for example, Device and Serial (System and "
            "Model may follow).")
    start, cols = found

    def cell(row: list[object], key: str) -> str:
        i = cols.get(key)
        return " ".join(str(row[i]).split()) if i is not None and i < len(row) and \
            row[i] is not None else ""

    out: list[ExpectedRow] = []
    for row in table[start + 1:]:
        item = ExpectedRow(cell(row, "system"), cell(row, "device"), cell(row, "serial"),
                           cell(row, "model"))
        if not (item.device or item.serial):
            continue  # an empty line
        out.append(item)
        if len(out) > MAX_ROWS:
            raise ServiceError(f"The list has more than {MAX_ROWS} rows; split it.")
    if not out:
        raise ServiceError("The list has a header row but no rows under it.")
    return out


def _csv_table(data: bytes) -> list[list[object]]:
    for encoding in ("utf-8-sig", "cp1252"):
        try:
            text = data.decode(encoding)
            break
        except UnicodeDecodeError:
            continue
    else:  # pragma: no cover - cp1252 decodes almost anything
        raise ServiceError("The CSV file's text could not be read (UTF-8 or Windows-1252).")
    # The separator Excel wrote (";" in German settings, "," in English): the one the first
    # lines use most. A title line above the table has none, so csv.Sniffer is not used.
    head = text.splitlines()[:HEADER_SEARCH + 10]
    delimiter = max(";,\t", key=lambda d: sum(line.count(d) for line in head))
    return [list(r) for r in csv.reader(io.StringIO(text), delimiter=delimiter)]


def _xlsx_table(data: bytes) -> list[list[object]]:
    from openpyxl import load_workbook

    try:
        book = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    except Exception as e:  # noqa: BLE001 - a damaged or foreign file: say so
        raise ServiceError(f"The XLSX file could not be opened ({type(e).__name__}).") from e
    try:
        sheet = book.worksheets[0]
        return [list(r) for r, _ in zip(sheet.iter_rows(values_only=True),
                                         range(MAX_ROWS + HEADER_SEARCH + 1), strict=False)]
    finally:
        book.close()


def parse(filename: str, data: bytes) -> list[ExpectedRow]:
    """The expected rows of an uploaded CSV or XLSX file."""
    if len(data) > MAX_BYTES:
        raise ServiceError("The file is larger than 5 MB; an expected list is much smaller.")
    name = filename.lower()
    if name.endswith(".xlsx") or name.endswith(".xlsm"):
        return _rows(_xlsx_table(data))
    if name.endswith(".csv") or name.endswith(".txt"):
        return _rows(_csv_table(data))
    raise ServiceError("Choose a CSV or XLSX file (an Excel workbook).")
