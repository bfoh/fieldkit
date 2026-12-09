"""FieldKit's own tables (F-001): their own metadata and migrations, apart from UNDM's.

They live in the same database as UNDM's tables, named ``fk_…``, and are created by
``alembic -c fieldkit_alembic.ini upgrade head`` (version table ``fieldkit_alembic_version``),
so UNDM's migration chain stays exactly as UNDM ships it.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import JSON, Engine, String, inspect
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column

from undm.db.models import UtcDateTime
from undm.services.errors import ConflictError

UPGRADE_COMMAND = (
    "Stop the backend, then in the backend folder run "
    "'.venv\\Scripts\\alembic -c fieldkit_alembic.ini upgrade head' (Windows) or "
    "'.venv/bin/alembic -c fieldkit_alembic.ini upgrade head' (Linux/macOS), "
    "and start the backend again.")


def _now() -> datetime:
    return datetime.now(UTC)


def _uuid() -> str:
    return str(uuid.uuid4())


class FieldKitBase(DeclarativeBase):
    type_annotation_map = {dict[str, Any]: JSON, list[Any]: JSON}


class SweepRun(FieldKitBase):
    """One serial-number sweep (F-002): what was read, what was expected, what was typed."""

    __tablename__ = "fk_sweep_runs"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    created_at: Mapped[datetime] = mapped_column(UtcDateTime(), default=_now)
    created_by: Mapped[str] = mapped_column(String(120), default="")
    # The systems swept: [{"id", "name"}], names kept as they were at the time.
    systems: Mapped[list[Any]] = mapped_column(default=list)
    # One entry per device as read: see fieldkit.sweep.compare.Observed.
    observed: Mapped[list[Any]] = mapped_column(default=list)
    # The expected list as imported: see fieldkit.sweep.expected.ExpectedRow.
    expected: Mapped[list[Any]] = mapped_column(default=list)
    expected_name: Mapped[str] = mapped_column(String(255), default="")
    # Serials typed by a person, by row key ("d:<device id>" or "e:<expected row>").
    typed: Mapped[dict[str, Any]] = mapped_column(default=dict)


TABLES = tuple(FieldKitBase.metadata.tables)


def require_tables(session: Session) -> None:
    """FieldKit's tables exist, else a message with the command that creates them."""
    bind = session.get_bind()
    engine = bind if isinstance(bind, Engine) else bind.engine
    have = set(inspect(engine).get_table_names())
    if not set(TABLES) <= have:
        raise ConflictError("FieldKit's tables have not been created yet. " + UPGRADE_COMMAND)
