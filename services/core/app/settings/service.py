from __future__ import annotations

from datetime import datetime

from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.errors import TaskOSError
from app.db.models import SettingModel
from app.domain.schemas import SettingRecord, SettingsMeta
from app.settings.defaults import DEFAULT_SETTINGS


def ensure_default_settings(db: Session) -> None:
    payloads = [
        {
            "key": key,
            "value_json": value,
            "updated_at": datetime.utcnow(),
        }
        for key, value in DEFAULT_SETTINGS.items()
    ]
    if not payloads:
        return
    statement = sqlite_insert(SettingModel).values(payloads)
    statement = statement.on_conflict_do_nothing(index_elements=["key"])
    db.execute(statement)


def list_settings(db: Session) -> list[SettingRecord]:
    ensure_default_settings(db)
    rows = db.query(SettingModel).order_by(SettingModel.key.asc()).all()
    return [
        SettingRecord(key=row.key, value_json=row.value_json, updated_at=row.updated_at)
        for row in rows
    ]


def get_settings_map(db: Session, *, prefix: str | None = None) -> dict[str, object]:
    items = list_settings(db)
    if prefix is not None:
        items = [item for item in items if item.key.startswith(prefix)]
    return {item.key: item.value_json for item in items}


def get_settings_meta() -> SettingsMeta:
    return SettingsMeta(
        environment=settings.env,
        vault_path=str(settings.vault_dir),
        db_path=str(settings.db_file),
    )


def get_setting_value(db: Session, key: str) -> object:
    ensure_default_settings(db)
    row = db.get(SettingModel, key)
    if row is None:
        raise TaskOSError(f"Unknown setting key: {key}", 404, "unknown_setting")
    return row.value_json


def update_setting(db: Session, key: str, value: object) -> SettingRecord:
    if key not in DEFAULT_SETTINGS:
        raise TaskOSError(f"Unknown setting key: {key}", 404, "unknown_setting")
    ensure_default_settings(db)
    row = db.get(SettingModel, key)
    if row is None:
        row = SettingModel(key=key, value_json=value, updated_at=datetime.utcnow())
        db.add(row)
    else:
        row.value_json = value
        row.updated_at = datetime.utcnow()
    db.commit()
    db.refresh(row)
    return SettingRecord(key=row.key, value_json=row.value_json, updated_at=row.updated_at)
