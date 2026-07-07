from __future__ import annotations

from app.core.errors import TaskOSError


async def extract_with_ollama(*_: object, **__: object) -> dict:
    raise TaskOSError("Ollama is not configured for this MVP build.", 400, "ollama_unavailable")
