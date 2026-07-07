from __future__ import annotations

from app.core.config import settings

DEFAULT_SETTINGS: dict[str, object] = {
    "automation.auto_generate_drafts": True,
    "automation.require_confirmation_before_work_item": True,
    "automation.require_confirmation_before_hard_constraints": True,
    "automation.require_confirmation_before_dependencies": True,
    "automation.auto_schedule_confirmed_tasks": False,
    "automation.ask_before_schedule_block": True,
    "automation.ask_before_calendar_publish": True,
    "language.ui_language": "zh-CN",
    "language.agent_output_language": "follow_source_language",
    "language.fixed_agent_language": "zh-CN",
    "language.task_title_language": "source_language",
    "models.active_preset": "local_cheap",
    "models.provider_backend": "mock",
    "models.ollama_base_url": settings.ollama_base_url,
    "models.manual_candidate_detection_model": "qwen3:4b",
    "models.manual_work_item_extraction_model": "qwen3:4b",
    "models.manual_rule_compiler_model": "qwen3:8b",
    "models.manual_schedule_explanation_model": "qwen3:4b",
    "calendar.auto_import_calendar_items": True,
    "calendar.external_events_locked_by_default": True,
    "calendar.default_deadline_time": "18:00",
    "calendar.working_hours": {
        "timezone": "local",
        "days": [0, 1, 2, 3, 4],
        "start": "09:00",
        "end": "18:00",
    },
    "privacy.raw_snapshot_retention_days": 30,
}
