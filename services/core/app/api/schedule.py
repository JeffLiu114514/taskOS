from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.connectors.service import create_google_calendar_event, delete_google_calendar_event
from app.core.errors import TaskOSError
from app.db.models import ConfirmedWorkItemModel, ScheduleBlockModel
from app.db.session import get_db
from app.domain.schemas import ConfirmedWorkItem, ScheduleBlock, ScheduleOption, ScheduleRequest
from app.logs.service import write_log
from app.scheduler.greedy import build_schedule_block, explain_schedule_unavailable, schedule_one_task
from app.settings.service import get_setting_value

router = APIRouter(tags=["schedule"])

GOOGLE_CALENDAR_SOURCE_PREFIX = "sources.google_calendar.primary"
GOOGLE_CALENDAR_INSTANCE_ID = "google_calendar:primary"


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


def _payload_dict(value: object) -> dict[str, object]:
    if isinstance(value, dict):
        return dict(value)
    return {}


def _google_calendar_publish_state(payload: dict[str, object]) -> dict[str, object] | None:
    published = payload.get("external_calendar")
    if not isinstance(published, dict):
        return None
    if published.get("provider") != "google_calendar":
        return None
    return dict(published)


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
    work_item = _serialize_work_item(row)
    working_hours = get_setting_value(db, "calendar.working_hours")
    occupied = [
        (item.start_at, item.end_at)
        for item in db.query(ConfirmedWorkItemModel).all()
        if item.kind == "event" and item.start_at and item.end_at
    ]
    occupied.extend(
        [(block.start_at, block.end_at) for block in db.query(ScheduleBlockModel).all()]
    )
    reference = datetime.utcnow()
    options = schedule_one_task(
        work_item,
        existing_blocks=occupied,
        working_hours=working_hours,
        now=reference,
    )
    if options:
        return options

    error_code, message, reason_codes = explain_schedule_unavailable(
        work_item,
        existing_blocks=occupied,
        working_hours=working_hours,
        now=reference,
    )
    write_log(
        db,
        severity="warning",
        stage="schedule_options_unavailable",
        message=message,
        related_ids={"work_item_id": work_item_id},
        details={"reason_codes": reason_codes},
    )
    raise TaskOSError(message, 409, error_code)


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


@router.post("/schedule-blocks/{block_id}/publish", response_model=ScheduleBlock)
def publish_schedule_block(block_id: str, db: Session = Depends(get_db)) -> ScheduleBlock:
    row = db.get(ScheduleBlockModel, block_id)
    if row is None:
        raise TaskOSError(f"Schedule block not found: {block_id}", 404, "schedule_block_not_found")

    auth_state = str(get_setting_value(db, f"{GOOGLE_CALENDAR_SOURCE_PREFIX}.auth_state"))
    if auth_state not in {"stub_connected", "oauth_connected"}:
        raise TaskOSError(
            "Google Calendar is not connected on this device.",
            400,
            "google_calendar_not_connected",
        )

    payload = _payload_dict(row.payload_json)
    current_state = _google_calendar_publish_state(payload)
    if current_state is not None:
        return _serialize_schedule_block(row)

    account_email = (
        str(get_setting_value(db, f"{GOOGLE_CALENDAR_SOURCE_PREFIX}.account_email")).strip() or None
    )
    calendar_id = (
        str(
            get_setting_value(db, f"{GOOGLE_CALENDAR_SOURCE_PREFIX}.default_write_calendar")
        ).strip()
        or "primary"
    )
    published_at = datetime.utcnow().isoformat()
    if auth_state == "oauth_connected":
        work_item = db.get(ConfirmedWorkItemModel, row.work_item_id)
        description = (
            work_item.description
            if work_item is not None and work_item.description
            else f"Scheduled from TaskOS block {row.id}."
        )
        published_event = create_google_calendar_event(
            db,
            calendar_id=calendar_id,
            title=row.title,
            description=description,
            start_at=row.start_at,
            end_at=row.end_at,
        )
        external_event_id = str(published_event.get("id") or "").strip()
        if not external_event_id:
            raise TaskOSError(
                "Google Calendar returned an invalid publish response.",
                502,
                "google_calendar_publish_invalid_response",
            )
        payload["external_calendar"] = {
            "provider": "google_calendar",
            "mode": "oauth_live",
            "status": "published",
            "calendar_id": calendar_id,
            "account_email": account_email,
            "external_event_id": external_event_id,
            "published_at": published_at,
            "html_link": str(published_event.get("htmlLink") or "").strip() or None,
        }
    else:
        payload["external_calendar"] = {
            "provider": "google_calendar",
            "mode": "local_stub",
            "status": "published",
            "calendar_id": calendar_id,
            "account_email": account_email,
            "external_event_id": f"gcal-stub-{row.id}",
            "published_at": published_at,
        }
    row.payload_json = payload
    db.commit()
    db.refresh(row)
    write_log(
        db,
        severity="info",
        stage="calendar_publish_succeeded",
        message=(
            "Schedule block published to Google Calendar"
            if auth_state == "oauth_connected"
            else "Schedule block published to Google Calendar via local stub"
        ),
        related_ids={
            "schedule_block_id": row.id,
            "work_item_id": row.work_item_id,
            "connector_instance_id": GOOGLE_CALENDAR_INSTANCE_ID,
        },
        details={
            "connector_id": "google_calendar",
            "calendar_id": calendar_id,
            "account_email": account_email,
            "external_event_id": payload["external_calendar"]["external_event_id"],
            "mode": payload["external_calendar"]["mode"],
        },
    )
    return _serialize_schedule_block(row)


@router.post("/schedule-blocks/{block_id}/unpublish", response_model=ScheduleBlock)
def unpublish_schedule_block(block_id: str, db: Session = Depends(get_db)) -> ScheduleBlock:
    row = db.get(ScheduleBlockModel, block_id)
    if row is None:
        raise TaskOSError(f"Schedule block not found: {block_id}", 404, "schedule_block_not_found")

    payload = _payload_dict(row.payload_json)
    current_state = _google_calendar_publish_state(payload)
    if current_state is None:
        return _serialize_schedule_block(row)

    external_event_id = str(current_state.get("external_event_id") or "")
    calendar_id = str(current_state.get("calendar_id") or "").strip() or "primary"
    if (
        str(current_state.get("mode") or "").strip() == "oauth_live"
        and external_event_id
    ):
        delete_google_calendar_event(
            db,
            calendar_id=calendar_id,
            event_id=external_event_id,
        )
    payload.pop("external_calendar", None)
    row.payload_json = payload
    db.commit()
    db.refresh(row)
    write_log(
        db,
        severity="info",
        stage="calendar_publish_removed",
        message=(
            "Published Google Calendar event removed from schedule block"
            if str(current_state.get("mode") or "").strip() == "oauth_live"
            else "Published Google Calendar placeholder removed from schedule block"
        ),
        related_ids={
            "schedule_block_id": row.id,
            "work_item_id": row.work_item_id,
            "connector_instance_id": GOOGLE_CALENDAR_INSTANCE_ID,
        },
        details={
            "connector_id": "google_calendar",
            "external_event_id": external_event_id,
            "calendar_id": calendar_id,
            "mode": current_state.get("mode"),
        },
    )
    return _serialize_schedule_block(row)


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
