from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.errors import TaskOSError
from app.db.session import get_db
from app.domain.schemas import DebugBundleExport, LogEvent
from app.logs.service import export_debug_bundle, list_logs, write_log

router = APIRouter(prefix="/logs", tags=["logs"])


@router.get("", response_model=list[LogEvent])
def get_logs(
    severity: str | None = Query(default=None),
    stage: str | None = Query(default=None),
    connector_id: str | None = Query(default=None),
    related_id: str | None = Query(default=None),
    since: str | None = Query(default=None),
    until: str | None = Query(default=None),
    db: Session = Depends(get_db),
) -> list[LogEvent]:
    return list_logs(
        db,
        severity=severity,
        stage=stage,
        connector_id=connector_id,
        related_id=related_id,
        since=_parse_datetime(since),
        until=_parse_datetime(until),
    )


@router.get("/export", response_model=DebugBundleExport)
def get_logs_export(
    severity: str | None = Query(default=None),
    stage: str | None = Query(default=None),
    connector_id: str | None = Query(default=None),
    related_id: str | None = Query(default=None),
    since: str | None = Query(default=None),
    until: str | None = Query(default=None),
    db: Session = Depends(get_db),
) -> DebugBundleExport:
    return export_debug_bundle(
        db,
        severity=severity,
        stage=stage,
        connector_id=connector_id,
        related_id=related_id,
        since=_parse_datetime(since),
        until=_parse_datetime(until),
    )


@router.post("/dev-test", response_model=LogEvent)
def create_dev_log(db: Session = Depends(get_db)) -> LogEvent:
    return write_log(
        db,
        severity="info",
        stage="dev_test",
        message="Dev log inserted",
        details={"status": "ok"},
    )


def _parse_datetime(value: str | None) -> datetime | None:
    if not value:
        return None
    normalized = value.replace('Z', '+00:00')
    try:
        parsed = datetime.fromisoformat(normalized)
    except ValueError as exc:
        raise TaskOSError(f'Invalid datetime filter: {value}', 400, 'invalid_datetime_filter') from exc
    if parsed.tzinfo is not None:
        parsed = parsed.astimezone(timezone.utc).replace(tzinfo=None)
    return parsed
