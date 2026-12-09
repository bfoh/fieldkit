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
