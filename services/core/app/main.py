from __future__ import annotations

from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

from app.api import (
    analyze,
    connectors,
    data_sync,
    drafts,
    health,
    inputs,
    logs,
    manual,
    models,
    preference_chat,
    rules,
    schedule,
    version,
    work_items,
)
from app.api import (
    help as help_api,
)
from app.api import (
    settings as settings_api,
)
from app.connectors.service import ensure_connector_instances
from app.core.config import settings
from app.core.errors import register_error_handlers
from app.db.session import SessionLocal, init_db
from app.manual.service import sync_manual_entries
from app.settings.service import ensure_default_settings

app = FastAPI(title="TaskOS Core", version=settings.app_version)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        settings.web_origin,
        "http://tauri.localhost",
        "https://tauri.localhost",
        "tauri://localhost",
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:4173",
        "http://127.0.0.1:4173",
    ],
    allow_origin_regex=r"^(https?://(localhost|127\.0\.0\.1|tauri\.localhost)(:\d+)?|tauri://localhost)$",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def attach_request_id(request: Request, call_next):
    request_id = request.headers.get("x-request-id", str(uuid4()))
    response = await call_next(request)
    response.headers["x-request-id"] = request_id
    return response


@app.on_event("startup")
def on_startup() -> None:
    init_db()
    with SessionLocal() as db:
        ensure_default_settings(db)
        ensure_connector_instances(db)
        sync_manual_entries(db)


register_error_handlers(app)
app.include_router(health.router)
app.include_router(version.router)
app.include_router(data_sync.router)
app.include_router(help_api.router)
app.include_router(settings_api.router)
app.include_router(logs.router)
app.include_router(inputs.router)
app.include_router(analyze.router)
app.include_router(drafts.router)
app.include_router(work_items.router)
app.include_router(schedule.router)
app.include_router(preference_chat.router)
app.include_router(rules.router)
app.include_router(manual.router)
app.include_router(models.router)
app.include_router(connectors.router)
