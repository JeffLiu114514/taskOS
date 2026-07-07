from __future__ import annotations

import re
from datetime import datetime, timedelta
from uuid import uuid4

from dateutil import parser

from app.domain.schemas import DurationEstimate, ValueWithConfidence, WorkItemDraft


def _extract_duration_minutes(text: str) -> int:
    hours_match = re.search(r"(\d+)\s*(小时|hour|hours|h)", text, re.IGNORECASE)
    if hours_match:
        return int(hours_match.group(1)) * 60
    minutes_match = re.search(r"(\d+)\s*(分钟|min|minutes)", text, re.IGNORECASE)
    if minutes_match:
        return int(minutes_match.group(1))
    return 60


def _extract_time_hint(text: str, now: datetime) -> tuple[datetime | None, datetime | None, datetime | None]:
    lowered = text.lower()
    deadline = None
    start_at = None
    end_at = None

    if any(keyword in lowered for keyword in ("明天", "tomorrow")):
        deadline = now.replace(hour=18, minute=0, second=0, microsecond=0) + timedelta(days=1)
    if any(keyword in lowered for keyword in ("今天", "today")):
        deadline = now.replace(hour=18, minute=0, second=0, microsecond=0)
    if any(keyword in lowered for keyword in ("周五", "friday")):
        days_ahead = (4 - now.weekday()) % 7
        deadline = (now + timedelta(days=days_ahead)).replace(hour=18, minute=0, second=0, microsecond=0)

    explicit_time = re.search(r"(\d{1,2}:\d{2})", text)
    if explicit_time:
        clock = explicit_time.group(1)
        try:
            parsed = parser.parse(clock)
            base = deadline or now
            start_at = base.replace(hour=parsed.hour, minute=parsed.minute, second=0, microsecond=0)
            end_at = start_at + timedelta(hours=1)
        except ValueError:
            pass
    return deadline, start_at, end_at


def extract_draft_payload(
    input_id: str,
    normalized_text: str,
    language: str,
    source_label: str,
) -> WorkItemDraft | None:
    lowered = normalized_text.lower()
    now = datetime.utcnow()
    deadline, start_at, end_at = _extract_time_hint(normalized_text, now)
    duration = _extract_duration_minutes(normalized_text)

    if any(keyword in lowered for keyword in ("开会", "meeting", "meet", "call")):
        candidate_kind = "event"
        title = normalized_text[:48]
        time_payload = {
            "start_at": start_at.isoformat() if start_at else None,
            "end_at": end_at.isoformat() if end_at else None,
            "hard_deadline": None,
            "soft_deadline": None,
            "preferred_windows": [],
        }
    elif any(keyword in lowered for keyword in ("前", "截止", "due", "by", "please", "请")):
        candidate_kind = "task"
        title = normalized_text[:48]
        time_payload = {
            "start_at": None,
            "end_at": None,
            "hard_deadline": {
                "value": deadline.isoformat() if deadline else None,
                "confidence": 0.75,
                "inference": "derived",
                "evidence_ids": ["ev-deadline-1"],
            },
            "soft_deadline": None,
            "preferred_windows": [],
        }
    else:
        return None

    return WorkItemDraft(
        draft_id=str(uuid4()),
        source_input_ids=[input_id],
        candidate_kind=candidate_kind,
        candidate_type="new_item",
        status="pending_review",
        item_kind=ValueWithConfidence(
            value=candidate_kind,
            confidence=0.82,
            inference="derived",
            evidence_ids=["ev-kind-1"],
        ),
        title=ValueWithConfidence(
            value=title,
            confidence=0.8,
            inference="derived",
            evidence_ids=["ev-title-1"],
        ),
        project=None,
        requester=None,
        time=time_payload,
        duration=DurationEstimate(
            estimated_min=duration,
            estimated_max=duration,
            splittable=False,
            min_chunk_min=max(30, min(duration, 60)),
            confidence=0.6,
        ),
        constraints={"hard_drafts": [], "soft_drafts": []},
        dependencies=[],
        priority={
            "base_score": 60 if candidate_kind == "task" else 50,
            "adjusted_score": 70 if deadline else 55,
            "confidence": 0.6,
            "reason_codes": ["deadline_detected"] if deadline else ["default_priority"],
        },
        evidence=[
            {
                "evidence_id": "ev-title-1",
                "source_input_id": input_id,
                "quote": normalized_text[:80],
                "deep_link": None,
            }
        ],
        traceability={
            "source_label": source_label,
            "traceability_level": "text_only",
            "deep_link": None,
            "language": language,
        },
    )
