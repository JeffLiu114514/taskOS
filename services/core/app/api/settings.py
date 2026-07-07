from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.domain.schemas import SettingRecord, SettingsMeta, SettingUpdateRequest
from app.settings.service import get_setting_value, get_settings_meta, list_settings, update_setting

router = APIRouter(prefix="/settings", tags=["settings"])


@router.get("", response_model=list[SettingRecord])
def get_settings(db: Session = Depends(get_db)) -> list[SettingRecord]:
    return list_settings(db)


@router.get("/meta", response_model=SettingsMeta)
def get_settings_metadata() -> SettingsMeta:
    return get_settings_meta()


@router.get("/{key}", response_model=SettingRecord)
def get_setting(key: str, db: Session = Depends(get_db)) -> SettingRecord:
    value = get_setting_value(db, key)
    settings_list = [item for item in list_settings(db) if item.key == key]
    if settings_list:
        return settings_list[0]
    raise ValueError(f"Setting not found: {key}")


@router.patch("/{key}", response_model=SettingRecord)
def patch_setting(key: str, body: SettingUpdateRequest, db: Session = Depends(get_db)) -> SettingRecord:
    return update_setting(db, key, body.value_json)
