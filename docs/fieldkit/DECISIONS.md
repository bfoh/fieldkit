# FieldKit decisions

FieldKit's own decisions, F-001 onwards. UNDM's decisions (D-001 onwards) are in
`docs/DECISIONS.md` and still apply to the UNDM code FieldKit is built on.

### F-001 FieldKit: a new app built from UNDM, which stays standalone (2026-12-09)

**Asked (product owner, 2026-12-09):** the ZNV-FieldKit proposal (a colleagues' innovation
proposal for the technicians who build, accept and commission ZNV systems, each with its own
Zone ID) is to be merged with UNDM into a new app called FieldKit. UNDM stays a standalone app
as it is.

**Decision.**
- **A copy that follows UNDM.** This repository (`bfoh/fieldkit`) starts with UNDM's full history
  (v122, `5e9e973`) and takes UNDM's later fixes with `git merge` (`FIELDKIT.md`). `bfoh/netflow`
  is never changed from here.
- **FieldKit's code apart from UNDM's:** `backend/src/fieldkit/`, `frontend/src/fieldkit/`,
  `docs/fieldkit/`, its own Alembic migrations with their own version table. Changes inside
  UNDM's files are limited to the touch points listed in `FIELDKIT.md`.
- **Side by side on one laptop:** its own ports (8010, 5180), database, data folder and keyring
  service ("FieldKit").
- **The adapters:** unlike UNDM, FieldKit may change the laptop's network adapters, only through
  its adapter module (preview, confirmation, state recorded first, Restore adapters, audit; only
  adapters a technician assigned; never Wi-Fi or the corporate adapter).
- **First version, in this order:**
  1. the new app (this commit);
  2. serial-number sweep across one system or a batch, against an imported expected list,
     exported as XLSX; devices without a driver are checked by hand;
  3. AI handoff bundle: sanitized diagnostics, bench log, sweep differences and checks on one
     page, reviewed by a person and exported; FieldKit never connects to an AI tool;
  4. KeePass logins: a `.kdbx` opened read-only per session, resolved through `CredentialRef`,
     never stored;
  5. zone network sheet and adapter setup, once the team's Zone-ID rules per network are given.
- **Not in the first version:** running the team's scripts (needed first; they would come in as
  plan steps, not a free "run" button), the USB/HID/HDMI/TAP hardware, on-device AI.

**Inputs from the FieldKit team (answered by the product owner, 2026-12-09):**
- **Zone-ID rules:** the same as UNDM's (`configgen/zone.py`). The zone network sheet takes a
  zone's networks from UNDM's rules and the BFW's files; no separate rule set. Open: which
  address the laptop takes in each network.
- **Serial-number format:** depends on the device; each driver reads it its own way.
- **KeePass naming:** system / device / username / password (an example will follow).
- **Devices beyond UNDM's:** servers. Open: how they are reached (SSH, a management board,
  Windows).
- **Agreement on the merge:** given.

### F-002 Serial-number sweep (2026-12-09)

**Asked (F-001, step 2):** the serial number and model of every device of one system or a
batch in one pass, against the expected list, for the batch checks after hardware swaps.

**Decision.**
- **FieldKit → Serial-number sweep** (`/fieldkit/sweep`). Choose systems (one or a batch),
  optionally an expected list, Start the sweep.
- **Reading is UNDM's own:** each device is read with `run_read_only_operation(GET_FACTS)`,
  exactly as Read information on its device page: the same driver, its login, the rules for
  production devices (Log in to production devices) and the same audit entry; its facts are kept
  on the device. Nothing is changed on a device. Up to 8 at a time, each in its own database
  session (`fieldkit/sweep/service.py`).
- **Left to a person** (Check by hand, Type serial): a device reached over its console cable only
  (it would hold its COM port), one staged by hand in its portal (the BBU), one without a driver,
  and any entry of the list that matches no device of the swept systems (the servers). A typed
  serial counts like one read and is marked "typed by hand"; it can be changed or removed;
  every change is audited.
- **The expected list:** CSV (`;`, `,` or tab, as Excel writes it) or XLSX, first sheet, the
  header row within the first 10 rows. Columns Device and Serial, optionally System and Model;
  English or German names (Gerät, Seriennummer, Modell…). Serials are kept as written; the
  format depends on the device (product owner), so they are compared only without spaces and
  case. The list is shown back (entries read) before the sweep; it is stored with the sweep.
- **Matching:** an entry belongs to a device by its name (or the hostname it reported) within
  the system the entry names (the system's name, or its letter and digits such as B007).
  Without a System column a name must be unique among the swept systems, else the entry says so.
- **Results:** Matches, Different (with "Swapped?" when the serial read is expected at another
  device, or the expected serial was found on another), Not in the list, Read (no list), Not
  read (the device's or the rule's words), Check by hand.
- **Kept and exported:** each sweep is a row of `fk_sweep_runs` (FieldKit's first table, its own
  migration `fk0001`). Earlier sweeps are listed; **Download as Excel** gives the rows and a
  summary sheet (`openpyxl`).
- **API:** `POST /api/fieldkit/sweeps/expected` (read a list, nothing stored),
  `POST /api/fieldkit/sweeps`, `GET /api/fieldkit/sweeps[/{id}]`,
  `PUT /api/fieldkit/sweeps/{id}/rows/{key}/serial`, `GET /api/fieldkit/sweeps/{id}/export.xlsx`.
- **Not yet:** reading servers (how they are reached is open); the AI handoff bundle will take
  a sweep's differences (F-001 step 3).
- Tested on simulated devices only; not yet run on real devices.
