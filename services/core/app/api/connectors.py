from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.connectors.service import (
    connect_connector,
    disconnect_connector,
    list_connector_instances,
    list_connector_manifests,
    list_connector_status,
    sync_connector_instance,
    update_connector_instance,
)
from app.db.session import get_db
from app.domain.schemas import (
    ConnectorConnectionRequest,
    ConnectorConnectionResult,
    ConnectorInstance,
    ConnectorInstanceUpdateRequest,
    ConnectorManifest,
    ConnectorStatus,
    ConnectorSyncResult,
)

router = APIRouter(prefix="/connectors", tags=["connectors"])


@router.get("/manifests", response_model=list[ConnectorManifest])
def manifests() -> list[ConnectorManifest]:
    return list_connector_manifests()


@router.get("/status", response_model=list[ConnectorStatus])
def status(db: Session = Depends(get_db)) -> list[ConnectorStatus]:
    return list_connector_status(db)


@router.get("/instances", response_model=list[ConnectorInstance])
def instances(db: Session = Depends(get_db)) -> list[ConnectorInstance]:
    return list_connector_instances(db)


@router.patch("/instances/{instance_id}", response_model=ConnectorInstance)
def patch_instance(
    instance_id: str,
    body: ConnectorInstanceUpdateRequest,
    db: Session = Depends(get_db),
) -> ConnectorInstance:
    return update_connector_instance(db, instance_id, body)


@router.post("/instances/{instance_id}/sync-now", response_model=ConnectorSyncResult)
def sync_now(instance_id: str, db: Session = Depends(get_db)) -> ConnectorSyncResult:
    return sync_connector_instance(db, instance_id)


@router.post("/gmail/connect", response_model=ConnectorConnectionResult)
def connect_gmail(
    body: ConnectorConnectionRequest | None = None,
    db: Session = Depends(get_db),
) -> ConnectorConnectionResult:
    return connect_connector(db, "gmail", body)


@router.post("/gmail/disconnect", response_model=ConnectorConnectionResult)
def disconnect_gmail(db: Session = Depends(get_db)) -> ConnectorConnectionResult:
    return disconnect_connector(db, "gmail")


@router.post("/google-calendar/connect", response_model=ConnectorConnectionResult)
def connect_google_calendar(
    body: ConnectorConnectionRequest | None = None,
    db: Session = Depends(get_db),
) -> ConnectorConnectionResult:
    return connect_connector(db, "google_calendar", body)


@router.post("/google-calendar/disconnect", response_model=ConnectorConnectionResult)
def disconnect_google_calendar(db: Session = Depends(get_db)) -> ConnectorConnectionResult:
    return disconnect_connector(db, "google_calendar")
