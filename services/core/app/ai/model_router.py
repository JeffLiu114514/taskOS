from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from time import perf_counter
from typing import Any

from app.ai.providers.mock import extract_draft_payload
from app.ai.providers.ollama import check_ollama_health, extract_with_ollama
from app.ai.schemas import ModelsStatus, ResolvedStageModel
from app.core.config import settings as app_settings
from app.core.errors import TaskOSError

MODEL_STAGES = (
    "candidate_detection",
    "work_item_extraction",
    "rule_compiler",
    "schedule_explanation",
)
SUPPORTED_MODEL_PRESETS = {"local_cheap", "balanced", "quality_first", "manual"}
SUPPORTED_MODEL_BACKENDS = {"mock", "ollama"}
PRESET_STAGE_MODELS: dict[str, dict[str, str]] = {
    "local_cheap": {
        "candidate_detection": "qwen3:0.6b",
        "work_item_extraction": "qwen3:1.7b",
        "rule_compiler": "qwen3:1.7b",
        "schedule_explanation": "qwen3:1.7b",
    },
    "balanced": {
        "candidate_detection": "qwen3:4b",
        "work_item_extraction": "qwen3:4b",
        "rule_compiler": "qwen3:8b",
        "schedule_explanation": "qwen3:4b",
    },
    "quality_first": {
        "candidate_detection": "qwen3:8b",
        "work_item_extraction": "qwen3:14b",
        "rule_compiler": "qwen3:14b",
        "schedule_explanation": "qwen3:14b",
    },
}
MANUAL_STAGE_KEYS = {
    "candidate_detection": "models.manual_candidate_detection_model",
    "work_item_extraction": "models.manual_work_item_extraction_model",
    "rule_compiler": "models.manual_rule_compiler_model",
    "schedule_explanation": "models.manual_schedule_explanation_model",
}


@dataclass
class ModelResult:
    raw_output: Any
    parsed_json: dict[str, Any] | None
    confidence: float
    model_id: str
    latency_ms: int


def get_active_preset(settings_map: Mapping[str, object]) -> str:
    preset = str(settings_map.get("models.active_preset", "local_cheap"))
    if preset not in SUPPORTED_MODEL_PRESETS:
        raise TaskOSError(f"Unsupported model preset: {preset}", 400, "unsupported_model_preset")
    return preset


def get_provider_backend(settings_map: Mapping[str, object]) -> str:
    backend = str(settings_map.get("models.provider_backend", "mock"))
    if backend not in SUPPORTED_MODEL_BACKENDS:
        raise TaskOSError(f"Unsupported model backend: {backend}", 400, "unsupported_model_backend")
    return backend


def get_ollama_base_url(settings_map: Mapping[str, object]) -> str:
    base_url = str(settings_map.get("models.ollama_base_url", app_settings.ollama_base_url)).strip()
    return base_url or app_settings.ollama_base_url


def resolve_stage_models(settings_map: Mapping[str, object]) -> list[ResolvedStageModel]:
    preset = get_active_preset(settings_map)
    if preset == "manual":
        return [
            ResolvedStageModel(
                stage=stage,
                model_name=str(
                    settings_map.get(setting_key, PRESET_STAGE_MODELS["balanced"][stage])
                ),
                source="manual",
            )
            for stage, setting_key in MANUAL_STAGE_KEYS.items()
        ]
    return [
        ResolvedStageModel(
            stage=stage, model_name=PRESET_STAGE_MODELS[preset][stage], source="preset"
        )
        for stage in MODEL_STAGES
    ]


def get_models_status(settings_map: Mapping[str, object]) -> ModelsStatus:
    return ModelsStatus(
        active_preset=get_active_preset(settings_map),
        provider_backend=get_provider_backend(settings_map),
        stages=resolve_stage_models(settings_map),
        ollama=check_ollama_health(base_url=get_ollama_base_url(settings_map)),
    )


def run_work_item_extraction(
    *,
    input_id: str,
    input_text: str,
    language_hint: str,
    source_label: str,
    settings_map: Mapping[str, object],
) -> ModelResult:
    started = perf_counter()
    backend = get_provider_backend(settings_map)
    stage_models = resolve_stage_models(settings_map)
    work_item_model = next(
        item.model_name for item in stage_models if item.stage == "work_item_extraction"
    )

    if backend == "mock":
        draft = extract_draft_payload(
            input_id,
            input_text,
            language_hint,
            source_label,
        )
        latency = int((perf_counter() - started) * 1000)
        return ModelResult(
            raw_output=draft.model_dump(mode="json") if draft else None,
            parsed_json=draft.model_dump(mode="json") if draft else None,
            confidence=0.8 if draft else 0.4,
            model_id=f"mock:{work_item_model}",
            latency_ms=latency,
        )

    payload = extract_with_ollama(
        input_id=input_id,
        input_text=input_text,
        language_hint=language_hint,
        source_label=source_label,
        model_name=work_item_model,
        base_url=get_ollama_base_url(settings_map),
    )
    latency = int((perf_counter() - started) * 1000)
    return ModelResult(
        raw_output=payload["raw_output"],
        parsed_json=payload["draft_payload"],
        confidence=0.78,
        model_id=f"ollama:{work_item_model}",
        latency_ms=latency,
    )
