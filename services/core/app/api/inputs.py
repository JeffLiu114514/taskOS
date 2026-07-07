from __future__ import annotations

from datetime import datetime
from uuid import uuid4

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.db.models import CanonicalInputModel
from app.db.session import get_db
from app.domain.schemas import CanonicalInput, CanonicalInputCreate
from app.logs.service import write_log

router = APIRouter(prefix="/inputs", tags=["inputs"])


@router.post("/manual", response_model=CanonicalInput)
def create_manual_input(body: CanonicalInputCreate, db: Session = Depends(get_db)) -> CanonicalInput:
    input_id = str(uuid4())
    occurred_at = body.occurred_at or datetime.utcnow()
    language = body.language or "zh-CN"
    payload = CanonicalInput(
        input_id=input_id,
        source={
            "connector_id": "manual",
            "connector_instance_id": "manual:local:001",
            "account_id": "local-user",
            "provider": "manual",
            "source_type": "manual_text",
            "capture_mode": "manual",
            "provider_event_id": input_id,
            "provider_revision": "manual-1",
        },
        visibility={
            "text_fidelity": "full_text",
            "thread_fidelity": "single_message",
            "identity_fidelity": "manual",
            "time_fidelity": "manual",
            "deep_link_available": False,
            "raw_payload_available": True,
            "traceability_level": "text_only",
            "limitations": [],
        },
        content={
            "normalized_text": body.raw_text.strip(),
            "raw_text_snapshot": body.raw_text.strip(),
            "language": language,
            "content_format": "plain_text",
        },
        source_identity={
            "sender_display_name": "Manual Capture",
            "sender_id": "local-user",
            "recipients": [],
            "is_directed_to_user": True,
        },
        time={
            "occurred_at": occurred_at.isoformat(),
            "received_at": datetime.utcnow().isoformat(),
            "timezone": "local",
        },
        thread={
            "thread_id": input_id,
            "thread_title": body.source_label or "Manual Capture",
            "previous_messages": [],
        },
        attachments=[],
        traceability={
            "deep_link": None,
            "source_label": body.source_label or "Manual Capture",
            "raw_snapshot_ref": f"manual/{input_id}",
            "evidence_available": True,
            "traceability_level": "text_only",
        },
    )
    db.add(CanonicalInputModel(id=input_id, payload_json=payload.model_dump(mode="json")))
    db.commit()
    write_log(
        db,
        severity="info",
        stage="canonical_input_created",
        message="Manual canonical input created",
        related_ids={"input_id": input_id},
        details={"source_label": body.source_label},
    )
    return payload


@router.get("", response_model=list[CanonicalInput])
def list_inputs(db: Session = Depends(get_db)) -> list[CanonicalInput]:
    rows = db.query(CanonicalInputModel).order_by(CanonicalInputModel.created_at.desc()).all()
    return [CanonicalInput.model_validate(row.payload_json) for row in rows]


@router.get("/{input_id}", response_model=CanonicalInput)
def get_input(input_id: str, db: Session = Depends(get_db)) -> CanonicalInput:
    row = db.get(CanonicalInputModel, input_id)
    if row is None:
        raise ValueError(f"Input not found: {input_id}")
    return CanonicalInput.model_validate(row.payload_json)
