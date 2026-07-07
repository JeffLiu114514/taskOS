from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse
from sqlalchemy.orm import Session

from app.connectors.service import (
    connect_connector,
    disconnect_connector,
    finish_gmail_oauth_session,
    finish_google_calendar_oauth_session,
    get_gmail_oauth_session_status,
    get_google_calendar_oauth_session_status,
    handle_gmail_oauth_callback,
    handle_google_calendar_oauth_callback,
    list_connector_instances,
    list_connector_manifests,
    list_connector_status,
    start_gmail_oauth_session,
    start_google_calendar_oauth_session,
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
    GmailOAuthFinishRequest,
    GmailOAuthSessionStatus,
    GmailOAuthStartRequest,
    GmailOAuthStartResponse,
    GoogleCalendarOAuthFinishRequest,
    GoogleCalendarOAuthSessionStatus,
    GoogleCalendarOAuthStartRequest,
    GoogleCalendarOAuthStartResponse,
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


@router.post("/gmail/oauth/start", response_model=GmailOAuthStartResponse)
def start_gmail_oauth(
    body: GmailOAuthStartRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> GmailOAuthStartResponse:
    return start_gmail_oauth_session(db, body, base_url=str(request.base_url))


@router.get("/gmail/oauth/sessions/{session_id}", response_model=GmailOAuthSessionStatus)
def gmail_oauth_status(session_id: str) -> GmailOAuthSessionStatus:
    return get_gmail_oauth_session_status(session_id)


@router.post(
    "/gmail/oauth/sessions/{session_id}/finish",
    response_model=ConnectorConnectionResult,
)
def finish_gmail_oauth(
    session_id: str,
    body: GmailOAuthFinishRequest,
    db: Session = Depends(get_db),
) -> ConnectorConnectionResult:
    return finish_gmail_oauth_session(db, session_id, code=body.code)


@router.get("/gmail/oauth/callback", response_class=HTMLResponse)
def gmail_oauth_callback(
    state: str | None = None,
    code: str | None = None,
    error: str | None = None,
    db: Session = Depends(get_db),
) -> HTMLResponse:
    return HTMLResponse(handle_gmail_oauth_callback(db, code=code, state=state, error=error))


@router.post("/gmail/disconnect", response_model=ConnectorConnectionResult)
def disconnect_gmail(db: Session = Depends(get_db)) -> ConnectorConnectionResult:
    return disconnect_connector(db, "gmail")


@router.post("/google-calendar/connect", response_model=ConnectorConnectionResult)
def connect_google_calendar(
    body: ConnectorConnectionRequest | None = None,
    db: Session = Depends(get_db),
) -> ConnectorConnectionResult:
    return connect_connector(db, "google_calendar", body)


@router.post(
    "/google-calendar/oauth/start",
    response_model=GoogleCalendarOAuthStartResponse,
)
def start_google_calendar_oauth(
    body: GoogleCalendarOAuthStartRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> GoogleCalendarOAuthStartResponse:
    return start_google_calendar_oauth_session(db, body, base_url=str(request.base_url))


@router.get(
    "/google-calendar/oauth/sessions/{session_id}",
    response_model=GoogleCalendarOAuthSessionStatus,
)
def google_calendar_oauth_status(session_id: str) -> GoogleCalendarOAuthSessionStatus:
    return get_google_calendar_oauth_session_status(session_id)


@router.post(
    "/google-calendar/oauth/sessions/{session_id}/finish",
    response_model=ConnectorConnectionResult,
)
def finish_google_calendar_oauth(
    session_id: str,
    body: GoogleCalendarOAuthFinishRequest,
    db: Session = Depends(get_db),
) -> ConnectorConnectionResult:
    return finish_google_calendar_oauth_session(db, session_id, code=body.code)


@router.get("/google-calendar/oauth/callback", response_class=HTMLResponse)
def google_calendar_oauth_callback(
    state: str | None = None,
    code: str | None = None,
    error: str | None = None,
    db: Session = Depends(get_db),
) -> HTMLResponse:
    return HTMLResponse(
        handle_google_calendar_oauth_callback(db, code=code, state=state, error=error)
    )


@router.post("/google-calendar/disconnect", response_model=ConnectorConnectionResult)
def disconnect_google_calendar(db: Session = Depends(get_db)) -> ConnectorConnectionResult:
    return disconnect_connector(db, "google_calendar")
