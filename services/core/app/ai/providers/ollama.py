from __future__ import annotations

import json
from datetime import datetime, timedelta
from typing import Any
from uuid import uuid4

import httpx

from app.ai.schemas import OllamaExtractionPayload, OllamaHealthStatus
from app.core.errors import TaskOSError
from app.domain.schemas import DurationEstimate, ValueWithConfidence, WorkItemDraft


def check_ollama_health(*, base_url: str, client: httpx.Client | None = None) -> OllamaHealthStatus:
    checked_at = datetime.utcnow()
    should_close = client is None
    client = client or httpx.Client(timeout=3.0)
    try:
        response = client.get(_build_url(base_url, "/api/tags"))
        response.raise_for_status()
        response_payload = response.json()
        models = [
            str(item.get("name"))
            for item in response_payload.get("models", [])
            if isinstance(item, dict) and item.get("name")
        ]
        return OllamaHealthStatus(
            base_url=base_url,
            healthy=True,
            checked_at=checked_at,
            available_models=models,
            error=None,
        )
    except httpx.HTTPError as exc:
        return OllamaHealthStatus(
            base_url=base_url,
            healthy=False,
            checked_at=checked_at,
            available_models=[],
            error=_format_http_error(exc),
        )
    finally:
        if should_close:
            client.close()


def extract_with_ollama(
    *,
    input_id: str,
    input_text: str,
    language_hint: str,
    source_label: str,
    model_name: str,
    base_url: str,
    client: httpx.Client | None = None,
) -> dict[str, Any]:
    should_close = client is None
    client = client or httpx.Client(timeout=30.0)
    try:
        response = client.post(
            _build_url(base_url, "/api/chat"),
            json={
                "model": model_name,
                "stream": False,
                "format": "json",
                "options": {"temperature": 0},
                "messages": [
                    {
                        "role": "system",
                        "content": (
                            "You extract a single TaskOS work item candidate from one user input. "
                            "Return JSON only with keys: candidate_kind, title, hard_deadline, start_at, end_at, "
                            "estimated_duration_min, priority_score, evidence_quote. "
                            "candidate_kind must be task, event, or unknown. Use ISO 8601 timestamps or null. "
                            "Do not wrap the JSON in explanation text."
                        ),
                    },
                    {
                        "role": "user",
                        "content": (
                            f"language_hint: {language_hint}\n"
                            f"source_label: {source_label}\n"
                            "input_text:\n"
                            f"{input_text}"
                        ),
                    },
                ],
            },
        )
        response.raise_for_status()
        raw_response = response.json()
        raw_content = _extract_message_content(raw_response)
        payload = OllamaExtractionPayload.model_validate(_load_json_payload(raw_content))
        draft = _build_work_item_draft(
            input_id=input_id,
            input_text=input_text,
            language_hint=language_hint,
            source_label=source_label,
            payload=payload,
        )
        return {
            "raw_output": raw_content,
            "draft_payload": draft.model_dump(mode="json"),
        }
    except httpx.HTTPError as exc:
        raise TaskOSError(_format_http_error(exc), 503, "ollama_unavailable") from exc
    except json.JSONDecodeError as exc:
        raise TaskOSError(
            "Ollama returned invalid JSON for work item extraction.", 422, "ollama_invalid_json"
        ) from exc
    finally:
        if should_close:
            client.close()


def _build_url(base_url: str, path: str) -> str:
    return f"{base_url.rstrip('/')}{path}"


def _format_http_error(exc: httpx.HTTPError) -> str:
    request = getattr(exc, "request", None)
    url = str(request.url) if request and request.url else "configured Ollama URL"
    if isinstance(exc, httpx.ConnectError):
        return f"Unable to reach Ollama at {url}."
    if isinstance(exc, httpx.HTTPStatusError):
        return f"Ollama returned HTTP {exc.response.status_code} for {url}."
    return f"Ollama request failed at {url}: {exc}"


def _extract_message_content(payload: dict[str, Any]) -> str:
    message = payload.get("message")
    if isinstance(message, dict) and isinstance(message.get("content"), str):
        return message["content"]
    if isinstance(payload.get("response"), str):
        return str(payload["response"])
    raise TaskOSError(
        "Ollama response did not include message content.", 422, "ollama_invalid_payload"
    )


def _load_json_payload(raw_content: str) -> dict[str, Any]:
    candidate = raw_content.strip()
    if candidate.startswith("```"):
        candidate = candidate.strip("`")
        if candidate.startswith("json"):
            candidate = candidate[4:]
    start = candidate.find("{")
    end = candidate.rfind("}")
    if start != -1 and end != -1 and end > start:
        candidate = candidate[start : end + 1]
    payload = json.loads(candidate)
    if not isinstance(payload, dict):
        raise TaskOSError(
            "Ollama returned a non-object JSON payload.", 422, "ollama_invalid_payload"
        )
    return payload


def _build_work_item_draft(
    *,
    input_id: str,
    input_text: str,
    language_hint: str,
    source_label: str,
    payload: OllamaExtractionPayload,
) -> WorkItemDraft:
    if payload.candidate_kind == "unknown":
        raise TaskOSError(
            "Ollama did not return a usable task or event candidate.", 422, "ollama_no_candidate"
        )

    duration = max(15, payload.estimated_duration_min or 60)
    title = (payload.title or input_text.strip() or "Untitled item")[:80]
    evidence_quote = (payload.evidence_quote or input_text.strip())[:160]
    inferred_start = payload.start_at
    inferred_end = payload.end_at
    if inferred_start and not inferred_end:
        inferred_end = inferred_start + timedelta(minutes=duration)
    if inferred_end and not inferred_start:
        inferred_start = inferred_end - timedelta(minutes=duration)

    if payload.candidate_kind == "event":
        time_payload = {
            "start_at": inferred_start.isoformat() if inferred_start else None,
            "end_at": inferred_end.isoformat() if inferred_end else None,
            "hard_deadline": None,
            "soft_deadline": None,
            "preferred_windows": [],
        }
        adjusted_priority = payload.priority_score or 55
    else:
        time_payload = {
            "start_at": None,
            "end_at": None,
            "hard_deadline": {
                "value": payload.hard_deadline.isoformat() if payload.hard_deadline else None,
                "confidence": 0.74 if payload.hard_deadline else 0.45,
                "inference": "model_extracted",
                "evidence_ids": ["ev-deadline-1"] if payload.hard_deadline else [],
            },
            "soft_deadline": None,
            "preferred_windows": [],
        }
        adjusted_priority = payload.priority_score or (72 if payload.hard_deadline else 58)

    return WorkItemDraft(
        draft_id=str(uuid4()),
        source_input_ids=[input_id],
        candidate_kind=payload.candidate_kind,
        candidate_type="new_item",
        status="pending_review",
        item_kind=ValueWithConfidence(
            value=payload.candidate_kind,
            confidence=0.76,
            inference="model_extracted",
            evidence_ids=["ev-kind-1"],
        ),
        title=ValueWithConfidence(
            value=title,
            confidence=0.72,
            inference="model_extracted",
            evidence_ids=["ev-title-1"],
        ),
        project=None,
        requester=None,
        time=time_payload,
        duration=DurationEstimate(
            estimated_min=duration,
            estimated_max=duration,
            splittable=False,
            min_chunk_min=max(15, min(duration, 60)),
            confidence=0.66,
        ),
        constraints={"hard_drafts": [], "soft_drafts": []},
        dependencies=[],
        priority={
            "base_score": payload.priority_score or 50,
            "adjusted_score": adjusted_priority,
            "confidence": 0.62,
            "reason_codes": ["model_extracted"],
        },
        evidence=[
            {
                "evidence_id": "ev-title-1",
                "source_input_id": input_id,
                "quote": evidence_quote,
                "deep_link": None,
            }
        ],
        traceability={
            "source_label": source_label,
            "traceability_level": "text_only",
            "deep_link": None,
            "language": language_hint,
        },
    )
