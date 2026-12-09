"""FieldKit serial-number sweep (F-002): the expected list, the comparison, the API, the export
and FieldKit's own migrations."""

import csv
import io
from pathlib import Path

import keyring
import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.migration import MigrationContext
from api_helpers import make_client
from memory_keyring import MemoryKeyring
from openpyxl import Workbook, load_workbook
from sqlalchemy import create_engine, inspect

from fieldkit.db import FieldKitBase
from fieldkit.sweep import expected as exp
from fieldkit.sweep.compare import Observed, compare, summary
from undm.db.schema_check import database_problem
from undm.services.errors import ServiceError

BACKEND = Path(__file__).resolve().parents[1]

SWITCH = {"manufacturer": "Aruba", "category": "switch", "driver_id": "mock.aruba.aoscx",
          "model": "6300M", "os_family": "AOS-CX"}


# -- the expected list -----------------------------------------------------------------------

def test_csv_with_german_headers_a_title_and_semicolons():
    text = ("Seriennummern Charge 7\n\nSystem;Gerät;Seriennummer;Modell\n"
            "B007;lte-sw;SG12 AB34;2930F\n;;;\nB008;bfw;FG101F000001;FortiGate 101F\n")
    rows = exp.parse("charge7.csv", text.encode("utf-8-sig"))
    assert rows == [exp.ExpectedRow("B007", "lte-sw", "SG12 AB34", "2930F"),
                    exp.ExpectedRow("B008", "bfw", "FG101F000001", "FortiGate 101F")]


def test_xlsx_first_sheet():
    book = Workbook()
    sheet = book.active
    sheet.append(["Device", "Serial number"])
    sheet.append(["server-1", "CZ1234567"])
    sheet.append(["server-2", 4711])  # a number in a cell is still a serial
    data = io.BytesIO()
    book.save(data)
    rows = exp.parse("batch.xlsx", data.getvalue())
    assert [(r.device, r.serial, r.system) for r in rows] == [
        ("server-1", "CZ1234567", ""), ("server-2", "4711", "")]


@pytest.mark.parametrize(("name", "data", "words"), [
    ("list.csv", b"name;model\nsw;x\n", "No header row"),
    ("list.csv", b"device,serial\n", "no rows under it"),
    ("list.pdf", b"%PDF", "CSV or XLSX"),
    ("list.xlsx", b"not a workbook", "could not be opened"),
])
def test_lists_that_cannot_be_read_say_why(name, data, words):
    with pytest.raises(ServiceError, match=words):
        exp.parse(name, data)


# -- the comparison --------------------------------------------------------------------------

def obs(key, device, system="Sys A", serial="", state="read", **kw):
    return Observed(key=key, device_id=key[2:], device=device, system_id=system,
                    system=system, system_code=kw.pop("code", ""), role="", state=state,
                    serial=serial, **kw)


def test_match_swap_not_listed_and_by_hand():
    observed = [obs("d:1", "sw-a", serial="AAA111"), obs("d:2", "sw-b", serial="bbb 222"),
                obs("d:3", "sw-c", serial="CCC333"),
                obs("d:4", "modem", state="by_hand", message="console only")]
    expected = [exp.ExpectedRow("Sys A", "sw-a", "BBB222"),  # sw-a carries sw-b's unit…
                exp.ExpectedRow("Sys A", "sw-b", "BBB222 "),
                exp.ExpectedRow("", "SW-C", "ccc333"),  # names without case, no system
                exp.ExpectedRow("Sys A", "server-1", "S1")]
    rows = {r["key"]: r for r in compare(observed, expected, {})}
    assert rows["d:1"]["result"] == "different"
    assert "expected at Sys A / sw-b" not in rows["d:1"]["note"]
    assert "expected serial was found on Sys A / sw-b" in rows["d:1"]["note"]
    assert rows["d:2"]["result"] == "match"  # spaces and case do not count
    assert rows["d:3"]["result"] == "match"
    assert rows["d:4"]["result"] == "by_hand" and rows["d:4"]["note"] == "console only"
    assert rows["e:3"]["result"] == "by_hand" and "server" in rows["e:3"]["note"]
    assert summary(list(rows.values()))["total"] == 5


def test_a_unit_from_another_device_names_where_it_was_expected():
    observed = [obs("d:1", "sw-a", serial="X2"), obs("d:2", "sw-b", serial="X1")]
    expected = [exp.ExpectedRow("Sys A", "sw-a", "X1"), exp.ExpectedRow("Sys A", "sw-b", "X2")]
    rows = {r["key"]: r for r in compare(observed, expected, {})}
    assert rows["d:1"]["note"] == ("Swapped? its serial is expected at Sys A / sw-b; the "
                                   "expected serial was found on Sys A / sw-b.")


def test_typed_serials_count_and_say_so():
    observed = [obs("d:1", "modem", state="by_hand", message="console only")]
    expected = [exp.ExpectedRow("Sys A", "modem", "NS123"), exp.ExpectedRow("", "srv", "S9")]
    rows = {r["key"]: r for r in compare(observed, expected, {"d:1": "ns123", "e:1": "S8"})}
    assert (rows["d:1"]["result"], rows["d:1"]["how"]) == ("match", "typed")
    assert (rows["e:1"]["result"], rows["e:1"]["serial"]) == ("different", "S8")


def test_without_a_list_rows_are_read_and_a_name_in_two_systems_is_ambiguous():
    observed = [obs("d:1", "lte-sw", "Sys A", "A1"), obs("d:2", "lte-sw", "Sys B", "B1",
                                                         code="B008")]
    assert {r["result"] for r in compare(observed, [], {})} == {"read"}
    rows = compare(observed, [exp.ExpectedRow("", "lte-sw", "A1"),
                              exp.ExpectedRow("b008", "lte-sw", "B1")], {})
    by_key = {r["key"]: r for r in rows}
    assert by_key["d:2"]["result"] == "match"  # matched by the system's letter and digits
    assert by_key["d:1"]["result"] == "not_listed"
    assert "add a System column" in by_key["e:0"]["note"]


# -- the API ---------------------------------------------------------------------------------

@pytest.fixture
def ctx(tmp_path):
    previous = keyring.get_keyring()
    keyring.set_keyring(MemoryKeyring())
    # A file database: the sweep reads devices in threads, each with its own session.
    client, factory = make_client(database_url=f"sqlite:///{tmp_path}/fk.db",
                                  data_dir=str(tmp_path))
    FieldKitBase.metadata.create_all(factory.kw["bind"])
    with client:
        yield client, factory
    keyring.set_keyring(previous)


def system(client, name, **devices):
    pid = client.post("/api/projects", json={"name": name}).json()["id"]
    ids = {}
    for dev_name, body in devices.items():
        r = client.post(f"/api/projects/{pid}/devices", json={"name": dev_name, **body})
        assert r.status_code == 201, r.text
        ids[dev_name] = r.json()["id"]
    return pid, ids


def bbu():
    return {"manufacturer": "Nokia", "category": "other", "model": "FSMF",
            "driver_id": "guided.nokia.flexi", "environment": "lab",
            "management_address": "192.0.2.129", "management_protocol": "https_api",
            "management_port": 443}


def test_sweep_two_systems_against_a_list_type_a_serial_and_export(ctx):
    client, _ = ctx
    a, a_ids = system(client, "Sys A", **{"sw-1": {**SWITCH, "management_address": "10.255.1.1"},
                                          "sw-2": {**SWITCH, "management_address": "10.255.1.2"},
                                          "bbu": bbu()})
    b, _ = system(client, "Sys B", **{"sw-1": {**SWITCH, "management_address": "10.255.2.1"}})

    # Without a list: every simulated switch is read, the BBU is left to a person.
    first = client.post("/api/fieldkit/sweeps", json={"project_ids": [a, b]})
    assert first.status_code == 201, first.text
    rows = {(r["system"], r["device"]): r for r in first.json()["rows"]}
    assert {k: r["result"] for k, r in rows.items()} == {
        ("Sys A", "bbu"): "by_hand", ("Sys A", "sw-1"): "read", ("Sys A", "sw-2"): "read",
        ("Sys B", "sw-1"): "read"}
    serial = {k: r["serial"] for k, r in rows.items()}
    assert serial[("Sys A", "sw-1")].startswith("SIM-")
    # Read like "Read information": its facts are kept on the device too.
    facts = client.get(f"/api/devices/{a_ids['sw-1']}").json()["observed_facts"]
    assert facts["serial_number"] == serial[("Sys A", "sw-1")]

    # The list: Sys A's switches swapped, Sys B's as expected, a server, the BBU.
    text = io.StringIO()
    w = csv.writer(text, delimiter=";")
    w.writerows([["System", "Device", "Serial"],
                 ["Sys A", "sw-1", serial[("Sys A", "sw-2")]],
                 ["Sys A", "sw-2", serial[("Sys A", "sw-1")]],
                 ["Sys B", "sw-1", serial[("Sys B", "sw-1")]],
                 ["Sys A", "bbu", "FSMF-0001"],
                 ["Sys A", "server-1", "CZ0001"]])
    listed = client.post("/api/fieldkit/sweeps/expected",
                         files={"file": ("batch.csv", text.getvalue().encode(), "text/csv")})
    assert listed.status_code == 200, listed.text
    assert listed.json()["name"] == "batch.csv" and len(listed.json()["rows"]) == 5

    r = client.post("/api/fieldkit/sweeps", json={
        "project_ids": [a, b], "expected": listed.json()["rows"], "expected_name": "batch.csv"})
    sweep = r.json()
    rows = {(x["system"], x["device"]): x for x in sweep["rows"]}
    assert rows[("Sys A", "sw-1")]["result"] == "different"
    assert "Swapped?" in rows[("Sys A", "sw-1")]["note"]
    assert rows[("Sys B", "sw-1")]["result"] == "match"
    assert rows[("Sys A", "bbu")]["result"] == "by_hand"
    assert rows[("Sys A", "server-1")]["result"] == "by_hand"
    assert sweep["summary"] == {"different": 2, "unreadable": 0, "by_hand": 2, "not_listed": 0,
                                "match": 1, "read": 0, "total": 5}

    # A person types the BBU's and the server's serials.
    bbu_key = rows[("Sys A", "bbu")]["key"]
    after = client.put(f"/api/fieldkit/sweeps/{sweep['id']}/rows/{bbu_key}/serial",
                       json={"serial": " fsmf-0001 "}).json()
    server_key = rows[("Sys A", "server-1")]["key"]
    after = client.put(f"/api/fieldkit/sweeps/{sweep['id']}/rows/{server_key}/serial",
                       json={"serial": "CZ0002"}).json()
    rows = {(x["system"], x["device"]): x for x in after["rows"]}
    assert (rows[("Sys A", "bbu")]["result"], rows[("Sys A", "bbu")]["how"]) == ("match", "typed")
    assert rows[("Sys A", "server-1")]["result"] == "different"
    assert client.put(f"/api/fieldkit/sweeps/{sweep['id']}/rows/e:99/serial",
                      json={"serial": "x"}).status_code == 404

    # Kept, listed and exported.
    assert client.get(f"/api/fieldkit/sweeps/{sweep['id']}").json()["rows"] == after["rows"]
    recent = client.get("/api/fieldkit/sweeps").json()
    assert [s["id"] for s in recent][0] == sweep["id"] and len(recent) == 2
    x = client.get(f"/api/fieldkit/sweeps/{sweep['id']}/export.xlsx")
    assert x.status_code == 200
    assert 'filename="fieldkit-serials-' in x.headers["content-disposition"]
    book = load_workbook(io.BytesIO(x.content))
    table = list(book["Serial numbers"].iter_rows(values_only=True))
    assert table[0][0] == "FieldKit serial-number sweep"
    assert table[5][:2] == ("System", "Device")
    by_device = {(row[0], row[1]): row for row in table[6:]}
    assert by_device[("Sys A", "bbu")][5] == "typed by hand"
    assert by_device[("Sys A", "bbu")][7] == "Matches"
    assert by_device[("Sys A", "sw-1")][7] == "Different"
    totals = dict(book["Summary"].iter_rows(min_row=2, values_only=True))
    assert totals["Total"] == 5 and totals["Check by hand"] == 0

    # Audited, like every action.
    actions = [e["action"] for e in client.get("/api/audit?limit=200").json()]
    assert actions.count("fieldkit.sweep") == 2
    assert "fieldkit.sweep.serial_typed" in actions
    assert "device.get_facts" in actions


def test_sweep_needs_a_system_and_says_so(ctx):
    client, _ = ctx
    assert client.post("/api/fieldkit/sweeps", json={"project_ids": []}).status_code == 422
    r = client.post("/api/fieldkit/sweeps", json={"project_ids": ["nope"]})
    assert r.status_code == 404 and "no longer exists" in r.json()["error"]
    assert client.get("/api/fieldkit/sweeps/nope").status_code == 404


def test_without_fieldkit_tables_the_message_names_the_command(tmp_path):
    client, _ = make_client(data_dir=str(tmp_path))  # UNDM's tables only
    r = client.get("/api/fieldkit/sweeps")
    assert r.status_code == 409
    assert "alembic -c fieldkit_alembic.ini upgrade head" in r.json()["error"]


# -- FieldKit's own migrations ---------------------------------------------------------------

def test_fieldkit_migrations_stand_beside_undm_s(tmp_path, monkeypatch):
    url = f"sqlite:///{tmp_path}/both.db"
    monkeypatch.setenv("UNDM_DATABASE_URL", url)
    monkeypatch.chdir(BACKEND)
    from undm.config import get_settings
    get_settings.cache_clear()
    try:
        undm_cfg = Config(str(BACKEND / "alembic.ini"))
        command.upgrade(undm_cfg, "head")
        fk_cfg = Config(str(BACKEND / "fieldkit_alembic.ini"))
        command.upgrade(fk_cfg, "head")
        engine = create_engine(url)
        tables = set(inspect(engine).get_table_names())
        assert {"fk_sweep_runs", "fieldkit_alembic_version", "alembic_version",
                "devices"} <= tables
        # UNDM still sees its own database as current.
        assert database_problem(engine, BACKEND / "alembic.ini") is None
        # FieldKit's migrations match its models, and leave UNDM's tables alone.
        with engine.connect() as conn:
            ctx = MigrationContext.configure(conn, opts={
                "include_object": lambda o, n, t, r, c: t != "table" or n.startswith("fk_"),
                "compare_type": True})
            assert compare_metadata(ctx, FieldKitBase.metadata) == []
        command.downgrade(fk_cfg, "base")
        assert "fk_sweep_runs" not in set(inspect(engine).get_table_names())
        assert "devices" in set(inspect(engine).get_table_names())
    finally:
        get_settings.cache_clear()
