from __future__ import annotations

import json

from app.core.config import settings
from app.core.errors import TaskOSError
from app.domain.schemas import HelpTooltipEntry


def _load_help_tooltip_source() -> dict:
    source_path = settings.repo_root / "docs" / "help-tooltips.json"
    return json.loads(source_path.read_text(encoding="utf-8"))


def list_help_tooltips() -> list[HelpTooltipEntry]:
    payload = _load_help_tooltip_source()
    return [HelpTooltipEntry.model_validate(entry) for entry in payload["entries"]]


def get_help_tooltip(help_key: str) -> HelpTooltipEntry:
    for entry in list_help_tooltips():
        if entry.key == help_key:
            return entry
    raise TaskOSError(f"Unknown help tooltip key: {help_key}", 404, "unknown_help_key")
