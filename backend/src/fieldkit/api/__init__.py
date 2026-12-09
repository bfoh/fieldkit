"""FieldKit's HTTP routers, added to UNDM's app by ``undm.api.app`` (FIELDKIT.md)."""

from fastapi import APIRouter


def routers() -> list[APIRouter]:
    """FieldKit's routers, each under /api/fieldkit/."""
    from fieldkit.api import sweep

    return [sweep.router]
