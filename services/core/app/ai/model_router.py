from __future__ import annotations

from dataclasses import dataclass
from time import perf_counter
from typing import Any

from app.ai.providers.mock import extract_draft_payload
from app.core.errors import TaskOSError


@dataclass
class ModelJob:
    job_type: str
    input_text: str
    schema_name: str
    language_hint: str
    risk_level: str = "low"


@dataclass
class ModelResult:
    raw_output: Any
    parsed_json: dict[str, Any] | None
    confidence: float
    model_id: str
    latency_ms: int


def run_work_item_extraction(*, input_id: str, input_text: str, language_hint: str, preset: str) -> ModelResult:
    started = perf_counter()
    if preset in {"local_cheap", "balanced", "quality_first", "manual"}:
        draft = extract_draft_payload(input_id, input_text, language_hint)
        latency = int((perf_counter() - started) * 1000)
        return ModelResult(
            raw_output=draft.model_dump(mode="json") if draft else None,
            parsed_json=draft.model_dump(mode="json") if draft else None,
            confidence=0.8 if draft else 0.4,
            model_id="mock_structured",
            latency_ms=latency,
        )
    raise TaskOSError(f"Unsupported model preset: {preset}", 400, "unsupported_model_preset")
