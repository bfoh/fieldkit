"""FieldKit's HTTP routers, added to UNDM's app by ``undm.api.app`` (FIELDKIT.md)."""

from fastapi import APIRouter


def routers() -> list[APIRouter]:
    """FieldKit's routers. None yet: the first module (serial-number sweep) adds its own."""
    return []
