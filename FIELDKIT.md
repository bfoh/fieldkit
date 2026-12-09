# FieldKit

FieldKit is a separate app built from UNDM. It adds the ZNV-FieldKit modules (zone network
sheet and adapter setup, serial-number sweep, KeePass logins, AI handoff bundle) on top of a full
copy of UNDM. The plan and its decisions are in `docs/fieldkit/DECISIONS.md` (F-001 onwards).

UNDM itself stays a standalone app in its own repository (`bfoh/netflow`). FieldKit never pushes
there.

## How FieldKit follows UNDM
This repository started with UNDM's full history (UNDM v122, commit `5e9e973`). UNDM's later
fixes are taken in with a merge:

```bash
git remote add undm https://github.com/bfoh/netflow   # once per clone
git fetch undm
git merge undm/claude/gracious-turing-o1yh2v
```

Then run the whole test suite (README, "Tests"). If UNDM's update has a migration, run both
upgrades on the laptop (README, "Start FieldKit on Windows"). A conflict can only arise in the touch points
below; keep FieldKit's side of each.

## Where FieldKit's code lives
FieldKit's own code stays apart from UNDM's, so merges rarely conflict:

| What | Where |
|---|---|
| Backend | `backend/src/fieldkit/` (imports `undm`; `undm` imports only `fieldkit.api.routers`) |
| Frontend | `frontend/src/fieldkit/` |
| Decisions, status | `docs/fieldkit/` (F-001 onwards) |
| Database tables | `fk_…` tables (`backend/src/fieldkit/db.py`), their own Alembic migrations in `backend/fieldkit_migrations/` (`fieldkit_alembic.ini`, version table `fieldkit_alembic_version`) |

## Touch points in UNDM's files
These are the only places where FieldKit changes UNDM's own files. Keep this list complete.

| File | Change |
|---|---|
| `frontend/index.html` | page title FieldKit |
| `frontend/src/hooks/useDocumentTitle.ts` | `APP_NAME = 'FieldKit'` |
| `frontend/src/components/AppLayout.tsx` | header: FieldKit, "Built on UNDM" |
| `frontend/vite.config.ts` | dev server on port 5180, API proxy to 8010 |
| `frontend/playwright.config.ts` | end-to-end base URL on port 5180 |
| `frontend/src/components/nav.ts` | the sidebar's FieldKit group (`FIELDKIT_GROUP`) after Work |
| `frontend/src/routes.tsx` | FieldKit's pages (`fieldkitRoutes`) |
| `backend/src/undm/api/app.py` | API title; FieldKit's routers added (`fieldkit_routers()`) |
| `backend/src/undm/config.py` | data folder `./fieldkit-data`; CORS for port 5180 |
| `backend/src/undm/security/credentials.py` | keyring service `FieldKit` (its logins apart from UNDM's) |
| `backend/tests/test_shared_logins.py` | uses `KEYRING_SERVICE` instead of the literal "UNDM" |
| `frontend/tests/components.test.tsx` | the title test uses `APP_NAME` instead of the literal "UNDM" |
| `backend/pyproject.toml` | the wheel also packages `src/fieldkit`; `openpyxl` (and `types-openpyxl` for mypy) for the sweep's lists |
| `backend/.env.example` | its own database `fieldkit-dev.db` |
| `.gitignore` | `fieldkit-dev.db`, `fieldkit-data/` |
| `README.md`, `CLAUDE.md` | a FieldKit section at the top; UNDM's text below unchanged |

Messages inside the app still say "UNDM" where they describe the engine; that text is UNDM's and
is not renamed, to keep merges clean.

## Side by side with UNDM on one laptop
| | UNDM | FieldKit |
|---|---|---|
| Backend port | 8000 | 8010 |
| Browser address | http://127.0.0.1:5173 | http://127.0.0.1:5180 |
| Database (SQLite) | `backend/undm-dev.db` | `backend/fieldkit-dev.db` |
| Data folder (firmware, settings) | `backend/undm-data` | `backend/fieldkit-data` |
| Logins (Windows Credential Manager) | service "UNDM" | service "FieldKit" |

Both can run at the same time. FieldKit starts with an empty database and no logins: add the
logins again in FieldKit (Settings → Logins), or move a system across with UNDM's system export
and import (D-087).

## Two migration chains
UNDM's tables: `alembic upgrade head` (UNDM's `alembic.ini`). FieldKit's tables:
`alembic -c fieldkit_alembic.ini upgrade head`. FieldKit's chain only ever touches `fk_…` tables;
its autogenerate ignores UNDM's tables. Make UNDM migrations in UNDM's repository, never here: an
autogenerate with UNDM's `alembic.ini` in a FieldKit database would propose dropping the `fk_…`
tables.
