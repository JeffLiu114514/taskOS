from __future__ import annotations

from datetime import datetime
from uuid import uuid4

from sqlalchemy.orm import Session

from app.db.models import LogEventModel
from app.domain.schemas import DebugBundleExport, LogEvent
from app.logs.redaction import redact_value


def write_log(
    db: Session,
    *,
    severity: str,
    stage: str,
    message: str,
    related_ids: dict[str, str | None] | None = None,
    details: dict | None = None,
) -> LogEvent:
    row = LogEventModel(
        id=str(uuid4()),
        timestamp=datetime.utcnow(),
        severity=severity,
        stage=stage,
        message=message,
        related_ids_json=related_ids or {},
        details_json=redact_value(details or {}),
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return _serialize_log(row)


def list_logs(
    db: Session,
    *,
    severity: str | None = None,
    stage: str | None = None,
    connector_id: str | None = None,
    related_id: str | None = None,
    since: datetime | None = None,
    until: datetime | None = None,
) -> list[LogEvent]:
    query = db.query(LogEventModel).order_by(LogEventModel.timestamp.desc())
    if severity:
        query = query.filter(LogEventModel.severity == severity)
    if stage:
        query = query.filter(LogEventModel.stage == stage)
    if since:
        query = query.filter(LogEventModel.timestamp >= since)
    if until:
        query = query.filter(LogEventModel.timestamp <= until)

    rows = query.limit(500).all()
    events = [_serialize_log(row) for row in rows]
    if connector_id:
        events = [event for event in events if _extract_connector_id(event) == connector_id]
    if related_id:
        events = [event for event in events if related_id in {value for value in event.related_ids.values() if value}]
    return events[:200]


def export_debug_bundle(
    db: Session,
    *,
    severity: str | None = None,
    stage: str | None = None,
    connector_id: str | None = None,
    related_id: str | None = None,
    since: datetime | None = None,
    until: datetime | None = None,
) -> DebugBundleExport:
    from app.connectors.service import list_connector_status

    logs = list_logs(
        db,
        severity=severity,
        stage=stage,
        connector_id=connector_id,
        related_id=related_id,
        since=since,
        until=until,
    )
    statuses = list_connector_status(db)
    if connector_id:
        statuses = [status for status in statuses if status.connector_id == connector_id]

    filters: dict[str, str] = {}
    if severity:
        filters['severity'] = severity
    if stage:
        filters['stage'] = stage
    if connector_id:
        filters['connector_id'] = connector_id
    if related_id:
        filters['related_id'] = related_id
    if since:
        filters['since'] = since.isoformat()
    if until:
        filters['until'] = until.isoformat()

    return DebugBundleExport(
        exported_at=datetime.utcnow(),
        filters=filters,
        logs=[
            LogEvent(
                id=event.id,
                timestamp=event.timestamp,
                severity=event.severity,
                stage=event.stage,
                message=event.message,
                related_ids=event.related_ids,
                details_json=redact_value(event.details_json),
            )
            for event in logs
        ],
        connector_status=statuses,
    )


def _serialize_log(row: LogEventModel) -> LogEvent:
    return LogEvent(
        id=row.id,
        timestamp=row.timestamp,
        severity=row.severity,
        stage=row.stage,
        message=row.message,
        related_ids=row.related_ids_json,
        details_json=row.details_json,
    )


def _extract_connector_id(event: LogEvent) -> str | None:
    details_value = event.details_json.get('connector_id')
    if isinstance(details_value, str) and details_value:
        return details_value

    related_connector = event.related_ids.get('connector_id')
    if related_connector:
        return related_connector

    instance_id = event.related_ids.get('connector_instance_id')
    if instance_id:
        return instance_id.split(':', 1)[0]
    return None
