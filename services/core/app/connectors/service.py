from __future__ import annotations

import base64
import hashlib
import html
import json
import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta
from email.utils import parseaddr, parsedate_to_datetime
from urllib.parse import quote, urlencode
from uuid import uuid4

import httpx
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

from app.connectors.manifests import CONNECTOR_MANIFESTS, DEFAULT_CONNECTOR_INSTANCES
from app.core.errors import TaskOSError
from app.db.models import (
    CanonicalInputModel,
    ConfirmedWorkItemModel,
    ConnectorInstanceModel,
    SettingModel,
    WorkItemDraftModel,
)
from app.domain.schemas import (
    CanonicalInput,
    ConnectorConnectionRequest,
    ConnectorConnectionResult,
    ConnectorInstance,
    ConnectorInstanceUpdateRequest,
    ConnectorManifest,
    ConnectorStatus,
    ConnectorSyncResult,
    DurationEstimate,
    GmailOAuthSessionStatus,
    GmailOAuthStartRequest,
    GmailOAuthStartResponse,
    GoogleCalendarOAuthSessionStatus,
    GoogleCalendarOAuthStartRequest,
    GoogleCalendarOAuthStartResponse,
    ValueWithConfidence,
    WorkItemDraft,
)
from app.logs.service import write_log
from app.security.secret_store import SecretReference, get_secret_store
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
GMAIL_CONNECTOR_ID = "gmail"
GMAIL_INSTANCE_ID = "gmail:personal"
GMAIL_SOURCE_PREFIX = "sources.gmail.personal"
GOOGLE_CALENDAR_CONNECTOR_ID = "google_calendar"
GOOGLE_CALENDAR_INSTANCE_ID = "google_calendar:primary"
GOOGLE_CALENDAR_SOURCE_PREFIX = "sources.google_calendar.primary"
GMAIL_OAUTH_SCOPE = "https://www.googleapis.com/auth/gmail.readonly"
GMAIL_OAUTH_AUTHORIZE_URL = "https://accounts.google.com/o/oauth2/v2/auth"
GMAIL_OAUTH_TOKEN_URL = "https://oauth2.googleapis.com/token"
GMAIL_PROFILE_URL = "https://gmail.googleapis.com/gmail/v1/users/me/profile"
GMAIL_OAUTH_SESSION_TTL = timedelta(minutes=15)
GMAIL_SECRET_NAMESPACE = "gmail.oauth"
GOOGLE_CALENDAR_OAUTH_SCOPE = " ".join(
    [
        "https://www.googleapis.com/auth/calendar.readonly",
        "https://www.googleapis.com/auth/calendar.events",
    ]
)
GOOGLE_CALENDAR_OAUTH_AUTHORIZE_URL = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_CALENDAR_OAUTH_TOKEN_URL = "https://oauth2.googleapis.com/token"
GOOGLE_CALENDAR_CALENDAR_LIST_URL = (
    "https://www.googleapis.com/calendar/v3/users/me/calendarList"
)
GOOGLE_CALENDAR_EVENTS_BASE_URL = "https://www.googleapis.com/calendar/v3/calendars"
GOOGLE_CALENDAR_SECRET_NAMESPACE = "google_calendar.oauth"


@dataclass
class GmailStubMessage:
    external_message_id: str
    thread_id: str
    label: str
    subject: str
    task_title: str
    sender_name: str
    sender_email: str
    received_at: datetime
    deadline_at: datetime
    deep_link: str
    raw_text: str
    normalized_text: str
    provider_revision: str
    previous_messages: list[dict[str, str]]
    priority_score: int


@dataclass
class GoogleCalendarStubItem:
    external_event_id: str
    calendar_id: str
    title: str
    start_at: datetime
    end_at: datetime
    deep_link: str
    raw_text: str
    provider_revision: str


@dataclass
class GmailOAuthSession:
    session_id: str
    state: str
    client_id: str
    client_secret: str | None
    login_hint: str | None
    redirect_uri: str
    code_verifier: str
    authorize_url: str
    created_at: datetime
    status: str = "pending_user"
    account_email: str | None = None
    error_message: str | None = None

    @property
    def expires_at(self) -> datetime:
        return self.created_at + GMAIL_OAUTH_SESSION_TTL


_GMAIL_OAUTH_SESSIONS: dict[str, GmailOAuthSession] = {}
_GMAIL_OAUTH_SESSION_IDS_BY_STATE: dict[str, str] = {}


@dataclass
class GoogleCalendarOAuthSession:
    session_id: str
    state: str
    client_id: str
    client_secret: str | None
    login_hint: str | None
    redirect_uri: str
    code_verifier: str
    authorize_url: str
    created_at: datetime
    status: str = "pending_user"
    account_email: str | None = None
    error_message: str | None = None

    @property
    def expires_at(self) -> datetime:
        return self.created_at + GMAIL_OAUTH_SESSION_TTL


_GOOGLE_CALENDAR_OAUTH_SESSIONS: dict[str, GoogleCalendarOAuthSession] = {}
_GOOGLE_CALENDAR_OAUTH_SESSION_IDS_BY_STATE: dict[str, str] = {}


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
        .order_by(
            ConnectorInstanceModel.connector_id.asc(), ConnectorInstanceModel.account_label.asc()
        )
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
        last_sync_at = max(
            (item.last_sync_at for item in related if item.last_sync_at), default=None
        )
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
        raise TaskOSError(
            f"Unknown connector instance: {instance_id}", 404, "unknown_connector_instance"
        )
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


def start_gmail_oauth_session(
    db: Session,
    body: GmailOAuthStartRequest,
    *,
    base_url: str,
) -> GmailOAuthStartResponse:
    ensure_default_settings(db)
    ensure_connector_instances(db)
    client_id = body.client_id.strip()
    if not client_id:
        raise TaskOSError(
            "Gmail OAuth client ID is required.",
            400,
            "gmail_oauth_client_id_required",
        )

    row = _get_default_instance(db, GMAIL_CONNECTOR_ID)
    code_verifier = _generate_pkce_code_verifier()
    code_challenge = _generate_pkce_code_challenge(code_verifier)
    session_id = str(uuid4())
    state = secrets.token_urlsafe(24)
    redirect_uri = f"{base_url.rstrip('/')}/connectors/gmail/oauth/callback"
    authorize_params = {
        "client_id": client_id,
        "redirect_uri": redirect_uri,
        "response_type": "code",
        "scope": GMAIL_OAUTH_SCOPE,
        "access_type": "offline",
        "prompt": "consent",
        "code_challenge": code_challenge,
        "code_challenge_method": "S256",
        "state": state,
    }
    if body.login_hint:
        authorize_params["login_hint"] = body.login_hint.strip()
    authorize_url = f"{GMAIL_OAUTH_AUTHORIZE_URL}?{urlencode(authorize_params)}"
    session = GmailOAuthSession(
        session_id=session_id,
        state=state,
        client_id=client_id,
        client_secret=body.client_secret.strip() if body.client_secret else None,
        login_hint=body.login_hint.strip() if body.login_hint else None,
        redirect_uri=redirect_uri,
        code_verifier=code_verifier,
        authorize_url=authorize_url,
        created_at=datetime.utcnow(),
    )
    _GMAIL_OAUTH_SESSIONS[session_id] = session
    _GMAIL_OAUTH_SESSION_IDS_BY_STATE[state] = session_id
    _upsert_setting(db, f"{GMAIL_SOURCE_PREFIX}.oauth_client_id", client_id)
    write_log(
        db,
        severity="info",
        stage="connector_auth_started",
        message="Gmail OAuth flow started",
        related_ids={"connector_instance_id": row.id},
        details={"connector_id": row.connector_id, "redirect_uri": redirect_uri},
    )
    return GmailOAuthStartResponse(
        auth_session_id=session.session_id,
        authorize_url=session.authorize_url,
        redirect_uri=session.redirect_uri,
        expires_at=session.expires_at,
    )


def get_gmail_oauth_session_status(session_id: str) -> GmailOAuthSessionStatus:
    session = _require_gmail_oauth_session(session_id)
    return GmailOAuthSessionStatus(
        auth_session_id=session.session_id,
        status=session.status,
        authorize_url=session.authorize_url,
        redirect_uri=session.redirect_uri,
        expires_at=session.expires_at,
        account_email=session.account_email,
        error_message=session.error_message,
    )


def finish_gmail_oauth_session(
    db: Session,
    session_id: str,
    *,
    code: str,
) -> ConnectorConnectionResult:
    ensure_default_settings(db)
    ensure_connector_instances(db)
    session = _require_gmail_oauth_session(session_id)
    if session.expires_at < datetime.utcnow():
        session.status = "error"
        session.error_message = "This Gmail OAuth session expired. Start a new one."
        raise TaskOSError(session.error_message, 400, "gmail_oauth_session_expired")

    token_bundle = _exchange_gmail_authorization_code(session, code.strip())
    if not str(token_bundle.get("refresh_token") or "").strip():
        existing_bundle = _load_gmail_secret_bundle(db)
        if existing_bundle is not None:
            token_bundle["refresh_token"] = str(existing_bundle.get("refresh_token") or "").strip()
    if not str(token_bundle.get("refresh_token") or "").strip():
        raise TaskOSError(
            (
                "Gmail OAuth completed but no refresh token was returned. "
                "Reconnect with consent again."
            ),
            502,
            "gmail_oauth_missing_refresh_token",
        )
    profile = _fetch_gmail_profile(token_bundle["access_token"])
    account_email = str(profile.get("emailAddress") or "").strip()
    if not account_email:
        raise TaskOSError(
            "Gmail OAuth completed but no account email was returned.",
            502,
            "gmail_profile_missing_email",
        )

    token_bundle["account_email"] = account_email
    token_bundle["history_id"] = str(profile.get("historyId") or "")
    ref = _store_gmail_secret_bundle(db, token_bundle)

    row = _get_default_instance(db, GMAIL_CONNECTOR_ID)
    _upsert_setting(db, f"{GMAIL_SOURCE_PREFIX}.auth_state", "oauth_connected")
    _upsert_setting(db, f"{GMAIL_SOURCE_PREFIX}.account_email", account_email)
    _upsert_setting(db, f"{GMAIL_SOURCE_PREFIX}.secret_ref", ref.model_dump())
    _upsert_setting(db, f"{GMAIL_SOURCE_PREFIX}.last_history_id", token_bundle["history_id"])
    row.enabled = True
    row.last_error = None
    row.updated_at = datetime.utcnow()
    db.commit()
    db.refresh(row)

    session.status = "connected"
    session.account_email = account_email
    session.error_message = None
    _GMAIL_OAUTH_SESSION_IDS_BY_STATE.pop(session.state, None)
    session.client_secret = None
    session.code_verifier = ""

    write_log(
        db,
        severity="info",
        stage="connector_auth_connected",
        message="Connector connected via Gmail OAuth",
        related_ids={"connector_instance_id": row.id},
        details={
            "connector_id": row.connector_id,
            "account_email": account_email,
            "auth_mode": "oauth_localhost",
        },
    )
    return ConnectorConnectionResult(
        instance=_serialize_instance(row),
        auth_state="oauth_connected",
        account_email=account_email,
        message="Gmail OAuth connected. Sync now will use the live mailbox.",
    )


def handle_gmail_oauth_callback(
    db: Session,
    *,
    code: str | None,
    state: str | None,
    error: str | None,
) -> str:
    if not state:
        return _oauth_callback_html(
            "Gmail OAuth failed",
            "Missing OAuth state. Start the flow again.",
        )
    session_id = _GMAIL_OAUTH_SESSION_IDS_BY_STATE.get(state)
    if not session_id:
        return _oauth_callback_html(
            "Gmail OAuth failed",
            "The OAuth session could not be found. Start the flow again.",
        )
    session = _require_gmail_oauth_session(session_id)
    if error:
        session.status = "error"
        session.error_message = error
        return _oauth_callback_html("Gmail OAuth failed", error)
    if not code:
        session.status = "error"
        session.error_message = "Missing authorization code."
        return _oauth_callback_html("Gmail OAuth failed", session.error_message)
    try:
        result = finish_gmail_oauth_session(db, session_id, code=code)
    except TaskOSError as exc:
        session.status = "error"
        session.error_message = exc.message
        return _oauth_callback_html("Gmail OAuth failed", exc.message)
    return _oauth_callback_html(
        "Gmail OAuth connected",
        (
            f"{result.account_email or 'The account'} is now connected. "
            "You can close this window and return to TaskOS."
        ),
    )


def start_google_calendar_oauth_session(
    db: Session,
    body: GoogleCalendarOAuthStartRequest,
    *,
    base_url: str,
) -> GoogleCalendarOAuthStartResponse:
    ensure_default_settings(db)
    ensure_connector_instances(db)
    client_id = body.client_id.strip()
    if not client_id:
        raise TaskOSError(
            "Google Calendar OAuth client ID is required.",
            400,
            "google_calendar_oauth_client_id_required",
        )

    row = _get_default_instance(db, GOOGLE_CALENDAR_CONNECTOR_ID)
    code_verifier = _generate_pkce_code_verifier()
    code_challenge = _generate_pkce_code_challenge(code_verifier)
    session_id = str(uuid4())
    state = secrets.token_urlsafe(24)
    redirect_uri = f"{base_url.rstrip('/')}/connectors/google-calendar/oauth/callback"
    authorize_params = {
        "client_id": client_id,
        "redirect_uri": redirect_uri,
        "response_type": "code",
        "scope": GOOGLE_CALENDAR_OAUTH_SCOPE,
        "access_type": "offline",
        "prompt": "consent",
        "code_challenge": code_challenge,
        "code_challenge_method": "S256",
        "state": state,
    }
    if body.login_hint:
        authorize_params["login_hint"] = body.login_hint.strip()
    authorize_url = f"{GOOGLE_CALENDAR_OAUTH_AUTHORIZE_URL}?{urlencode(authorize_params)}"
    session = GoogleCalendarOAuthSession(
        session_id=session_id,
        state=state,
        client_id=client_id,
        client_secret=body.client_secret.strip() if body.client_secret else None,
        login_hint=body.login_hint.strip() if body.login_hint else None,
        redirect_uri=redirect_uri,
        code_verifier=code_verifier,
        authorize_url=authorize_url,
        created_at=datetime.utcnow(),
    )
    _GOOGLE_CALENDAR_OAUTH_SESSIONS[session_id] = session
    _GOOGLE_CALENDAR_OAUTH_SESSION_IDS_BY_STATE[state] = session_id
    _upsert_setting(db, f"{GOOGLE_CALENDAR_SOURCE_PREFIX}.oauth_client_id", client_id)
    write_log(
        db,
        severity="info",
        stage="connector_auth_started",
        message="Google Calendar OAuth flow started",
        related_ids={"connector_instance_id": row.id},
        details={"connector_id": row.connector_id, "redirect_uri": redirect_uri},
    )
    return GoogleCalendarOAuthStartResponse(
        auth_session_id=session.session_id,
        authorize_url=session.authorize_url,
        redirect_uri=session.redirect_uri,
        expires_at=session.expires_at,
    )


def get_google_calendar_oauth_session_status(
    session_id: str,
) -> GoogleCalendarOAuthSessionStatus:
    session = _require_google_calendar_oauth_session(session_id)
    return GoogleCalendarOAuthSessionStatus(
        auth_session_id=session.session_id,
        status=session.status,
        authorize_url=session.authorize_url,
        redirect_uri=session.redirect_uri,
        expires_at=session.expires_at,
        account_email=session.account_email,
        error_message=session.error_message,
    )


def finish_google_calendar_oauth_session(
    db: Session,
    session_id: str,
    *,
    code: str,
) -> ConnectorConnectionResult:
    ensure_default_settings(db)
    ensure_connector_instances(db)
    session = _require_google_calendar_oauth_session(session_id)
    if session.expires_at < datetime.utcnow():
        session.status = "error"
        session.error_message = "This Google Calendar OAuth session expired. Start a new one."
        raise TaskOSError(
            session.error_message,
            400,
            "google_calendar_oauth_session_expired",
        )

    token_bundle = _exchange_google_calendar_authorization_code(session, code.strip())
    if not str(token_bundle.get("refresh_token") or "").strip():
        existing_bundle = _load_google_calendar_secret_bundle(db)
        if existing_bundle is not None:
            token_bundle["refresh_token"] = str(
                existing_bundle.get("refresh_token") or ""
            ).strip()
    if not str(token_bundle.get("refresh_token") or "").strip():
        raise TaskOSError(
            (
                "Google Calendar OAuth completed but no refresh token was returned. "
                "Reconnect with consent again."
            ),
            502,
            "google_calendar_oauth_missing_refresh_token",
        )

    calendars = _fetch_google_calendar_list(token_bundle["access_token"])
    account_email = _derive_google_calendar_account_email(calendars, session.login_hint)
    token_bundle["account_email"] = account_email
    ref = _store_google_calendar_secret_bundle(db, token_bundle)

    available_calendars = _serialize_google_calendar_list_entries(calendars)
    selected_defaults = [
        calendar["id"]
        for calendar in available_calendars
        if calendar.get("primary") is True
    ] or ["primary"]
    default_write_calendar = selected_defaults[0]

    row = _get_default_instance(db, GOOGLE_CALENDAR_CONNECTOR_ID)
    _upsert_setting(db, f"{GOOGLE_CALENDAR_SOURCE_PREFIX}.auth_state", "oauth_connected")
    _upsert_setting(db, f"{GOOGLE_CALENDAR_SOURCE_PREFIX}.account_email", account_email)
    _upsert_setting(db, f"{GOOGLE_CALENDAR_SOURCE_PREFIX}.secret_ref", ref.model_dump())
    _upsert_setting(
        db,
        f"{GOOGLE_CALENDAR_SOURCE_PREFIX}.available_calendars",
        available_calendars,
    )
    _upsert_setting(
        db,
        f"{GOOGLE_CALENDAR_SOURCE_PREFIX}.read_calendars",
        selected_defaults,
    )
    _upsert_setting(
        db,
        f"{GOOGLE_CALENDAR_SOURCE_PREFIX}.default_write_calendar",
        default_write_calendar,
    )
    row.enabled = True
    row.last_error = None
    row.updated_at = datetime.utcnow()
    db.commit()
    db.refresh(row)

    session.status = "connected"
    session.account_email = account_email
    session.error_message = None
    _GOOGLE_CALENDAR_OAUTH_SESSION_IDS_BY_STATE.pop(session.state, None)
    session.client_secret = None
    session.code_verifier = ""

    write_log(
        db,
        severity="info",
        stage="connector_auth_connected",
        message="Connector connected via Google Calendar OAuth",
        related_ids={"connector_instance_id": row.id},
        details={
            "connector_id": row.connector_id,
            "account_email": account_email,
            "auth_mode": "oauth_localhost",
            "available_calendars": len(available_calendars),
        },
    )
    return ConnectorConnectionResult(
        instance=_serialize_instance(row),
        auth_state="oauth_connected",
        account_email=account_email,
        message="Google Calendar OAuth connected. Sync now will use the live calendars.",
    )


def handle_google_calendar_oauth_callback(
    db: Session,
    *,
    code: str | None,
    state: str | None,
    error: str | None,
) -> str:
    if not state:
        return _oauth_callback_html(
            "Google Calendar OAuth failed",
            "Missing OAuth state. Start the flow again.",
        )
    session_id = _GOOGLE_CALENDAR_OAUTH_SESSION_IDS_BY_STATE.get(state)
    if not session_id:
        return _oauth_callback_html(
            "Google Calendar OAuth failed",
            "The OAuth session could not be found. Start the flow again.",
        )
    session = _require_google_calendar_oauth_session(session_id)
    if error:
        session.status = "error"
        session.error_message = error
        return _oauth_callback_html("Google Calendar OAuth failed", error)
    if not code:
        session.status = "error"
        session.error_message = "Missing authorization code."
        return _oauth_callback_html("Google Calendar OAuth failed", session.error_message)
    try:
        result = finish_google_calendar_oauth_session(db, session_id, code=code)
    except TaskOSError as exc:
        session.status = "error"
        session.error_message = exc.message
        return _oauth_callback_html("Google Calendar OAuth failed", exc.message)
    return _oauth_callback_html(
        "Google Calendar OAuth connected",
        (
            f"{result.account_email or 'The account'} is now connected. "
            "You can close this window and return to TaskOS."
        ),
    )


def connect_connector(
    db: Session,
    connector_id: str,
    body: ConnectorConnectionRequest | None = None,
) -> ConnectorConnectionResult:
    ensure_default_settings(db)
    ensure_connector_instances(db)
    row = _get_default_instance(db, connector_id)
    prefix = _get_source_prefix(row.id)
    account_email = (
        body.account_email.strip() if body and body.account_email else ""
    ) or DEFAULT_SOURCE_EMAILS[connector_id]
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
        message=(
            "Local stub connected. Sync now will use generated placeholder Gmail data."
            if connector_id == GMAIL_CONNECTOR_ID
            else "Local stub connected. Sync now will use generated placeholder calendar data."
        ),
    )


def disconnect_connector(db: Session, connector_id: str) -> ConnectorConnectionResult:
    ensure_default_settings(db)
    ensure_connector_instances(db)
    row = _get_default_instance(db, connector_id)
    prefix = _get_source_prefix(row.id)
    if connector_id == GMAIL_CONNECTOR_ID:
        _delete_gmail_secret_bundle(db)
    if connector_id == GOOGLE_CALENDAR_CONNECTOR_ID:
        _delete_google_calendar_secret_bundle(db)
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
        message="Connector disconnected and any local OAuth secret was removed.",
    )


def sync_connector_instance(db: Session, instance_id: str) -> ConnectorSyncResult:
    ensure_default_settings(db)
    ensure_connector_instances(db)
    row = db.get(ConnectorInstanceModel, instance_id)
    if row is None:
        raise TaskOSError(
            f"Unknown connector instance: {instance_id}", 404, "unknown_connector_instance"
        )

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

    if row.connector_id == GMAIL_CONNECTOR_ID:
        auth_state = str(
            get_setting_value_or_default(db, f"{GMAIL_SOURCE_PREFIX}.auth_state", "disconnected")
        )
        if auth_state == "oauth_connected":
            return _sync_gmail_live(db, row)
        return _sync_gmail_stub(db, row)

    if row.connector_id == GOOGLE_CALENDAR_CONNECTOR_ID:
        auth_state = str(
            get_setting_value_or_default(
                db, f"{GOOGLE_CALENDAR_SOURCE_PREFIX}.auth_state", "disconnected"
            )
        )
        if auth_state == "oauth_connected":
            return _sync_google_calendar_live(db, row)
        return _sync_google_calendar_stub(db, row)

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


def _sync_gmail_stub(
    db: Session,
    row: ConnectorInstanceModel,
) -> ConnectorSyncResult:
    auth_state = str(
        get_setting_value_or_default(db, f"{GMAIL_SOURCE_PREFIX}.auth_state", "disconnected")
    )
    if auth_state != "stub_connected":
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

    account_email = (
        str(
            get_setting_value_or_default(
                db,
                f"{GMAIL_SOURCE_PREFIX}.account_email",
                DEFAULT_SOURCE_EMAILS[GMAIL_CONNECTOR_ID],
            )
        ).strip()
        or DEFAULT_SOURCE_EMAILS[GMAIL_CONNECTOR_ID]
    )
    include_labels = get_setting_value_or_default(
        db, f"{GMAIL_SOURCE_PREFIX}.include_labels", ["INBOX"]
    )
    exclude_labels = get_setting_value_or_default(
        db, f"{GMAIL_SOURCE_PREFIX}.exclude_labels", ["SPAM", "TRASH"]
    )
    if not isinstance(include_labels, list):
        include_labels = ["INBOX"]
    if not isinstance(exclude_labels, list):
        exclude_labels = ["SPAM", "TRASH"]

    selected_labels = [str(item).strip() for item in include_labels if str(item).strip()]
    excluded = {str(item).strip().lower() for item in exclude_labels if str(item).strip()}
    selected_labels = [label for label in selected_labels if label.lower() not in excluded]
    if not selected_labels:
        row.last_error = None
        db.commit()
        db.refresh(row)
        write_log(
            db,
            severity="info",
            stage="connector_polling_completed",
            message="Gmail sync skipped because no labels are selected",
            related_ids={"connector_instance_id": row.id},
            details={"connector_id": row.connector_id},
        )
        return ConnectorSyncResult(
            instance=_serialize_instance(row),
            outcome="noop",
            message="No Gmail labels are selected for sync.",
        )

    fetch_thread_context = bool(
        get_setting_value_or_default(db, f"{GMAIL_SOURCE_PREFIX}.fetch_thread_context", True)
    )
    source_auto_drafts = bool(
        get_setting_value_or_default(db, f"{GMAIL_SOURCE_PREFIX}.auto_generate_drafts", True)
    )
    global_auto_drafts = bool(
        get_setting_value_or_default(db, "automation.auto_generate_drafts", True)
    )
    create_drafts = source_auto_drafts and global_auto_drafts

    items = _build_gmail_stub_messages(selected_labels, fetch_thread_context)
    created_inputs = 0
    updated_inputs = 0
    created_drafts = 0
    updated_drafts = 0

    for item in items:
        input_id, input_created = _upsert_gmail_input(db, row.id, account_email, item)
        if input_created:
            created_inputs += 1
        else:
            updated_inputs += 1

        write_log(
            db,
            severity="info",
            stage="gmail_input_upserted",
            message="Gmail message captured into canonical input",
            related_ids={"connector_instance_id": row.id, "input_id": input_id},
            details={
                "connector_id": row.connector_id,
                "label": item.label,
                "external_message_id": item.external_message_id,
            },
        )
        if not create_drafts:
            continue

        _, draft_created = _upsert_gmail_draft(db, input_id, item)
        if draft_created:
            created_drafts += 1
        else:
            updated_drafts += 1
        write_log(
            db,
            severity="info",
            stage="gmail_draft_upserted",
            message="Gmail message imported into Inbox review",
            related_ids={"connector_instance_id": row.id, "input_id": input_id},
            details={
                "connector_id": row.connector_id,
                "label": item.label,
                "external_message_id": item.external_message_id,
            },
        )

    row.last_error = None
    db.commit()
    db.refresh(row)
    details = {
        "connector_id": row.connector_id,
        "import_mode": "draft_review" if create_drafts else "canonical_input_only",
        "created_inputs": created_inputs,
        "updated_inputs": updated_inputs,
        "created_drafts": created_drafts,
        "updated_drafts": updated_drafts,
        "selected_labels": selected_labels,
        "fetch_thread_context": fetch_thread_context,
    }
    write_log(
        db,
        severity="info",
        stage="connector_polling_completed",
        message="Gmail sync completed",
        related_ids={"connector_instance_id": row.id},
        details=details,
    )
    if create_drafts:
        message = f"Created {created_drafts} Gmail Inbox drafts and updated {updated_drafts}."
    else:
        message = (
            f"Captured {created_inputs} Gmail inputs and updated {updated_inputs} without drafts."
        )
    return ConnectorSyncResult(
        instance=_serialize_instance(row),
        outcome="success",
        message=message,
    )


def _sync_gmail_live(
    db: Session,
    row: ConnectorInstanceModel,
) -> ConnectorSyncResult:
    account_email = (
        str(
            get_setting_value_or_default(
                db,
                f"{GMAIL_SOURCE_PREFIX}.account_email",
                DEFAULT_SOURCE_EMAILS[GMAIL_CONNECTOR_ID],
            )
        ).strip()
        or DEFAULT_SOURCE_EMAILS[GMAIL_CONNECTOR_ID]
    )
    include_labels = get_setting_value_or_default(
        db, f"{GMAIL_SOURCE_PREFIX}.include_labels", ["INBOX"]
    )
    exclude_labels = get_setting_value_or_default(
        db, f"{GMAIL_SOURCE_PREFIX}.exclude_labels", ["SPAM", "TRASH"]
    )
    if not isinstance(include_labels, list):
        include_labels = ["INBOX"]
    if not isinstance(exclude_labels, list):
        exclude_labels = ["SPAM", "TRASH"]

    selected_labels = [str(item).strip() for item in include_labels if str(item).strip()]
    excluded = {str(item).strip() for item in exclude_labels if str(item).strip()}
    if not selected_labels:
        row.last_error = None
        db.commit()
        db.refresh(row)
        write_log(
            db,
            severity="info",
            stage="connector_polling_completed",
            message="Gmail sync skipped because no labels are selected",
            related_ids={"connector_instance_id": row.id},
            details={"connector_id": row.connector_id},
        )
        return ConnectorSyncResult(
            instance=_serialize_instance(row),
            outcome="noop",
            message="No Gmail labels are selected for sync.",
        )

    fetch_thread_context = bool(
        get_setting_value_or_default(db, f"{GMAIL_SOURCE_PREFIX}.fetch_thread_context", True)
    )
    source_auto_drafts = bool(
        get_setting_value_or_default(db, f"{GMAIL_SOURCE_PREFIX}.auto_generate_drafts", True)
    )
    global_auto_drafts = bool(
        get_setting_value_or_default(db, "automation.auto_generate_drafts", True)
    )
    create_drafts = source_auto_drafts and global_auto_drafts

    try:
        access_token = _get_gmail_access_token(db)
        items = _fetch_live_gmail_messages(
            access_token=access_token,
            selected_labels=selected_labels,
            excluded_labels=sorted(excluded),
            fetch_thread_context=fetch_thread_context,
        )
    except TaskOSError as exc:
        row.last_error = exc.message
        db.commit()
        db.refresh(row)
        write_log(
            db,
            severity="warning",
            stage="connector_polling_failed",
            message="Connector sync failed because Gmail OAuth data could not be read",
            related_ids={"connector_instance_id": row.id},
            details={"connector_id": row.connector_id, "error": exc.message},
        )
        return ConnectorSyncResult(
            instance=_serialize_instance(row),
            outcome="error",
            message=row.last_error,
        )

    created_inputs = 0
    updated_inputs = 0
    created_drafts = 0
    updated_drafts = 0

    for item in items:
        input_id, input_created = _upsert_gmail_input(db, row.id, account_email, item)
        if input_created:
            created_inputs += 1
        else:
            updated_inputs += 1

        write_log(
            db,
            severity="info",
            stage="gmail_input_upserted",
            message="Gmail message captured into canonical input",
            related_ids={"connector_instance_id": row.id, "input_id": input_id},
            details={
                "connector_id": row.connector_id,
                "provider_message_id": item.external_message_id,
                "thread_id": item.thread_id,
                "label": item.label,
                "account_email": account_email,
                "auth_mode": "oauth_localhost",
            },
        )

        if not create_drafts:
            continue

        _, draft_created = _upsert_gmail_draft(db, input_id, item)
        if draft_created:
            created_drafts += 1
        else:
            updated_drafts += 1
        write_log(
            db,
            severity="info",
            stage="gmail_draft_upserted",
            message="Gmail message imported into Inbox review",
            related_ids={"connector_instance_id": row.id, "input_id": input_id},
            details={
                "connector_id": row.connector_id,
                "provider_message_id": item.external_message_id,
                "thread_id": item.thread_id,
                "label": item.label,
                "account_email": account_email,
                "auth_mode": "oauth_localhost",
            },
        )

    row.last_error = None
    db.commit()
    db.refresh(row)
    write_log(
        db,
        severity="info",
        stage="connector_polling_completed",
        message="Gmail sync completed against the live mailbox",
        related_ids={"connector_instance_id": row.id},
        details={
            "connector_id": row.connector_id,
            "auth_mode": "oauth_localhost",
            "selected_labels": selected_labels,
            "created_inputs": created_inputs,
            "updated_inputs": updated_inputs,
            "created_drafts": created_drafts,
            "updated_drafts": updated_drafts,
        },
    )
    return ConnectorSyncResult(
        instance=_serialize_instance(row),
        outcome="success",
        message=(
            f"Imported {created_inputs} new Gmail messages and updated {updated_inputs}. "
            f"Created {created_drafts} drafts and updated {updated_drafts}."
        ),
    )


def _gmail_http_client(*, timeout: float = 20.0) -> httpx.Client:
    return httpx.Client(timeout=timeout)


def _generate_pkce_code_verifier() -> str:
    return base64.urlsafe_b64encode(secrets.token_bytes(64)).decode("ascii").rstrip("=")


def _generate_pkce_code_challenge(code_verifier: str) -> str:
    digest = hashlib.sha256(code_verifier.encode("ascii")).digest()
    return base64.urlsafe_b64encode(digest).decode("ascii").rstrip("=")


def _require_gmail_oauth_session(session_id: str) -> GmailOAuthSession:
    session = _GMAIL_OAUTH_SESSIONS.get(session_id)
    if session is None:
        raise TaskOSError(
            "The Gmail OAuth session could not be found. Start a new one.",
            404,
            "gmail_oauth_session_missing",
        )
    if session.expires_at < datetime.utcnow() and session.status == "pending_user":
        session.status = "error"
        session.error_message = "This Gmail OAuth session expired. Start a new one."
    return session


def _require_google_calendar_oauth_session(session_id: str) -> GoogleCalendarOAuthSession:
    session = _GOOGLE_CALENDAR_OAUTH_SESSIONS.get(session_id)
    if session is None:
        raise TaskOSError(
            "The Google Calendar OAuth session could not be found. Start a new one.",
            404,
            "google_calendar_oauth_session_missing",
        )
    if session.expires_at < datetime.utcnow() and session.status == "pending_user":
        session.status = "error"
        session.error_message = "This Google Calendar OAuth session expired. Start a new one."
    return session


def _exchange_gmail_authorization_code(session: GmailOAuthSession, code: str) -> dict[str, str]:
    payload = {
        "client_id": session.client_id,
        "code": code,
        "code_verifier": session.code_verifier,
        "grant_type": "authorization_code",
        "redirect_uri": session.redirect_uri,
    }
    if session.client_secret:
        payload["client_secret"] = session.client_secret

    with _gmail_http_client() as client:
        response = _post_json_response(
            client,
            GMAIL_OAUTH_TOKEN_URL,
            data=payload,
            error_message="Gmail OAuth token exchange failed.",
            error_code="gmail_oauth_exchange_failed",
        )

    access_token = str(response.get("access_token") or "").strip()
    if not access_token:
        raise TaskOSError(
            "Gmail OAuth completed without an access token.",
            502,
            "gmail_oauth_missing_access_token",
        )

    expires_in = int(response.get("expires_in") or 3600)
    return {
        "access_token": access_token,
        "refresh_token": str(response.get("refresh_token") or "").strip(),
        "token_type": str(response.get("token_type") or "Bearer").strip() or "Bearer",
        "scope": str(response.get("scope") or GMAIL_OAUTH_SCOPE).strip() or GMAIL_OAUTH_SCOPE,
        "expires_at": (datetime.utcnow() + timedelta(seconds=max(expires_in, 60))).isoformat(),
        "client_secret": session.client_secret or "",
    }


def _exchange_google_calendar_authorization_code(
    session: GoogleCalendarOAuthSession, code: str
) -> dict[str, str]:
    payload = {
        "client_id": session.client_id,
        "code": code,
        "code_verifier": session.code_verifier,
        "grant_type": "authorization_code",
        "redirect_uri": session.redirect_uri,
    }
    if session.client_secret:
        payload["client_secret"] = session.client_secret

    with _google_calendar_http_client() as client:
        response = _post_json_response(
            client,
            GOOGLE_CALENDAR_OAUTH_TOKEN_URL,
            data=payload,
            error_message="Google Calendar OAuth token exchange failed.",
            error_code="google_calendar_oauth_exchange_failed",
        )

    access_token = str(response.get("access_token") or "").strip()
    if not access_token:
        raise TaskOSError(
            "Google Calendar OAuth completed without an access token.",
            502,
            "google_calendar_oauth_missing_access_token",
        )

    expires_in = int(response.get("expires_in") or 3600)
    return {
        "access_token": access_token,
        "refresh_token": str(response.get("refresh_token") or "").strip(),
        "token_type": str(response.get("token_type") or "Bearer").strip() or "Bearer",
        "scope": str(response.get("scope") or GOOGLE_CALENDAR_OAUTH_SCOPE).strip()
        or GOOGLE_CALENDAR_OAUTH_SCOPE,
        "expires_at": (datetime.utcnow() + timedelta(seconds=max(expires_in, 60))).isoformat(),
        "client_secret": session.client_secret or "",
    }


def _fetch_gmail_profile(access_token: str) -> dict[str, object]:
    with _gmail_http_client() as client:
        return _request_json(
            client,
            "GET",
            GMAIL_PROFILE_URL,
            access_token=access_token,
            error_message="Could not fetch the Gmail profile for the connected account.",
            error_code="gmail_profile_fetch_failed",
        )


def _fetch_google_calendar_list(access_token: str) -> list[dict[str, object]]:
    items: list[dict[str, object]] = []
    page_token: str | None = None
    with _google_calendar_http_client(timeout=30.0) as client:
        while True:
            params: dict[str, object] = {
                "maxResults": 250,
                "showDeleted": False,
                "showHidden": False,
                "minAccessRole": "reader",
            }
            if page_token:
                params["pageToken"] = page_token
            payload = _request_json(
                client,
                "GET",
                GOOGLE_CALENDAR_CALENDAR_LIST_URL,
                access_token=access_token,
                params=params,
                error_message="Could not fetch the Google Calendar list for the connected account.",
                error_code="google_calendar_list_fetch_failed",
            )
            raw_items = payload.get("items")
            if isinstance(raw_items, list):
                items.extend(item for item in raw_items if isinstance(item, dict))
            page_token = str(payload.get("nextPageToken") or "").strip() or None
            if page_token is None:
                break
    return items


def _serialize_google_calendar_list_entries(
    calendars: list[dict[str, object]],
) -> list[dict[str, object]]:
    entries: list[dict[str, object]] = []
    for item in calendars:
        calendar_id = str(item.get("id") or "").strip()
        if not calendar_id:
            continue
        summary = (
            str(item.get("summaryOverride") or "").strip()
            or str(item.get("summary") or "").strip()
            or calendar_id
        )
        entries.append(
            {
                "id": calendar_id,
                "summary": summary,
                "primary": bool(item.get("primary")),
                "access_role": str(item.get("accessRole") or "").strip(),
            }
        )
    entries.sort(key=lambda entry: (not bool(entry.get("primary")), str(entry["summary"]).casefold()))
    return entries


def _derive_google_calendar_account_email(
    calendars: list[dict[str, object]],
    login_hint: str | None,
) -> str:
    for item in calendars:
        if not isinstance(item, dict):
            continue
        candidate = str(item.get("id") or "").strip()
        if candidate and "@" in candidate and item.get("primary") is True:
            return candidate
    for item in calendars:
        if not isinstance(item, dict):
            continue
        candidate = str(item.get("id") or "").strip()
        if candidate and "@" in candidate:
            return candidate
    if login_hint and "@" in login_hint:
        return login_hint.strip()
    return DEFAULT_SOURCE_EMAILS[GOOGLE_CALENDAR_CONNECTOR_ID]


def _oauth_callback_html(title: str, message: str) -> str:
    safe_title = html.escape(title)
    safe_message = html.escape(message)
    return f"""<!doctype html>
<html lang="en">
  <head>
    <meta charset="utf-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1" />
    <title>{safe_title}</title>
    <style>
      body {{
        margin: 0;
        font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
        background: #f8fafc;
        color: #0f172a;
      }}
      main {{
        max-width: 560px;
        margin: 10vh auto 0;
        padding: 24px;
      }}
      .card {{
        background: #ffffff;
        border: 1px solid #dbe3ef;
        border-radius: 12px;
        padding: 24px;
        box-shadow: 0 8px 24px rgba(15, 23, 42, 0.08);
      }}
      h1 {{
        margin: 0 0 12px;
        font-size: 24px;
      }}
      p {{
        margin: 0;
        line-height: 1.5;
        color: #334155;
      }}
    </style>
  </head>
  <body>
    <main>
      <div class="card">
        <h1>{safe_title}</h1>
        <p>{safe_message}</p>
      </div>
    </main>
  </body>
</html>
"""


def _store_gmail_secret_bundle(db: Session, token_bundle: dict[str, str]) -> SecretReference:
    existing_ref = _get_gmail_secret_reference(db)
    store = get_secret_store()
    if existing_ref is not None:
        store.delete(existing_ref)
    serialized = json.dumps(token_bundle, ensure_ascii=True, separators=(",", ":"))
    return store.put(GMAIL_SECRET_NAMESPACE, GMAIL_INSTANCE_ID, serialized)


def _store_google_calendar_secret_bundle(
    db: Session, token_bundle: dict[str, str]
) -> SecretReference:
    existing_ref = _get_google_calendar_secret_reference(db)
    store = get_secret_store()
    if existing_ref is not None:
        store.delete(existing_ref)
    serialized = json.dumps(token_bundle, ensure_ascii=True, separators=(",", ":"))
    return store.put(GOOGLE_CALENDAR_SECRET_NAMESPACE, GOOGLE_CALENDAR_INSTANCE_ID, serialized)


def _load_gmail_secret_bundle(db: Session) -> dict[str, object] | None:
    reference = _get_gmail_secret_reference(db)
    if reference is None:
        return None
    raw_value = get_secret_store().get(reference)
    if raw_value is None:
        raise TaskOSError(
            "The stored Gmail OAuth secret could not be found. Reconnect Gmail.",
            400,
            "gmail_oauth_secret_missing",
        )
    try:
        payload = json.loads(raw_value)
    except json.JSONDecodeError as exc:
        raise TaskOSError(
            "The stored Gmail OAuth secret is invalid. Reconnect Gmail.",
            500,
            "gmail_oauth_secret_invalid",
        ) from exc
    if not isinstance(payload, dict):
        raise TaskOSError(
            "The stored Gmail OAuth secret is invalid. Reconnect Gmail.",
            500,
            "gmail_oauth_secret_invalid",
        )
    return payload


def _load_google_calendar_secret_bundle(db: Session) -> dict[str, object] | None:
    reference = _get_google_calendar_secret_reference(db)
    if reference is None:
        return None
    raw_value = get_secret_store().get(reference)
    if raw_value is None:
        raise TaskOSError(
            "The stored Google Calendar OAuth secret could not be found. Reconnect Google Calendar.",
            400,
            "google_calendar_oauth_secret_missing",
        )
    try:
        payload = json.loads(raw_value)
    except json.JSONDecodeError as exc:
        raise TaskOSError(
            "The stored Google Calendar OAuth secret is invalid. Reconnect Google Calendar.",
            500,
            "google_calendar_oauth_secret_invalid",
        ) from exc
    if not isinstance(payload, dict):
        raise TaskOSError(
            "The stored Google Calendar OAuth secret is invalid. Reconnect Google Calendar.",
            500,
            "google_calendar_oauth_secret_invalid",
        )
    return payload


def _delete_gmail_secret_bundle(db: Session) -> None:
    reference = _get_gmail_secret_reference(db)
    if reference is not None:
        get_secret_store().delete(reference)
    _upsert_setting(db, f"{GMAIL_SOURCE_PREFIX}.secret_ref", None)
    _upsert_setting(db, f"{GMAIL_SOURCE_PREFIX}.last_history_id", "")


def _delete_google_calendar_secret_bundle(db: Session) -> None:
    reference = _get_google_calendar_secret_reference(db)
    if reference is not None:
        get_secret_store().delete(reference)
    _upsert_setting(db, f"{GOOGLE_CALENDAR_SOURCE_PREFIX}.secret_ref", None)
    _upsert_setting(db, f"{GOOGLE_CALENDAR_SOURCE_PREFIX}.available_calendars", [])


def _get_gmail_access_token(db: Session) -> str:
    bundle = _load_gmail_secret_bundle(db)
    if bundle is None:
        raise TaskOSError(
            "Gmail OAuth is not connected on this machine yet.",
            400,
            "gmail_oauth_secret_missing",
        )

    access_token = str(bundle.get("access_token") or "").strip()
    expires_at = _parse_bundle_datetime(bundle.get("expires_at"))
    if (
        access_token
        and expires_at is not None
        and expires_at > datetime.utcnow() + timedelta(seconds=60)
    ):
        return access_token
    return _refresh_gmail_access_token(db, bundle)


def _get_google_calendar_access_token(db: Session) -> str:
    bundle = _load_google_calendar_secret_bundle(db)
    if bundle is None:
        raise TaskOSError(
            "Google Calendar OAuth is not connected on this machine yet.",
            400,
            "google_calendar_oauth_secret_missing",
        )

    access_token = str(bundle.get("access_token") or "").strip()
    expires_at = _parse_bundle_datetime(bundle.get("expires_at"))
    if (
        access_token
        and expires_at is not None
        and expires_at > datetime.utcnow() + timedelta(seconds=60)
    ):
        return access_token
    return _refresh_google_calendar_access_token(db, bundle)


def _refresh_gmail_access_token(db: Session, bundle: dict[str, object]) -> str:
    refresh_token = str(bundle.get("refresh_token") or "").strip()
    client_id = str(
        get_setting_value_or_default(db, f"{GMAIL_SOURCE_PREFIX}.oauth_client_id", "")
    ).strip()
    if not refresh_token or not client_id:
        raise TaskOSError(
            "The Gmail OAuth secret is incomplete. Reconnect Gmail.",
            400,
            "gmail_oauth_secret_missing",
        )

    payload = {
        "client_id": client_id,
        "grant_type": "refresh_token",
        "refresh_token": refresh_token,
    }
    client_secret = str(bundle.get("client_secret") or "").strip()
    if client_secret:
        payload["client_secret"] = client_secret

    with _gmail_http_client() as client:
        response = _post_json_response(
            client,
            GMAIL_OAUTH_TOKEN_URL,
            data=payload,
            error_message="Gmail OAuth token refresh failed.",
            error_code="gmail_oauth_refresh_failed",
        )

    access_token = str(response.get("access_token") or "").strip()
    if not access_token:
        raise TaskOSError(
            "Gmail OAuth token refresh completed without an access token.",
            502,
            "gmail_oauth_missing_access_token",
        )

    expires_in = int(response.get("expires_in") or 3600)
    bundle["access_token"] = access_token
    bundle["expires_at"] = (
        datetime.utcnow() + timedelta(seconds=max(expires_in, 60))
    ).isoformat()
    if response.get("scope"):
        bundle["scope"] = str(response["scope"])
    if response.get("token_type"):
        bundle["token_type"] = str(response["token_type"])
    _store_gmail_secret_bundle(
        db,
        {key: str(value) if value is not None else "" for key, value in bundle.items()},
    )
    return access_token


def _refresh_google_calendar_access_token(db: Session, bundle: dict[str, object]) -> str:
    refresh_token = str(bundle.get("refresh_token") or "").strip()
    client_id = str(
        get_setting_value_or_default(db, f"{GOOGLE_CALENDAR_SOURCE_PREFIX}.oauth_client_id", "")
    ).strip()
    if not refresh_token or not client_id:
        raise TaskOSError(
            "The Google Calendar OAuth secret is incomplete. Reconnect Google Calendar.",
            400,
            "google_calendar_oauth_secret_missing",
        )

    payload = {
        "client_id": client_id,
        "grant_type": "refresh_token",
        "refresh_token": refresh_token,
    }
    client_secret = str(bundle.get("client_secret") or "").strip()
    if client_secret:
        payload["client_secret"] = client_secret

    with _google_calendar_http_client() as client:
        response = _post_json_response(
            client,
            GOOGLE_CALENDAR_OAUTH_TOKEN_URL,
            data=payload,
            error_message="Google Calendar OAuth token refresh failed.",
            error_code="google_calendar_oauth_refresh_failed",
        )

    access_token = str(response.get("access_token") or "").strip()
    if not access_token:
        raise TaskOSError(
            "Google Calendar OAuth token refresh completed without an access token.",
            502,
            "google_calendar_oauth_missing_access_token",
        )

    expires_in = int(response.get("expires_in") or 3600)
    bundle["access_token"] = access_token
    bundle["expires_at"] = (
        datetime.utcnow() + timedelta(seconds=max(expires_in, 60))
    ).isoformat()
    if response.get("scope"):
        bundle["scope"] = str(response["scope"])
    if response.get("token_type"):
        bundle["token_type"] = str(response["token_type"])
    _store_google_calendar_secret_bundle(
        db,
        {key: str(value) if value is not None else "" for key, value in bundle.items()},
    )
    return access_token


def _fetch_live_gmail_messages(
    *,
    access_token: str,
    selected_labels: list[str],
    excluded_labels: list[str],
    fetch_thread_context: bool,
) -> list[GmailStubMessage]:
    params: dict[str, object] = {"maxResults": 10}
    if selected_labels:
        params["labelIds"] = selected_labels

    excluded_keys = {label.strip().casefold() for label in excluded_labels if label.strip()}
    items: list[GmailStubMessage] = []
    with _gmail_http_client(timeout=30.0) as client:
        listing = _request_json(
            client,
            "GET",
            "https://gmail.googleapis.com/gmail/v1/users/me/messages",
            access_token=access_token,
            params=params,
            error_message="Could not list Gmail messages from the live mailbox.",
            error_code="gmail_list_failed",
        )
        raw_messages = listing.get("messages")
        if not isinstance(raw_messages, list):
            return []

        for raw_message in raw_messages:
            if not isinstance(raw_message, dict):
                continue
            message_id = str(raw_message.get("id") or "").strip()
            if not message_id:
                continue
            message = _request_json(
                client,
                "GET",
                f"https://gmail.googleapis.com/gmail/v1/users/me/messages/{message_id}",
                access_token=access_token,
                params={"format": "full"},
                error_message="Could not read a Gmail message from the live mailbox.",
                error_code="gmail_message_fetch_failed",
            )
            label_ids = [
                str(item).strip()
                for item in (message.get("labelIds") or [])
                if str(item).strip()
            ]
            if excluded_keys and any(label.casefold() in excluded_keys for label in label_ids):
                continue

            thread_payload: dict[str, object] | None = None
            thread_id = str(message.get("threadId") or "").strip()
            if fetch_thread_context and thread_id:
                thread_payload = _request_json(
                    client,
                    "GET",
                    f"https://gmail.googleapis.com/gmail/v1/users/me/threads/{thread_id}",
                    access_token=access_token,
                    params={"format": "full"},
                    error_message="Could not fetch Gmail thread context from the live mailbox.",
                    error_code="gmail_thread_fetch_failed",
                )

            items.append(
                _build_live_gmail_message(
                    message,
                    selected_labels=selected_labels,
                    thread_payload=thread_payload,
                )
            )

    items.sort(key=lambda item: item.received_at, reverse=True)
    return items


def _fetch_live_google_calendar_items(
    *,
    access_token: str,
    selected_calendars: list[str],
) -> list[GoogleCalendarStubItem]:
    time_min = (datetime.utcnow() - timedelta(days=14)).isoformat() + "Z"
    time_max = (datetime.utcnow() + timedelta(days=90)).isoformat() + "Z"
    items: list[GoogleCalendarStubItem] = []
    with _google_calendar_http_client(timeout=30.0) as client:
        for calendar_id in selected_calendars:
            page_token: str | None = None
            while True:
                params: dict[str, object] = {
                    "singleEvents": True,
                    "orderBy": "startTime",
                    "timeMin": time_min,
                    "timeMax": time_max,
                    "maxResults": 100,
                }
                if page_token:
                    params["pageToken"] = page_token
                payload = _request_json(
                    client,
                    "GET",
                    _google_calendar_events_url(calendar_id),
                    access_token=access_token,
                    params=params,
                    error_message="Could not list events from the live Google Calendar.",
                    error_code="google_calendar_events_list_failed",
                )
                raw_items = payload.get("items")
                if isinstance(raw_items, list):
                    for raw_item in raw_items:
                        if not isinstance(raw_item, dict):
                            continue
                        event = _build_live_google_calendar_item(calendar_id, raw_item)
                        if event is not None:
                            items.append(event)
                page_token = str(payload.get("nextPageToken") or "").strip() or None
                if page_token is None:
                    break
    items.sort(key=lambda item: item.start_at)
    return items


def _build_live_gmail_message(
    message: dict[str, object],
    *,
    selected_labels: list[str],
    thread_payload: dict[str, object] | None,
) -> GmailStubMessage:
    payload = message.get("payload") if isinstance(message.get("payload"), dict) else {}
    headers = payload.get("headers") if isinstance(payload.get("headers"), list) else []
    subject = _get_gmail_header(headers, "Subject") or "(no subject)"
    from_header = _get_gmail_header(headers, "From")
    sender_name, sender_email = parseaddr(from_header)
    sender_name = sender_name or sender_email or "Unknown sender"
    sender_email = sender_email or "unknown@gmail.local"
    date_header = _get_gmail_header(headers, "Date")
    received_at = _parse_gmail_header_datetime(date_header)
    label_ids = [
        str(item).strip()
        for item in (message.get("labelIds") or [])
        if str(item).strip()
    ]
    label = next((item for item in selected_labels if item in label_ids), "")
    if not label:
        label = next((item for item in label_ids if not item.startswith("CATEGORY_")), "INBOX")
    thread_id = str(message.get("threadId") or message.get("id") or "").strip()
    raw_text = _extract_gmail_body_text(payload).strip()
    snippet = str(message.get("snippet") or "").strip()
    if not raw_text:
        raw_text = snippet or subject
    previous_messages = _build_live_gmail_thread_context(
        thread_payload,
        str(message.get("id") or ""),
    )
    normalized_text = raw_text
    if previous_messages:
        context_lines = [
            f"{entry['sender']}: {entry['snippet']}"
            for entry in previous_messages
            if entry.get("sender") and entry.get("snippet")
        ]
        if context_lines:
            normalized_text = f"{raw_text}\n\nContext:\n" + "\n".join(context_lines)

    deadline_at = (received_at + timedelta(days=2)).replace(
        hour=17, minute=0, second=0, microsecond=0
    )
    priority_score = (
        78
        if any(
            token in label.casefold()
            for token in ("important", "starred", "vip")
        )
        or any(label_id in {"IMPORTANT", "STARRED"} for label_id in label_ids)
        else 62
    )
    external_message_id = str(message.get("id") or "").strip() or f"gmail-live-{uuid4()}"
    return GmailStubMessage(
        external_message_id=external_message_id,
        thread_id=thread_id or external_message_id,
        label=label,
        subject=subject,
        task_title=f"Review Gmail: {subject}",
        sender_name=sender_name,
        sender_email=sender_email,
        received_at=received_at,
        deadline_at=deadline_at,
        deep_link=f"https://mail.google.com/mail/u/0/#inbox/{thread_id or external_message_id}",
        raw_text=raw_text,
        normalized_text=normalized_text,
        provider_revision=(
            f"{message.get('historyId') or ''}:{message.get('internalDate') or ''}:{thread_id}"
        ),
        previous_messages=previous_messages,
        priority_score=priority_score,
    )


def _build_live_google_calendar_item(
    calendar_id: str,
    payload: dict[str, object],
) -> GoogleCalendarStubItem | None:
    if str(payload.get("status") or "").strip() == "cancelled":
        return None
    raw_event_id = str(payload.get("id") or "").strip()
    if not raw_event_id:
        return None
    start_at = _parse_google_calendar_event_time(payload.get("start"))
    end_at = _parse_google_calendar_event_time(payload.get("end"))
    if start_at is None:
        return None
    if end_at is None or end_at <= start_at:
        end_at = start_at + timedelta(hours=1)
    title = str(payload.get("summary") or "").strip() or "(untitled event)"
    description = str(payload.get("description") or "").strip()
    raw_text = f"{title} imported from Google Calendar ({calendar_id})."
    if description:
        raw_text = f"{raw_text} {description}"
    provider_revision = (
        str(payload.get("etag") or "").strip()
        or str(payload.get("updated") or "").strip()
        or f"{start_at.isoformat()}:{end_at.isoformat()}:{title}"
    )
    deep_link = (
        str(payload.get("htmlLink") or "").strip()
        or f"https://calendar.google.com/calendar/u/0/r/eventedit/{raw_event_id}"
    )
    return GoogleCalendarStubItem(
        external_event_id=raw_event_id,
        calendar_id=calendar_id,
        title=title,
        start_at=start_at,
        end_at=end_at,
        deep_link=deep_link,
        raw_text=raw_text,
        provider_revision=provider_revision,
    )


def _build_live_gmail_thread_context(
    thread_payload: dict[str, object] | None,
    current_message_id: str,
) -> list[dict[str, str]]:
    if thread_payload is None:
        return []
    raw_messages = thread_payload.get("messages")
    if not isinstance(raw_messages, list):
        return []

    context: list[dict[str, str]] = []
    for item in raw_messages:
        if not isinstance(item, dict):
            continue
        if str(item.get("id") or "").strip() == current_message_id:
            continue
        payload = item.get("payload") if isinstance(item.get("payload"), dict) else {}
        headers = payload.get("headers") if isinstance(payload.get("headers"), list) else []
        sender_name, sender_email = parseaddr(_get_gmail_header(headers, "From"))
        sender = sender_name or sender_email or "Unknown sender"
        snippet = _extract_gmail_body_text(payload).strip() or str(
            item.get("snippet") or ""
        ).strip()
        if not snippet:
            continue
        context.append({"sender": sender, "snippet": snippet})
    return context[-3:]


def _extract_gmail_body_text(payload: object) -> str:
    if not isinstance(payload, dict):
        return ""
    mime_type = str(payload.get("mimeType") or "").strip().lower()
    body = payload.get("body") if isinstance(payload.get("body"), dict) else {}
    data = str(body.get("data") or "").strip()
    if mime_type.startswith("text/plain") and data:
        return _decode_gmail_body_data(data)

    parts = payload.get("parts")
    if isinstance(parts, list):
        for part in parts:
            text = _extract_gmail_body_text(part)
            if text:
                return text

    if data:
        return _decode_gmail_body_data(data)
    return ""


def _decode_gmail_body_data(data: str) -> str:
    try:
        padded = data + ("=" * (-len(data) % 4))
        decoded = base64.urlsafe_b64decode(padded.encode("ascii")).decode("utf-8", errors="ignore")
    except (ValueError, UnicodeDecodeError):
        return ""
    return html.unescape(decoded).strip()


def _get_gmail_header(headers: object, header_name: str) -> str:
    if not isinstance(headers, list):
        return ""
    needle = header_name.casefold()
    for item in headers:
        if not isinstance(item, dict):
            continue
        if str(item.get("name") or "").casefold() != needle:
            continue
        return str(item.get("value") or "").strip()
    return ""


def _parse_gmail_header_datetime(value: str) -> datetime:
    if not value.strip():
        return datetime.utcnow()
    try:
        parsed = parsedate_to_datetime(value)
    except (TypeError, ValueError, IndexError):
        return datetime.utcnow()
    if parsed.tzinfo is not None:
        parsed = parsed.astimezone().replace(tzinfo=None)
    return parsed


def _parse_bundle_datetime(value: object) -> datetime | None:
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return None
    if parsed.tzinfo is not None:
        parsed = parsed.astimezone().replace(tzinfo=None)
    return parsed


def _parse_google_calendar_event_time(value: object) -> datetime | None:
    if not isinstance(value, dict):
        return None
    date_time = str(value.get("dateTime") or "").strip()
    if date_time:
        return _parse_google_calendar_datetime(date_time)
    date_only = str(value.get("date") or "").strip()
    if not date_only:
        return None
    try:
        return datetime.fromisoformat(date_only)
    except ValueError:
        return None


def _parse_google_calendar_datetime(value: str) -> datetime | None:
    if not value.strip():
        return None
    normalized = value.strip().replace("Z", "+00:00")
    try:
        parsed = datetime.fromisoformat(normalized)
    except ValueError:
        return None
    if parsed.tzinfo is not None:
        parsed = parsed.astimezone().replace(tzinfo=None)
    return parsed


def _serialize_google_calendar_api_datetime(value: datetime) -> str:
    if value.tzinfo is None:
        return value.astimezone().isoformat()
    return value.astimezone().isoformat()


def _get_gmail_secret_reference(db: Session) -> SecretReference | None:
    raw_value = get_setting_value_or_default(db, f"{GMAIL_SOURCE_PREFIX}.secret_ref", None)
    if not isinstance(raw_value, dict):
        return None
    namespace = str(raw_value.get("namespace") or "").strip()
    key = str(raw_value.get("key") or "").strip()
    backend = str(raw_value.get("backend") or "").strip()
    if not namespace or not key or not backend:
        return None
    return SecretReference(backend=backend, namespace=namespace, key=key)


def _get_google_calendar_secret_reference(db: Session) -> SecretReference | None:
    raw_value = get_setting_value_or_default(db, f"{GOOGLE_CALENDAR_SOURCE_PREFIX}.secret_ref", None)
    if not isinstance(raw_value, dict):
        return None
    namespace = str(raw_value.get("namespace") or "").strip()
    key = str(raw_value.get("key") or "").strip()
    backend = str(raw_value.get("backend") or "").strip()
    if not namespace or not key or not backend:
        return None
    return SecretReference(backend=backend, namespace=namespace, key=key)


def _google_calendar_http_client(*, timeout: float = 20.0) -> httpx.Client:
    return httpx.Client(timeout=timeout)


def _google_calendar_events_url(calendar_id: str) -> str:
    return f"{GOOGLE_CALENDAR_EVENTS_BASE_URL}/{quote(calendar_id, safe='')}/events"


def create_google_calendar_event(
    db: Session,
    *,
    calendar_id: str,
    title: str,
    description: str,
    start_at: datetime,
    end_at: datetime,
) -> dict[str, object]:
    access_token = _get_google_calendar_access_token(db)
    payload = {
        "summary": title,
        "description": description,
        "start": {"dateTime": _serialize_google_calendar_api_datetime(start_at)},
        "end": {"dateTime": _serialize_google_calendar_api_datetime(end_at)},
        "source": {"title": "TaskOS"},
    }
    with _google_calendar_http_client(timeout=30.0) as client:
        return _request_json(
            client,
            "POST",
            _google_calendar_events_url(calendar_id),
            access_token=access_token,
            json_body=payload,
            error_message="Could not publish the schedule block to Google Calendar.",
            error_code="google_calendar_publish_failed",
        )


def delete_google_calendar_event(
    db: Session,
    *,
    calendar_id: str,
    event_id: str,
) -> None:
    access_token = _get_google_calendar_access_token(db)
    with _google_calendar_http_client(timeout=30.0) as client:
        _request_no_content(
            client,
            "DELETE",
            f"{_google_calendar_events_url(calendar_id)}/{quote(event_id, safe='')}",
            access_token=access_token,
            error_message="Could not remove the published event from Google Calendar.",
            error_code="google_calendar_unpublish_failed",
        )


def _post_json_response(
    client: httpx.Client,
    url: str,
    *,
    data: dict[str, object],
    error_message: str,
    error_code: str,
) -> dict[str, object]:
    try:
        response = client.post(url, data=data, headers={"Accept": "application/json"})
        response.raise_for_status()
    except httpx.HTTPStatusError as exc:
        raise TaskOSError(
            _format_http_error_message(error_message, exc),
            502,
            error_code,
        ) from exc
    except httpx.HTTPError as exc:
        raise TaskOSError(
            f"{error_message} {exc}",
            502,
            error_code,
        ) from exc
    return _decode_json_payload(response, error_message=error_message, error_code=error_code)


def _request_json(
    client: httpx.Client,
    method: str,
    url: str,
    *,
    access_token: str,
    params: dict[str, object] | None = None,
    json_body: dict[str, object] | None = None,
    error_message: str,
    error_code: str,
) -> dict[str, object]:
    try:
        response = client.request(
            method,
            url,
            params=params,
            json=json_body,
            headers={
                "Accept": "application/json",
                "Authorization": f"Bearer {access_token}",
            },
        )
        response.raise_for_status()
    except httpx.HTTPStatusError as exc:
        raise TaskOSError(
            _format_http_error_message(error_message, exc),
            502,
            error_code,
        ) from exc
    except httpx.HTTPError as exc:
        raise TaskOSError(
            f"{error_message} {exc}",
            502,
            error_code,
        ) from exc
    return _decode_json_payload(response, error_message=error_message, error_code=error_code)


def _request_no_content(
    client: httpx.Client,
    method: str,
    url: str,
    *,
    access_token: str,
    params: dict[str, object] | None = None,
    error_message: str,
    error_code: str,
) -> None:
    try:
        response = client.request(
            method,
            url,
            params=params,
            headers={
                "Accept": "application/json",
                "Authorization": f"Bearer {access_token}",
            },
        )
        response.raise_for_status()
    except httpx.HTTPStatusError as exc:
        raise TaskOSError(
            _format_http_error_message(error_message, exc),
            502,
            error_code,
        ) from exc
    except httpx.HTTPError as exc:
        raise TaskOSError(
            f"{error_message} {exc}",
            502,
            error_code,
        ) from exc


def _decode_json_payload(
    response: httpx.Response,
    *,
    error_message: str,
    error_code: str,
) -> dict[str, object]:
    try:
        payload = response.json()
    except ValueError as exc:
        raise TaskOSError(
            f"{error_message} The upstream response was not valid JSON.",
            502,
            error_code,
        ) from exc
    if not isinstance(payload, dict):
        raise TaskOSError(
            f"{error_message} The upstream response shape was invalid.",
            502,
            error_code,
        )
    return payload


def _format_http_error_message(message: str, exc: httpx.HTTPStatusError) -> str:
    response = exc.response
    if response.status_code in {400, 401, 403}:
        detail = "Google rejected the request. Reconnect the source and try again."
    else:
        detail = f"Upstream returned HTTP {response.status_code}."
    return f"{message} {detail}"


def _sync_google_calendar_live(
    db: Session,
    row: ConnectorInstanceModel,
) -> ConnectorSyncResult:
    account_email = (
        str(
            get_setting_value_or_default(
                db,
                f"{GOOGLE_CALENDAR_SOURCE_PREFIX}.account_email",
                DEFAULT_SOURCE_EMAILS[GOOGLE_CALENDAR_CONNECTOR_ID],
            )
        ).strip()
        or DEFAULT_SOURCE_EMAILS[GOOGLE_CALENDAR_CONNECTOR_ID]
    )
    read_calendars = get_setting_value_or_default(
        db, f"{GOOGLE_CALENDAR_SOURCE_PREFIX}.read_calendars", ["primary"]
    )
    if not isinstance(read_calendars, list):
        read_calendars = ["primary"]
    selected_calendars = [str(item).strip() for item in read_calendars if str(item).strip()]
    if not selected_calendars:
        row.last_error = None
        db.commit()
        db.refresh(row)
        write_log(
            db,
            severity="info",
            stage="connector_polling_completed",
            message="Google Calendar sync skipped because no calendars are selected",
            related_ids={"connector_instance_id": row.id},
            details={"connector_id": row.connector_id},
        )
        return ConnectorSyncResult(
            instance=_serialize_instance(row),
            outcome="noop",
            message="No Google Calendar sources are selected for import.",
        )

    auto_import = bool(
        get_setting_value_or_default(db, "calendar.auto_import_calendar_items", True)
    )
    locked_default = bool(
        get_setting_value_or_default(db, "calendar.external_events_locked_by_default", True)
    )

    try:
        access_token = _get_google_calendar_access_token(db)
        available_calendars = _serialize_google_calendar_list_entries(
            _fetch_google_calendar_list(access_token)
        )
        _upsert_setting(
            db,
            f"{GOOGLE_CALENDAR_SOURCE_PREFIX}.available_calendars",
            available_calendars,
        )
        items = _fetch_live_google_calendar_items(
            access_token=access_token,
            selected_calendars=selected_calendars,
        )
    except TaskOSError as exc:
        row.last_error = exc.message
        db.commit()
        db.refresh(row)
        write_log(
            db,
            severity="warning",
            stage="connector_polling_failed",
            message="Connector sync failed because Google Calendar OAuth data could not be read",
            related_ids={"connector_instance_id": row.id},
            details={"connector_id": row.connector_id, "error": exc.message},
        )
        return ConnectorSyncResult(
            instance=_serialize_instance(row),
            outcome="error",
            message=row.last_error,
        )

    created_events = 0
    updated_events = 0
    created_drafts = 0
    updated_drafts = 0

    for item in items:
        input_id = _upsert_google_calendar_input(db, row.id, account_email, item)
        if auto_import:
            _, created = _upsert_google_calendar_work_item(
                db,
                row.id,
                account_email,
                input_id,
                item,
                locked_default,
            )
            if created:
                created_events += 1
            else:
                updated_events += 1
            _mark_google_calendar_draft_confirmed(db, item.calendar_id, item.external_event_id)
            write_log(
                db,
                severity="info",
                stage="calendar_import_upserted",
                message="Google Calendar event imported into confirmed work items",
                related_ids={"connector_instance_id": row.id, "input_id": input_id},
                details={
                    "connector_id": row.connector_id,
                    "calendar_id": item.calendar_id,
                    "external_event_id": item.external_event_id,
                    "auth_mode": "oauth_localhost",
                },
            )
        else:
            _, created = _upsert_google_calendar_draft(db, input_id, item)
            if created:
                created_drafts += 1
            else:
                updated_drafts += 1
            write_log(
                db,
                severity="info",
                stage="calendar_draft_upserted",
                message="Google Calendar event imported into Inbox review",
                related_ids={"connector_instance_id": row.id, "input_id": input_id},
                details={
                    "connector_id": row.connector_id,
                    "calendar_id": item.calendar_id,
                    "external_event_id": item.external_event_id,
                    "auth_mode": "oauth_localhost",
                },
            )

    row.last_error = None
    db.commit()
    db.refresh(row)
    write_log(
        db,
        severity="info",
        stage="connector_polling_completed",
        message="Google Calendar sync completed against the live calendars",
        related_ids={"connector_instance_id": row.id},
        details={
            "connector_id": row.connector_id,
            "auth_mode": "oauth_localhost",
            "import_mode": "confirmed_work_item" if auto_import else "draft_review",
            "created_events": created_events,
            "updated_events": updated_events,
            "created_drafts": created_drafts,
            "updated_drafts": updated_drafts,
            "selected_calendars": selected_calendars,
        },
    )
    return ConnectorSyncResult(
        instance=_serialize_instance(row),
        outcome="success",
        message=(
            f"Imported {created_events} new Google Calendar events and updated {updated_events}."
            if auto_import
            else (
                f"Created {created_drafts} Google Calendar Inbox drafts and updated "
                f"{updated_drafts}."
            )
        ),
    )


def _sync_google_calendar_stub(
    db: Session,
    row: ConnectorInstanceModel,
) -> ConnectorSyncResult:
    auth_state = str(
        get_setting_value_or_default(
            db, f"{GOOGLE_CALENDAR_SOURCE_PREFIX}.auth_state", "disconnected"
        )
    )
    if auth_state != "stub_connected":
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

    account_email = (
        str(
            get_setting_value_or_default(
                db,
                f"{GOOGLE_CALENDAR_SOURCE_PREFIX}.account_email",
                DEFAULT_SOURCE_EMAILS[GOOGLE_CALENDAR_CONNECTOR_ID],
            )
        ).strip()
        or DEFAULT_SOURCE_EMAILS[GOOGLE_CALENDAR_CONNECTOR_ID]
    )
    read_calendars = get_setting_value_or_default(
        db, f"{GOOGLE_CALENDAR_SOURCE_PREFIX}.read_calendars", ["primary"]
    )
    if not isinstance(read_calendars, list):
        read_calendars = ["primary"]
    selected_calendars = [str(item).strip() for item in read_calendars if str(item).strip()]
    if not selected_calendars:
        row.last_error = None
        db.commit()
        db.refresh(row)
        write_log(
            db,
            severity="info",
            stage="connector_polling_completed",
            message="Google Calendar sync skipped because no calendars are selected",
            related_ids={"connector_instance_id": row.id},
            details={"connector_id": row.connector_id},
        )
        return ConnectorSyncResult(
            instance=_serialize_instance(row),
            outcome="noop",
            message="No Google Calendar sources are selected for import.",
        )

    auto_import = bool(
        get_setting_value_or_default(db, "calendar.auto_import_calendar_items", True)
    )
    locked_default = bool(
        get_setting_value_or_default(db, "calendar.external_events_locked_by_default", True)
    )
    items = _build_google_calendar_stub_items(selected_calendars)

    created_events = 0
    updated_events = 0
    created_drafts = 0
    updated_drafts = 0

    for item in items:
        input_id = _upsert_google_calendar_input(db, row.id, account_email, item)
        if auto_import:
            _, created = _upsert_google_calendar_work_item(
                db,
                row.id,
                account_email,
                input_id,
                item,
                locked_default,
            )
            if created:
                created_events += 1
            else:
                updated_events += 1
            _mark_google_calendar_draft_confirmed(db, item.calendar_id, item.external_event_id)
            write_log(
                db,
                severity="info",
                stage="calendar_import_upserted",
                message="Google Calendar event imported into confirmed work items",
                related_ids={"connector_instance_id": row.id, "input_id": input_id},
                details={
                    "connector_id": row.connector_id,
                    "calendar_id": item.calendar_id,
                    "external_event_id": item.external_event_id,
                },
            )
        else:
            _, created = _upsert_google_calendar_draft(db, input_id, item)
            if created:
                created_drafts += 1
            else:
                updated_drafts += 1
            write_log(
                db,
                severity="info",
                stage="calendar_draft_upserted",
                message="Google Calendar event imported into Inbox review",
                related_ids={"connector_instance_id": row.id, "input_id": input_id},
                details={
                    "connector_id": row.connector_id,
                    "calendar_id": item.calendar_id,
                    "external_event_id": item.external_event_id,
                },
            )

    row.last_error = None
    db.commit()
    db.refresh(row)
    details = {
        "connector_id": row.connector_id,
        "import_mode": "confirmed_work_item" if auto_import else "draft_review",
        "created_events": created_events,
        "updated_events": updated_events,
        "created_drafts": created_drafts,
        "updated_drafts": updated_drafts,
        "selected_calendars": selected_calendars,
    }
    write_log(
        db,
        severity="info",
        stage="connector_polling_completed",
        message="Google Calendar sync completed",
        related_ids={"connector_instance_id": row.id},
        details=details,
    )
    if auto_import:
        message = (
            f"Imported {created_events} new Google Calendar events and updated {updated_events}."
        )
    else:
        message = (
            f"Created {created_drafts} Google Calendar Inbox drafts and updated {updated_drafts}."
        )
    return ConnectorSyncResult(
        instance=_serialize_instance(row), outcome="success", message=message
    )


def _build_gmail_stub_messages(
    selected_labels: list[str],
    fetch_thread_context: bool,
) -> list[GmailStubMessage]:
    reference = datetime.utcnow().replace(minute=0, second=0, microsecond=0)
    items: list[GmailStubMessage] = []
    for index, label in enumerate(selected_labels[:2]):
        label_display = _format_calendar_label(label)
        sender_name = f"Client {label_display}"
        sender_email = f"{label.lower().replace('_', '-').replace(' ', '-')}@example.test"
        subject = f"{label_display} vendor renewal"
        task_title = f"Reply to {label_display} vendor renewal"
        received_at = reference - timedelta(hours=index + 1)
        deadline_at = (reference + timedelta(days=index + 2)).replace(hour=17)
        previous_messages = (
            [
                {
                    "sender": sender_name,
                    "snippet": f"Initial request for the {label_display} vendor renewal summary.",
                },
                {
                    "sender": "You",
                    "snippet": "Acknowledged and asked for the latest budget assumptions.",
                },
            ]
            if fetch_thread_context
            else []
        )
        context_suffix = (
            " Thread context includes the previous request and your latest acknowledgement."
            if fetch_thread_context
            else ""
        )
        raw_text = (
            f"{sender_name} asked you to send the {label_display} vendor renewal summary "
            "by Friday 17:00. "
            "Confirm the budget assumptions and reply with the final note."
        )
        normalized_text = raw_text + context_suffix
        external_message_id = f"gmail-stub-{index}"
        thread_id = f"gmail-thread-{index}"
        deep_link = f"https://mail.google.com/mail/u/0/#inbox/{thread_id}"
        priority_score = (
            78 if any(token in label.lower() for token in ("vip", "star", "important")) else 62
        )
        provider_revision = (
            f"{label}:{fetch_thread_context}:{subject}:{deadline_at.isoformat()}:{priority_score}"
        )
        items.append(
            GmailStubMessage(
                external_message_id=external_message_id,
                thread_id=thread_id,
                label=label,
                subject=subject,
                task_title=task_title,
                sender_name=sender_name,
                sender_email=sender_email,
                received_at=received_at,
                deadline_at=deadline_at,
                deep_link=deep_link,
                raw_text=raw_text,
                normalized_text=normalized_text,
                provider_revision=provider_revision,
                previous_messages=previous_messages,
                priority_score=priority_score,
            )
        )
    return items


def _build_google_calendar_stub_items(
    selected_calendars: list[str],
) -> list[GoogleCalendarStubItem]:
    reference = datetime.utcnow().replace(minute=0, second=0, microsecond=0)
    base_day = reference + timedelta(days=1)
    items: list[GoogleCalendarStubItem] = []
    for index, calendar_id in enumerate(selected_calendars[:2]):
        start_at = base_day + timedelta(days=index)
        start_at = start_at.replace(hour=10 + index * 3)
        duration_minutes = 60 if index == 0 else 90
        end_at = start_at + timedelta(minutes=duration_minutes)
        label = _format_calendar_label(calendar_id)
        title = f"{label} sync review"
        external_event_id = f"gcal-stub-{index}"
        raw_text = f"{title} imported from Google Calendar ({calendar_id})."
        provider_revision = f"{calendar_id}:{start_at.isoformat()}:{end_at.isoformat()}:{title}"
        deep_link = f"https://calendar.google.com/calendar/u/0/r/eventedit/{external_event_id}"
        items.append(
            GoogleCalendarStubItem(
                external_event_id=external_event_id,
                calendar_id=calendar_id,
                title=title,
                start_at=start_at,
                end_at=end_at,
                deep_link=deep_link,
                raw_text=raw_text,
                provider_revision=provider_revision,
            )
        )
    return items


def _upsert_gmail_input(
    db: Session,
    connector_instance_id: str,
    account_email: str,
    item: GmailStubMessage,
) -> tuple[str, bool]:
    existing = _find_gmail_input(db, item.external_message_id)
    input_id = existing.id if existing is not None else str(uuid4())
    now_iso = datetime.utcnow().isoformat()
    payload = CanonicalInput(
        input_id=input_id,
        source={
            "connector_id": GMAIL_CONNECTOR_ID,
            "connector_instance_id": connector_instance_id,
            "account_id": account_email,
            "provider": "gmail",
            "source_type": "email_message",
            "capture_mode": "polling",
            "provider_event_id": item.external_message_id,
            "provider_revision": item.provider_revision,
            "provider_thread_id": item.thread_id,
            "labels": [item.label],
        },
        visibility={
            "text_fidelity": "full_text",
            "thread_fidelity": "full_thread" if item.previous_messages else "single_message",
            "identity_fidelity": "sender_visible",
            "time_fidelity": "provider_message",
            "deep_link_available": True,
            "raw_payload_available": True,
            "traceability_level": "full",
            "limitations": [],
        },
        content={
            "normalized_text": item.normalized_text,
            "raw_text_snapshot": item.raw_text,
            "language": "en-US",
            "content_format": "email_text",
        },
        source_identity={
            "sender_display_name": item.sender_name,
            "sender_id": item.sender_email,
            "recipients": [account_email],
            "is_directed_to_user": True,
        },
        time={
            "occurred_at": item.received_at.isoformat(),
            "received_at": now_iso,
            "timezone": "local",
        },
        thread={
            "thread_id": item.thread_id,
            "thread_title": item.subject,
            "previous_messages": item.previous_messages,
        },
        attachments=[],
        traceability={
            "deep_link": item.deep_link,
            "source_label": f"Gmail / {item.sender_name} / {item.subject}",
            "raw_snapshot_ref": f"gmail/{item.external_message_id}",
            "evidence_available": True,
            "traceability_level": "full",
            "provider_message_id": item.external_message_id,
            "provider_thread_id": item.thread_id,
            "label": item.label,
        },
    )
    if existing is None:
        db.add(CanonicalInputModel(id=input_id, payload_json=payload.model_dump(mode="json")))
    else:
        existing.payload_json = payload.model_dump(mode="json")
    db.commit()
    return input_id, existing is None


def _upsert_google_calendar_input(
    db: Session,
    connector_instance_id: str,
    account_email: str,
    item: GoogleCalendarStubItem,
) -> str:
    existing = _find_google_calendar_input(db, item.calendar_id, item.external_event_id)
    input_id = existing.id if existing is not None else str(uuid4())
    now_iso = datetime.utcnow().isoformat()
    payload = CanonicalInput(
        input_id=input_id,
        source={
            "connector_id": GOOGLE_CALENDAR_CONNECTOR_ID,
            "connector_instance_id": connector_instance_id,
            "account_id": account_email,
            "provider": "google_calendar",
            "source_type": "calendar_event",
            "capture_mode": "polling",
            "provider_event_id": item.external_event_id,
            "provider_revision": item.provider_revision,
            "calendar_id": item.calendar_id,
        },
        visibility={
            "text_fidelity": "summary_only",
            "thread_fidelity": "single_event",
            "identity_fidelity": "account_owner",
            "time_fidelity": "provider_event",
            "deep_link_available": True,
            "raw_payload_available": True,
            "traceability_level": "partial",
            "limitations": [],
        },
        content={
            "normalized_text": item.raw_text,
            "raw_text_snapshot": item.raw_text,
            "language": "en-US",
            "content_format": "calendar_event",
        },
        source_identity={
            "sender_display_name": account_email,
            "sender_id": account_email,
            "recipients": [],
            "is_directed_to_user": False,
        },
        time={
            "occurred_at": item.start_at.isoformat(),
            "received_at": now_iso,
            "timezone": "local",
        },
        thread={
            "thread_id": item.external_event_id,
            "thread_title": item.title,
            "previous_messages": [],
        },
        attachments=[],
        traceability={
            "deep_link": item.deep_link,
            "source_label": f"Google Calendar / {item.calendar_id}",
            "raw_snapshot_ref": f"google_calendar/{item.external_event_id}",
            "evidence_available": True,
            "traceability_level": "partial",
        },
    )
    if existing is None:
        db.add(CanonicalInputModel(id=input_id, payload_json=payload.model_dump(mode="json")))
    else:
        existing.payload_json = payload.model_dump(mode="json")
    db.commit()
    return input_id


def _upsert_gmail_draft(
    db: Session,
    input_id: str,
    item: GmailStubMessage,
) -> tuple[WorkItemDraftModel, bool]:
    existing = _find_gmail_draft(db, item.external_message_id)
    draft_payload = WorkItemDraft(
        draft_id=existing.id if existing is not None else str(uuid4()),
        source_input_ids=[input_id],
        candidate_kind="task",
        candidate_type="gmail_follow_up",
        status="pending_review",
        item_kind=ValueWithConfidence(
            value="task",
            confidence=0.97,
            inference="connector_sync",
            evidence_ids=["gmail-task-kind"],
        ),
        title=ValueWithConfidence(
            value=item.task_title,
            confidence=0.92,
            inference="connector_sync",
            evidence_ids=["gmail-task-title"],
        ),
        project=None,
        requester=ValueWithConfidence(
            value=item.sender_name,
            confidence=0.84,
            inference="connector_sync",
            evidence_ids=["gmail-sender"],
        ),
        time={
            "start_at": None,
            "end_at": None,
            "hard_deadline": {
                "value": item.deadline_at.isoformat(),
                "confidence": 0.86,
                "inference": "connector_sync",
                "evidence_ids": ["gmail-deadline"],
            },
            "soft_deadline": None,
            "preferred_windows": [],
        },
        duration=DurationEstimate(
            estimated_min=45,
            estimated_max=45,
            splittable=False,
            min_chunk_min=45,
            confidence=0.78,
        ),
        constraints={"hard_drafts": [], "soft_drafts": []},
        dependencies=[],
        priority={
            "base_score": item.priority_score,
            "adjusted_score": item.priority_score,
            "confidence": 0.72,
            "reason_codes": ["gmail_follow_up"],
        },
        evidence=[
            {
                "evidence_id": "gmail-task-title",
                "source_input_id": input_id,
                "quote": item.raw_text,
                "deep_link": item.deep_link,
            }
        ],
        traceability={
            "source_label": f"Gmail / {item.sender_name} / {item.subject}",
            "traceability_level": "full",
            "deep_link": item.deep_link,
            "language": "en-US",
            "provider_message_id": item.external_message_id,
            "provider_thread_id": item.thread_id,
            "label": item.label,
        },
        user_edits={},
    )
    if existing is None:
        row = WorkItemDraftModel(
            id=draft_payload.draft_id,
            status=draft_payload.status,
            candidate_kind=draft_payload.candidate_kind,
            title=str(draft_payload.title.value),
            payload_json=draft_payload.model_dump(mode="json"),
        )
        db.add(row)
        db.commit()
        db.refresh(row)
        return row, True

    existing.status = "pending_review"
    existing.candidate_kind = draft_payload.candidate_kind
    existing.title = str(draft_payload.title.value)
    existing.payload_json = draft_payload.model_dump(mode="json")
    db.commit()
    db.refresh(existing)
    return existing, False


def _upsert_google_calendar_work_item(
    db: Session,
    connector_instance_id: str,
    account_email: str,
    input_id: str,
    item: GoogleCalendarStubItem,
    locked_default: bool,
) -> tuple[ConfirmedWorkItemModel, bool]:
    existing = _find_google_calendar_work_item(db, item.calendar_id, item.external_event_id)
    now_iso = datetime.utcnow().isoformat()
    duration_minutes = int((item.end_at - item.start_at).total_seconds() // 60)
    provenance_json = {
        "source": "google_calendar_sync",
        "connector_instance_id": connector_instance_id,
        "source_input_ids": [input_id],
        "provider_event_id": item.external_event_id,
        "calendar_id": item.calendar_id,
        "imported_at": now_iso,
    }
    traceability_json = {
        "deep_link": item.deep_link,
        "source_label": f"Google Calendar / {item.calendar_id}",
        "raw_snapshot_ref": f"google_calendar/{item.external_event_id}",
        "evidence_available": True,
        "traceability_level": "partial",
        "provider_event_id": item.external_event_id,
    }
    payload_json = {
        "origin": "google_calendar_import",
        "external_calendar": {
            "provider": "google_calendar",
            "calendar_id": item.calendar_id,
            "external_event_id": item.external_event_id,
            "provider_revision": item.provider_revision,
            "account_email": account_email,
            "deep_link": item.deep_link,
        },
        "raw_text_snapshot": item.raw_text,
    }
    if existing is None:
        row = ConfirmedWorkItemModel(
            id=str(uuid4()),
            kind="event",
            status="ready",
            title=item.title,
            description=item.raw_text,
            project=None,
            priority_score=45,
            deadline_at=None,
            start_at=item.start_at,
            end_at=item.end_at,
            estimated_duration_min=duration_minutes,
            locked=locked_default,
            provenance_json=provenance_json,
            traceability_json=traceability_json,
            payload_json=payload_json,
        )
        db.add(row)
        db.commit()
        db.refresh(row)
        return row, True

    existing.kind = "event"
    existing.status = "ready"
    existing.title = item.title
    existing.description = item.raw_text
    existing.priority_score = 45
    existing.deadline_at = None
    existing.start_at = item.start_at
    existing.end_at = item.end_at
    existing.estimated_duration_min = duration_minutes
    existing.locked = locked_default
    existing.provenance_json = provenance_json
    existing.traceability_json = traceability_json
    existing.payload_json = payload_json
    db.commit()
    db.refresh(existing)
    return existing, False


def _upsert_google_calendar_draft(
    db: Session,
    input_id: str,
    item: GoogleCalendarStubItem,
) -> tuple[WorkItemDraftModel, bool]:
    existing = _find_google_calendar_draft(db, item.calendar_id, item.external_event_id)
    duration_minutes = int((item.end_at - item.start_at).total_seconds() // 60)
    draft_payload = WorkItemDraft(
        draft_id=existing.id if existing is not None else str(uuid4()),
        source_input_ids=[input_id],
        candidate_kind="event",
        candidate_type="calendar_import",
        status="pending_review",
        item_kind=ValueWithConfidence(
            value="event",
            confidence=0.98,
            inference="connector_sync",
            evidence_ids=["calendar-event-kind"],
        ),
        title=ValueWithConfidence(
            value=item.title,
            confidence=0.95,
            inference="connector_sync",
            evidence_ids=["calendar-event-title"],
        ),
        project=None,
        requester=ValueWithConfidence(
            value=f"Google Calendar / {item.calendar_id}",
            confidence=0.75,
            inference="connector_sync",
            evidence_ids=["calendar-event-source"],
        ),
        time={
            "start_at": item.start_at.isoformat(),
            "end_at": item.end_at.isoformat(),
            "hard_deadline": None,
            "soft_deadline": None,
            "preferred_windows": [],
        },
        duration=DurationEstimate(
            estimated_min=duration_minutes,
            estimated_max=duration_minutes,
            splittable=False,
            min_chunk_min=duration_minutes,
            confidence=0.95,
        ),
        constraints={"hard_drafts": [], "soft_drafts": []},
        dependencies=[],
        priority={
            "base_score": 40,
            "adjusted_score": 40,
            "confidence": 0.6,
            "reason_codes": ["calendar_import"],
        },
        evidence=[
            {
                "evidence_id": "calendar-event-title",
                "source_input_id": input_id,
                "quote": item.raw_text,
                "deep_link": item.deep_link,
            }
        ],
        traceability={
            "source_label": f"Google Calendar / {item.calendar_id}",
            "traceability_level": "partial",
            "deep_link": item.deep_link,
            "language": "en-US",
            "provider_event_id": item.external_event_id,
            "calendar_id": item.calendar_id,
        },
        user_edits={},
    )
    if existing is None:
        row = WorkItemDraftModel(
            id=draft_payload.draft_id,
            status=draft_payload.status,
            candidate_kind=draft_payload.candidate_kind,
            title=str(draft_payload.title.value),
            payload_json=draft_payload.model_dump(mode="json"),
        )
        db.add(row)
        db.commit()
        db.refresh(row)
        return row, True

    existing.status = "pending_review"
    existing.candidate_kind = draft_payload.candidate_kind
    existing.title = str(draft_payload.title.value)
    existing.payload_json = draft_payload.model_dump(mode="json")
    db.commit()
    db.refresh(existing)
    return existing, False


def _mark_google_calendar_draft_confirmed(
    db: Session,
    calendar_id: str,
    external_event_id: str,
) -> None:
    row = _find_google_calendar_draft(db, calendar_id, external_event_id)
    if row is None or row.status != "pending_review":
        return
    payload = dict(row.payload_json)
    payload["status"] = "confirmed"
    row.status = "confirmed"
    row.payload_json = payload
    db.commit()


def _find_gmail_input(db: Session, external_message_id: str) -> CanonicalInputModel | None:
    for row in db.query(CanonicalInputModel).all():
        payload = row.payload_json if isinstance(row.payload_json, dict) else {}
        source = payload.get("source") if isinstance(payload.get("source"), dict) else {}
        if (
            source.get("connector_id") == GMAIL_CONNECTOR_ID
            and source.get("provider_event_id") == external_message_id
        ):
            return row
    return None


def _find_google_calendar_input(
    db: Session, calendar_id: str | None, external_event_id: str
) -> CanonicalInputModel | None:
    fallback: CanonicalInputModel | None = None
    for row in db.query(CanonicalInputModel).all():
        payload = row.payload_json if isinstance(row.payload_json, dict) else {}
        source = payload.get("source") if isinstance(payload.get("source"), dict) else {}
        if source.get("connector_id") != GOOGLE_CALENDAR_CONNECTOR_ID:
            continue
        if source.get("provider_event_id") != external_event_id:
            continue
        if calendar_id is None or source.get("calendar_id") == calendar_id:
            return row
        if fallback is None and external_event_id.startswith("gcal-stub-"):
            fallback = row
    return fallback


def _find_google_calendar_work_item(
    db: Session, calendar_id: str | None, external_event_id: str
) -> ConfirmedWorkItemModel | None:
    fallback: ConfirmedWorkItemModel | None = None
    for row in db.query(ConfirmedWorkItemModel).all():
        payload = row.payload_json if isinstance(row.payload_json, dict) else {}
        external_calendar = (
            payload.get("external_calendar")
            if isinstance(payload.get("external_calendar"), dict)
            else {}
        )
        if external_calendar.get("external_event_id") != external_event_id:
            continue
        if calendar_id is None or external_calendar.get("calendar_id") == calendar_id:
            return row
        if fallback is None and external_event_id.startswith("gcal-stub-"):
            fallback = row
    return fallback


def _find_gmail_draft(db: Session, external_message_id: str) -> WorkItemDraftModel | None:
    for row in db.query(WorkItemDraftModel).all():
        payload = row.payload_json if isinstance(row.payload_json, dict) else {}
        traceability = (
            payload.get("traceability") if isinstance(payload.get("traceability"), dict) else {}
        )
        if traceability.get("provider_message_id") == external_message_id:
            return row
    return None


def _find_google_calendar_draft(
    db: Session, calendar_id: str | None, external_event_id: str
) -> WorkItemDraftModel | None:
    fallback: WorkItemDraftModel | None = None
    for row in db.query(WorkItemDraftModel).all():
        payload = row.payload_json if isinstance(row.payload_json, dict) else {}
        traceability = (
            payload.get("traceability") if isinstance(payload.get("traceability"), dict) else {}
        )
        if traceability.get("provider_event_id") != external_event_id:
            continue
        if calendar_id is None or traceability.get("calendar_id") == calendar_id:
            return row
        if fallback is None and external_event_id.startswith("gcal-stub-"):
            fallback = row
    return fallback


def _format_calendar_label(calendar_id: str) -> str:
    label = calendar_id.replace("_", " ").replace("-", " ").strip()
    return label.title() or "Primary"


def get_setting_value_or_default(db: Session, key: str, fallback: object) -> object:
    row = db.get(SettingModel, key)
    if row is None:
        return fallback
    return row.value_json


def _get_default_instance(db: Session, connector_id: str) -> ConnectorInstanceModel:
    instance_id = CONNECTOR_INSTANCE_IDS.get(connector_id)
    if not instance_id:
        raise TaskOSError(
            f"Connector does not support connect/disconnect: {connector_id}",
            400,
            "unsupported_connector_auth",
        )
    row = db.get(ConnectorInstanceModel, instance_id)
    if row is None:
        raise TaskOSError(
            f"Unknown connector instance: {instance_id}", 404, "unknown_connector_instance"
        )
    return row


def _get_source_prefix(instance_id: str) -> str:
    prefix = CONNECTOR_SOURCE_PREFIXES.get(instance_id)
    if not prefix:
        raise TaskOSError(
            f"Unsupported connector source: {instance_id}", 400, "unsupported_connector_source"
        )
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
