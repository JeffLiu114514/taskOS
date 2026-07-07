from __future__ import annotations

from datetime import datetime

from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

from app.connectors.manifests import CONNECTOR_MANIFESTS, DEFAULT_CONNECTOR_INSTANCES
from app.core.errors import TaskOSError
from app.db.models import ConnectorInstanceModel, SettingModel
from app.domain.schemas import (
    ConnectorConnectionRequest,
    ConnectorConnectionResult,
    ConnectorInstance,
    ConnectorInstanceUpdateRequest,
    ConnectorManifest,
    ConnectorStatus,
    ConnectorSyncResult,
)
from app.logs.service import write_log
from app.settings.service import ensure_default_settings

CONNECTOR_INSTANCE_IDS = {
    "gmail": "gmail:personal",
    "google_calendar": "google_calendar:primary",
}
CONNECTOR_SOURCE_PREFIXES = {
    "gmail:personal": "sources.gmail.personal",
    "google_calendar:primary": "sources.google_calendar.primary",
}
DEFAULT_SOURCE_EMAILS = {
    "gmail": "local-placeholder@gmail.local",
    "google_calendar": "local-calendar@taskos.local",
}


def list_connector_manifests() -> list[ConnectorManifest]:
    return [ConnectorManifest.model_validate(item) for item in CONNECTOR_MANIFESTS]


def ensure_connector_instances(db: Session) -> None:
    payloads = [
        {
            "id": payload["id"],
            "connector_id": payload["connector_id"],
            "account_label": payload["account_label"],
            "enabled": payload["enabled"],
            "polling_interval_min": payload["polling_interval_min"],
            "last_sync_at": None,
            "last_error": None,
            "updated_at": datetime.utcnow(),
        }
        for payload in DEFAULT_CONNECTOR_INSTANCES
    ]
    if not payloads:
        return
    statement = sqlite_insert(ConnectorInstanceModel).values(payloads)
    statement = statement.on_conflict_do_nothing(index_elements=["id"])
    db.execute(statement)
    db.commit()


def list_connector_instances(db: Session) -> list[ConnectorInstance]:
    ensure_connector_instances(db)
    rows = (
        db.query(ConnectorInstanceModel)
        .order_by(ConnectorInstanceModel.connector_id.asc(), ConnectorInstanceModel.account_label.asc())
        .all()
    )
    return [_serialize_instance(row) for row in rows]


def list_connector_status(db: Session) -> list[ConnectorStatus]:
    ensure_connector_instances(db)
    instances = list_connector_instances(db)
    by_connector: dict[str, list[ConnectorInstance]] = {}
    for instance in instances:
        by_connector.setdefault(instance.connector_id, []).append(instance)

    statuses: list[ConnectorStatus] = []
    for manifest in list_connector_manifests():
        related = by_connector.get(manifest.connector_id, [])
        if any(item.last_error for item in related):
            status_value = "error"
        elif any(item.enabled for item in related):
            status_value = "enabled"
        else:
            status_value = "disabled"
        last_sync_at = max((item.last_sync_at for item in related if item.last_sync_at), default=None)
        last_error = next((item.last_error for item in related if item.last_error), None)
        statuses.append(
            ConnectorStatus(
                connector_id=manifest.connector_id,
                display_name=manifest.display_name,
                status=status_value,
                last_sync_at=last_sync_at,
                last_error=last_error,
            )
        )
    return statuses


def update_connector_instance(
    db: Session,
    instance_id: str,
    body: ConnectorInstanceUpdateRequest,
) -> ConnectorInstance:
    ensure_connector_instances(db)
    row = db.get(ConnectorInstanceModel, instance_id)
    if row is None:
        raise TaskOSError(f"Unknown connector instance: {instance_id}", 404, "unknown_connector_instance")
    if body.enabled is not None:
        row.enabled = body.enabled
        row.last_error = None
    if body.polling_interval_min is not None:
        if body.polling_interval_min <= 0:
            raise TaskOSError("Polling interval must be positive", 400, "invalid_polling_interval")
        row.polling_interval_min = body.polling_interval_min
    row.updated_at = datetime.utcnow()
    db.commit()
    db.refresh(row)
    return _serialize_instance(row)


def connect_connector(
    db: Session,
    connector_id: str,
    body: ConnectorConnectionRequest | None = None,
) -> ConnectorConnectionResult:
    ensure_default_settings(db)
    ensure_connector_instances(db)
    row = _get_default_instance(db, connector_id)
    prefix = _get_source_prefix(row.id)
    account_email = (body.account_email.strip() if body and body.account_email else "") or DEFAULT_SOURCE_EMAILS[connector_id]
    _upsert_setting(db, f"{prefix}.auth_state", "stub_connected")
    _upsert_setting(db, f"{prefix}.account_email", account_email)
    row.enabled = True
    row.last_error = None
    row.updated_at = datetime.utcnow()
    db.commit()
    db.refresh(row)
    write_log(
        db,
        severity="info",
        stage="connector_auth_connected",
        message="Connector connected via local stub flow",
        related_ids={"connector_instance_id": row.id},
        details={"connector_id": row.connector_id, "account_email": account_email},
    )
    return ConnectorConnectionResult(
        instance=_serialize_instance(row),
        auth_state="stub_connected",
        account_email=account_email,
        message="Local placeholder connected. Real OAuth is not configured in this build.",
    )


def disconnect_connector(db: Session, connector_id: str) -> ConnectorConnectionResult:
    ensure_default_settings(db)
    ensure_connector_instances(db)
    row = _get_default_instance(db, connector_id)
    prefix = _get_source_prefix(row.id)
    _upsert_setting(db, f"{prefix}.auth_state", "disconnected")
    _upsert_setting(db, f"{prefix}.account_email", "")
    row.enabled = False
    row.last_error = None
    row.updated_at = datetime.utcnow()
    db.commit()
    db.refresh(row)
    write_log(
        db,
        severity="info",
        stage="connector_auth_disconnected",
        message="Connector disconnected",
        related_ids={"connector_instance_id": row.id},
        details={"connector_id": row.connector_id},
    )
    return ConnectorConnectionResult(
        instance=_serialize_instance(row),
        auth_state="disconnected",
        account_email=None,
        message="Connector disconnected. Real OAuth tokens were never created in this local stub flow.",
    )


def sync_connector_instance(db: Session, instance_id: str) -> ConnectorSyncResult:
    ensure_connector_instances(db)
    row = db.get(ConnectorInstanceModel, instance_id)
    if row is None:
        raise TaskOSError(f"Unknown connector instance: {instance_id}", 404, "unknown_connector_instance")

    write_log(
        db,
        severity="info",
        stage="connector_polling_started",
        message="Connector sync started",
        related_ids={"connector_instance_id": row.id},
        details={"connector_id": row.connector_id},
    )

    row.last_sync_at = datetime.utcnow()
    row.updated_at = datetime.utcnow()

    if not row.enabled:
        row.last_error = "Connector is disabled. Enable it before running sync-now."
        db.commit()
        db.refresh(row)
        write_log(
            db,
            severity="warning",
            stage="connector_polling_failed",
            message="Connector sync skipped because the connector is disabled",
            related_ids={"connector_instance_id": row.id},
            details={"connector_id": row.connector_id},
        )
        return ConnectorSyncResult(
            instance=_serialize_instance(row),
            outcome="error",
            message=row.last_error,
        )

    if row.connector_id == "manual":
        row.last_error = None
        db.commit()
        db.refresh(row)
        write_log(
            db,
            severity="info",
            stage="connector_polling_completed",
            message="Manual source sync completed without polling",
            related_ids={"connector_instance_id": row.id},
            details={"connector_id": row.connector_id},
        )
        return ConnectorSyncResult(
            instance=_serialize_instance(row),
            outcome="noop",
            message="Manual source does not require polling.",
        )

    row.last_error = "OAuth connection not configured yet."
    db.commit()
    db.refresh(row)
    write_log(
        db,
        severity="warning",
        stage="connector_polling_failed",
        message="Connector sync failed because the connector is not configured",
        related_ids={"connector_instance_id": row.id},
        details={"connector_id": row.connector_id},
    )
    return ConnectorSyncResult(
        instance=_serialize_instance(row),
        outcome="error",
        message=row.last_error,
    )


def _get_default_instance(db: Session, connector_id: str) -> ConnectorInstanceModel:
    instance_id = CONNECTOR_INSTANCE_IDS.get(connector_id)
    if not instance_id:
        raise TaskOSError(f"Connector does not support connect/disconnect: {connector_id}", 400, "unsupported_connector_auth")
    row = db.get(ConnectorInstanceModel, instance_id)
    if row is None:
        raise TaskOSError(f"Unknown connector instance: {instance_id}", 404, "unknown_connector_instance")
    return row


def _get_source_prefix(instance_id: str) -> str:
    prefix = CONNECTOR_SOURCE_PREFIXES.get(instance_id)
    if not prefix:
        raise TaskOSError(f"Unsupported connector source: {instance_id}", 400, "unsupported_connector_source")
    return prefix


def _upsert_setting(db: Session, key: str, value: object) -> None:
    row = db.get(SettingModel, key)
    if row is None:
        db.add(SettingModel(key=key, value_json=value, updated_at=datetime.utcnow()))
    else:
        row.value_json = value
        row.updated_at = datetime.utcnow()


def _serialize_instance(row: ConnectorInstanceModel) -> ConnectorInstance:
    return ConnectorInstance(
        id=row.id,
        connector_id=row.connector_id,
        account_label=row.account_label,
        enabled=row.enabled,
        polling_interval_min=row.polling_interval_min,
        last_sync_at=row.last_sync_at,
        last_error=row.last_error,
    )
