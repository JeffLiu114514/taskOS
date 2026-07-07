from __future__ import annotations

from uuid import uuid4

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.db.models import PreferenceMessageModel, RuleDraftModel
from app.db.session import get_db
from app.domain.schemas import PreferenceMessageCreate, RuleDraft
from app.logs.service import write_log

router = APIRouter(prefix="/preference-chat", tags=["preference-chat"])


def _draft_from_message(text: str) -> tuple[str, str, dict]:
    lowered = text.lower()
    if any(keyword in lowered for keyword in ("上午", "9", "11", "deep work", "精力")):
        return ("energy_window", "Protect morning focus time", {"window": "09:00-11:00"})
    if any(keyword in lowered for keyword in ("优先级", "priority")):
        return ("project_priority_delta", "Raise project priority", {"delta": 20})
    if any(keyword in lowered for keyword in ("不要", "不排")):
        return ("unavailable_window", "Avoid a scheduling window", {"window": "custom"})
    return ("general_preference", "General preference", {"text": text})


@router.post("/messages", response_model=RuleDraft)
def create_preference_message(
    body: PreferenceMessageCreate,
    db: Session = Depends(get_db),
) -> RuleDraft:
    db.add(PreferenceMessageModel(id=str(uuid4()), role="user", text=body.text))
    rule_kind, title, payload = _draft_from_message(body.text)
    draft = RuleDraftModel(
        id=str(uuid4()),
        status="draft",
        title=title,
        rule_kind=rule_kind,
        payload_json=payload,
    )
    db.add(draft)
    db.commit()
    write_log(
        db,
        severity="info",
        stage="preference_chat",
        message="Preference rule draft generated",
        related_ids={"rule_draft_id": draft.id},
        details={"rule_kind": rule_kind},
    )
    return RuleDraft(
        id=draft.id,
        status=draft.status,
        title=draft.title,
        rule_kind=draft.rule_kind,
        payload=draft.payload_json,
    )
