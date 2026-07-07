from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.errors import TaskOSError
from app.db.models import ConfirmedWorkItemModel, ScheduleBlockModel
from app.db.session import get_db
from app.domain.schemas import ConfirmedWorkItem, ScheduleBlock, ScheduleOption, ScheduleRequest
from app.logs.service import write_log
from app.scheduler.greedy import build_schedule_block, schedule_one_task
from app.settings.service import get_setting_value

router = APIRouter(tags=["schedule"])


def _serialize_schedule_block(row: ScheduleBlockModel) -> ScheduleBlock:
    return ScheduleBlock(
        id=row.id,
        work_item_id=row.work_item_id,
        title=row.title,
        start_at=row.start_at,
        end_at=row.end_at,
        status=row.status,
        reason_codes=row.reason_codes_json,
        payload=row.payload_json,
    )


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


@router.get("/schedule-blocks", response_model=list[ScheduleBlock])
def list_schedule_blocks(db: Session = Depends(get_db)) -> list[ScheduleBlock]:
    rows = db.query(ScheduleBlockModel).order_by(ScheduleBlockModel.start_at.asc()).all()
    return [_serialize_schedule_block(row) for row in rows]


@router.post("/work-items/{work_item_id}/schedule-options", response_model=list[ScheduleOption])
def get_schedule_options(work_item_id: str, db: Session = Depends(get_db)) -> list[ScheduleOption]:
    row = db.get(ConfirmedWorkItemModel, work_item_id)
    if row is None:
        raise TaskOSError(f"Work item not found: {work_item_id}", 404, "work_item_not_found")
    if row.kind != "task":
        raise TaskOSError("Only tasks can be scheduled.", 400, "not_schedulable")
    working_hours = get_setting_value(db, "calendar.working_hours")
    occupied = [
        (item.start_at, item.end_at)
        for item in db.query(ConfirmedWorkItemModel).all()
        if item.kind == "event" and item.start_at and item.end_at
    ]
    occupied.extend(
        [(block.start_at, block.end_at) for block in db.query(ScheduleBlockModel).all()]
    )
    return schedule_one_task(
        _serialize_work_item(row),
        existing_blocks=occupied,
        working_hours=working_hours,
    )


@router.post("/work-items/{work_item_id}/schedule", response_model=ScheduleBlock)
def schedule_task(
    work_item_id: str,
    body: ScheduleRequest,
    db: Session = Depends(get_db),
) -> ScheduleBlock:
    row = db.get(ConfirmedWorkItemModel, work_item_id)
    if row is None:
        raise TaskOSError(f"Work item not found: {work_item_id}", 404, "work_item_not_found")
    if row.kind != "task":
        raise TaskOSError("Only tasks can be scheduled.", 400, "not_schedulable")
    option = ScheduleOption(
        option_id=body.option_id,
        start_at=body.start_at,
        end_at=body.end_at,
        reason_codes=body.reason_codes,
    )
    block = build_schedule_block(_serialize_work_item(row), option)
    model = ScheduleBlockModel(
        id=block.id,
        work_item_id=block.work_item_id,
        title=block.title,
        start_at=block.start_at,
        end_at=block.end_at,
        status=block.status,
        reason_codes_json=block.reason_codes,
        payload_json=block.payload,
    )
    db.add(model)
    row.status = "scheduled"
    db.commit()
    db.refresh(model)
    write_log(
        db,
        severity="info",
        stage="schedule_created",
        message="Schedule block created",
        related_ids={"work_item_id": work_item_id, "schedule_block_id": block.id},
        details={"reason_codes": block.reason_codes},
    )
    return _serialize_schedule_block(model)


@router.post("/schedule-blocks/{block_id}/unschedule")
def unschedule(block_id: str, db: Session = Depends(get_db)) -> dict[str, str]:
    row = db.get(ScheduleBlockModel, block_id)
    if row is None:
        raise TaskOSError(f"Schedule block not found: {block_id}", 404, "schedule_block_not_found")
    work_item = db.get(ConfirmedWorkItemModel, row.work_item_id)
    if work_item is not None:
        work_item.status = "backlog"
    db.delete(row)
    db.commit()
    write_log(
        db,
        severity="info",
        stage="schedule_removed",
        message="Schedule block removed",
        related_ids={"schedule_block_id": block_id},
        details={},
    )
    return {"status": "unscheduled"}
