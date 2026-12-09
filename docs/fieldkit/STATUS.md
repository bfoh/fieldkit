# FieldKit status

_Last updated: 2026-12-09 — F-002, the serial-number sweep._

| Step | State |
|---|---|
| 1 New app: UNDM v122 copied with its history, named FieldKit, own ports, database, data folder and keyring service | **Done** |
| 2 Serial-number sweep (F-002): FieldKit → Serial-number sweep | **Done**, tested on simulated devices; not yet run on real devices |
| 3 AI handoff bundle | Not started |
| 4 KeePass logins | Not started |
| 5 Zone network sheet and adapter setup | Not started (UNDM's zone rules; the laptop's address per network still open) |

UNDM's own status (what works, what is experimental) is in `docs/DEVELOPMENT_STATUS.md` and
applies unchanged to FieldKit's copy.

## Tests (2026-12-09, F-002)
| Suite | Result |
|---|---|
| Backend pytest (UNDM's and FieldKit's) | 811 passed, 2 skipped (PostgreSQL suite without a database) |
| ruff / mypy --strict | clean / clean (122 files) |
| Frontend Vitest | 195 passed |
| tsc / oxlint / vite build | clean / clean / success |
| Playwright | not run here (needs both servers and a browser) |
