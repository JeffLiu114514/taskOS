from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.ai.model_router import get_models_status
from app.ai.schemas import ModelsStatus
from app.db.session import get_db
from app.settings.service import get_settings_map

router = APIRouter(prefix="/models", tags=["models"])


@router.get("/status", response_model=ModelsStatus)
def get_status(db: Session = Depends(get_db)) -> ModelsStatus:
    return get_models_status(get_settings_map(db, prefix="models."))
