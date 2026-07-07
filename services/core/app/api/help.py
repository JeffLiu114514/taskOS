from __future__ import annotations

from fastapi import APIRouter

from app.domain.schemas import HelpTooltipEntry
from app.help.service import get_help_tooltip, list_help_tooltips

router = APIRouter(prefix="/help", tags=["help"])


@router.get("/tooltips", response_model=list[HelpTooltipEntry])
def tooltips() -> list[HelpTooltipEntry]:
    return list_help_tooltips()


@router.get("/tooltips/{help_key}", response_model=HelpTooltipEntry)
def tooltip(help_key: str) -> HelpTooltipEntry:
    return get_help_tooltip(help_key)
