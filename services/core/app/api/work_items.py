from __future__ import annotations

from datetime import datetime
from uuid import uuid4

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.db.models import ConfirmedWorkItemModel
from app.db.session import get_db
from app.domain.schemas import ConfirmedWorkItem, ConfirmedWorkItemCreate
from app.logs.service import write_log

router = APIRouter(prefix="/work-items", tags=["work-items"])


def _serialize_work_item(row: ConfirmedWorkItemModel) -> ConfirmedWorkItem:
    return ConfirmedWorkItem(
        id=row.id,
        kind=row.kind,
        status=row.status,
        title=row.title,
        description=row.description,
        project=row.project,
        priority_score=row.priority_score,
        deadline_at=row.deadline_at,
        start_at=row.start_at,
        end_at=row.end_at,
        estimated_duration_min=row.estimated_duration_min,
        provenance=row.provenance_json,
        traceability=row.traceability_json,
        locked=row.locked,
        payload=row.payload_json,
    )


@router.get("", response_model=list[ConfirmedWorkItem])
def list_work_items(db: Session = Depends(get_db)) -> list[ConfirmedWorkItem]:
    rows = db.query(ConfirmedWorkItemModel).order_by(ConfirmedWorkItemModel.created_at.desc()).all()
    return [_serialize_work_item(row) for row in rows]


@router.post("", response_model=ConfirmedWorkItem)
def create_work_item(body: ConfirmedWorkItemCreate, db: Session = Depends(get_db)) -> ConfirmedWorkItem:
    work_item_id = str(uuid4())
    row = ConfirmedWorkItemModel(
        id=work_item_id,
        kind=body.kind,
        status="ready" if body.kind == "event" else "backlog",
        title=body.title,
        description=body.description,
        project=body.project,
        priority_score=body.priority_score,
        deadline_at=body.deadline_at,
        start_at=body.start_at,
        end_at=body.end_at,
        estimated_duration_min=body.estimated_duration_min,
        locked=False,
        provenance_json={"source": "manual_create", "created_at": datetime.utcnow().isoformat()},
        traceability_json={"traceability_level": "manual", "deep_link": None},
        payload_json={"origin": "manual_create"},
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    write_log(
        db,
        severity="info",
        stage="work_item_created",
        message="Manual work item created",
        related_ids={"work_item_id": row.id},
        details={"kind": row.kind},
    )
    return _serialize_work_item(row)


@router.get("/{work_item_id}", response_model=ConfirmedWorkItem)
def get_work_item(work_item_id: str, db: Session = Depends(get_db)) -> ConfirmedWorkItem:
    row = db.get(ConfirmedWorkItemModel, work_item_id)
    if row is None:
        raise ValueError(f"Work item not found: {work_item_id}")
    return _serialize_work_item(row)


@router.patch("/{work_item_id}", response_model=ConfirmedWorkItem)
def patch_work_item(
    work_item_id: str,
    body: ConfirmedWorkItemCreate,
    db: Session = Depends(get_db),
) -> ConfirmedWorkItem:
    row = db.get(ConfirmedWorkItemModel, work_item_id)
    if row is None:
        raise ValueError(f"Work item not found: {work_item_id}")
    row.kind = body.kind
    row.title = body.title
    row.description = body.description
    row.project = body.project
    row.priority_score = body.priority_score
    row.deadline_at = body.deadline_at
    row.start_at = body.start_at
    row.end_at = body.end_at
    row.estimated_duration_min = body.estimated_duration_min
    db.commit()
    db.refresh(row)
    return _serialize_work_item(row)


@router.post("/{work_item_id}/complete", response_model=ConfirmedWorkItem)
def complete_work_item(work_item_id: str, db: Session = Depends(get_db)) -> ConfirmedWorkItem:
    row = db.get(ConfirmedWorkItemModel, work_item_id)
    if row is None:
        raise ValueError(f"Work item not found: {work_item_id}")
    row.status = "completed"
    db.commit()
    db.refresh(row)
    return _serialize_work_item(row)


@router.post("/{work_item_id}/cancel", response_model=ConfirmedWorkItem)
def cancel_work_item(work_item_id: str, db: Session = Depends(get_db)) -> ConfirmedWorkItem:
    row = db.get(ConfirmedWorkItemModel, work_item_id)
    if row is None:
        raise ValueError(f"Work item not found: {work_item_id}")
    row.status = "cancelled"
    db.commit()
    db.refresh(row)
    return _serialize_work_item(row)
