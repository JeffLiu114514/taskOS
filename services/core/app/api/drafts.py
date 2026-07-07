from __future__ import annotations

from copy import deepcopy
from datetime import datetime
from uuid import uuid4

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.db.models import CanonicalInputModel, ConfirmedWorkItemModel, WorkItemDraftModel
from app.db.session import get_db
from app.domain.schemas import (
    ConfirmedWorkItem,
    DraftConfirmRequest,
    DraftUpdateRequest,
    WorkItemDraft,
)
from app.logs.service import write_log
from app.settings.service import get_setting_value

router = APIRouter(prefix="/drafts", tags=["drafts"])


def _serialize_draft(row: WorkItemDraftModel) -> WorkItemDraft:
    return WorkItemDraft.model_validate(row.payload_json)


@router.get("", response_model=list[WorkItemDraft])
def list_drafts(
    status: str | None = Query(default=None),
    db: Session = Depends(get_db),
) -> list[WorkItemDraft]:
    query = db.query(WorkItemDraftModel).order_by(WorkItemDraftModel.created_at.desc())
    if status:
        query = query.filter(WorkItemDraftModel.status == status)
    rows = query.all()
    return [_serialize_draft(row) for row in rows]


@router.get("/{draft_id}", response_model=WorkItemDraft)
def get_draft(draft_id: str, db: Session = Depends(get_db)) -> WorkItemDraft:
    row = db.get(WorkItemDraftModel, draft_id)
    if row is None:
        raise ValueError(f"Draft not found: {draft_id}")
    return _serialize_draft(row)


@router.patch("/{draft_id}", response_model=WorkItemDraft)
def patch_draft(draft_id: str, body: DraftUpdateRequest, db: Session = Depends(get_db)) -> WorkItemDraft:
    row = db.get(WorkItemDraftModel, draft_id)
    if row is None:
        raise ValueError(f"Draft not found: {draft_id}")
    payload = deepcopy(row.payload_json)
    edits = payload.get("user_edits", {})
    if body.candidate_kind:
        payload["candidate_kind"] = body.candidate_kind
        payload["item_kind"]["value"] = body.candidate_kind
        edits["candidate_kind"] = body.candidate_kind
    if body.title:
        payload["title"]["value"] = body.title
        edits["title"] = body.title
        row.title = body.title
    if body.deadline_at:
        payload["time"]["hard_deadline"] = {
            "value": body.deadline_at.isoformat(),
            "confidence": 1.0,
            "inference": "user_edit",
            "evidence_ids": [],
        }
        edits["deadline_at"] = body.deadline_at.isoformat()
    if body.start_at:
        payload["time"]["start_at"] = body.start_at.isoformat()
        edits["start_at"] = body.start_at.isoformat()
    if body.end_at:
        payload["time"]["end_at"] = body.end_at.isoformat()
        edits["end_at"] = body.end_at.isoformat()
    if body.estimated_duration_min:
        payload["duration"]["estimated_min"] = body.estimated_duration_min
        payload["duration"]["estimated_max"] = body.estimated_duration_min
        edits["estimated_duration_min"] = body.estimated_duration_min
    if body.priority_score is not None:
        payload["priority"]["adjusted_score"] = body.priority_score
        edits["priority_score"] = body.priority_score
    payload["user_edits"] = edits
    row.payload_json = payload
    db.commit()
    db.refresh(row)
    return _serialize_draft(row)


def _draft_to_work_item_payload(draft: WorkItemDraft, body: DraftConfirmRequest) -> dict:
    item_kind = body.kind or draft.candidate_kind
    if item_kind == "unknown":
        item_kind = "task"
    deadline_value = body.deadline_at
    if deadline_value is None:
        hard_deadline = draft.time.get("hard_deadline")
        if isinstance(hard_deadline, dict) and hard_deadline.get("value"):
            deadline_value = datetime.fromisoformat(hard_deadline["value"])
    return {
        "id": str(uuid4()),
        "kind": item_kind,
        "status": "ready" if item_kind == "event" else "backlog",
        "title": body.title or str(draft.title.value),
        "description": None,
        "project": draft.project.value if draft.project else None,
        "priority_score": body.priority_score or int(draft.priority.get("adjusted_score", 60)),
        "deadline_at": deadline_value,
        "start_at": body.start_at
        or (datetime.fromisoformat(draft.time["start_at"]) if draft.time.get("start_at") else None),
        "end_at": body.end_at
        or (datetime.fromisoformat(draft.time["end_at"]) if draft.time.get("end_at") else None),
        "estimated_duration_min": body.estimated_duration_min or draft.duration.estimated_min,
        "locked": False,
        "provenance_json": {
            "source": "draft_confirm",
            "source_input_ids": draft.source_input_ids,
            "confirmed_at": datetime.utcnow().isoformat(),
        },
        "traceability_json": draft.traceability,
        "payload_json": draft.model_dump(mode="json"),
    }


@router.post("/{draft_id}/confirm", response_model=ConfirmedWorkItem)
def confirm_draft(
    draft_id: str,
    body: DraftConfirmRequest,
    db: Session = Depends(get_db),
) -> ConfirmedWorkItem:
    row = db.get(WorkItemDraftModel, draft_id)
    if row is None:
        raise ValueError(f"Draft not found: {draft_id}")
    draft = _serialize_draft(row)
    payload = _draft_to_work_item_payload(draft, body)
    work_item = ConfirmedWorkItemModel(**payload)
    db.add(work_item)
    row.status = "confirmed"
    draft_payload = deepcopy(row.payload_json)
    draft_payload["status"] = "confirmed"
    row.payload_json = draft_payload
    if payload["kind"] == "task" and bool(get_setting_value(db, "automation.auto_schedule_confirmed_tasks")):
        work_item.status = "ready"
    db.commit()
    db.refresh(work_item)
    write_log(
        db,
        severity="info",
        stage="draft_confirmed",
        message="Draft confirmed into work item",
        related_ids={"draft_id": draft_id, "work_item_id": work_item.id},
        details={"kind": work_item.kind},
    )
    return ConfirmedWorkItem(
        id=work_item.id,
        kind=work_item.kind,
        status=work_item.status,
        title=work_item.title,
        description=work_item.description,
        project=work_item.project,
        priority_score=work_item.priority_score,
        deadline_at=work_item.deadline_at,
        start_at=work_item.start_at,
        end_at=work_item.end_at,
        estimated_duration_min=work_item.estimated_duration_min,
        provenance=work_item.provenance_json,
        traceability=work_item.traceability_json,
        locked=work_item.locked,
        payload=work_item.payload_json,
    )


@router.post("/{draft_id}/ignore")
def ignore_draft(draft_id: str, db: Session = Depends(get_db)) -> dict[str, str]:
    row = db.get(WorkItemDraftModel, draft_id)
    if row is None:
        raise ValueError(f"Draft not found: {draft_id}")
    row.status = "ignored"
    payload = deepcopy(row.payload_json)
    payload["status"] = "ignored"
    row.payload_json = payload
    db.commit()
    write_log(
        db,
        severity="info",
        stage="draft_ignored",
        message="Draft ignored",
        related_ids={"draft_id": draft_id},
        details={},
    )
    return {"status": "ignored"}
