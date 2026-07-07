from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

ModelStage = Literal[
    "candidate_detection", "work_item_extraction", "rule_compiler", "schedule_explanation"
]


class ResolvedStageModel(BaseModel):
    stage: ModelStage
    model_name: str
    source: Literal["preset", "manual"]


class OllamaHealthStatus(BaseModel):
    base_url: str
    healthy: bool
    checked_at: datetime
    available_models: list[str] = Field(default_factory=list)
    error: str | None = None


class ModelsStatus(BaseModel):
    active_preset: str
    provider_backend: Literal["mock", "ollama"]
    stages: list[ResolvedStageModel]
    ollama: OllamaHealthStatus


class OllamaExtractionPayload(BaseModel):
    candidate_kind: Literal["task", "event", "unknown"] = "unknown"
    title: str | None = None
    hard_deadline: datetime | None = None
    start_at: datetime | None = None
    end_at: datetime | None = None
    estimated_duration_min: int | None = None
    priority_score: int | None = None
    evidence_quote: str | None = None
