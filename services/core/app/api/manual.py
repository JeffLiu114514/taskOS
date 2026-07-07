from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.domain.schemas import ManualBookEntry
from app.manual.service import get_manual_entry, list_manual_entries, search_manual_entries

router = APIRouter(prefix="/manual", tags=["manual"])


@router.get("/index", response_model=list[ManualBookEntry])
def manual_index(db: Session = Depends(get_db)) -> list[ManualBookEntry]:
    return list_manual_entries(db)


@router.get("/search", response_model=list[ManualBookEntry])
def manual_search(
    q: str = Query(default=""),
    limit: int = Query(default=20, ge=1, le=50),
    db: Session = Depends(get_db),
) -> list[ManualBookEntry]:
    return search_manual_entries(db, q, limit)


@router.get("/entries/{entry_id}", response_model=ManualBookEntry)
def manual_entry(entry_id: str, db: Session = Depends(get_db)) -> ManualBookEntry:
    return get_manual_entry(db, entry_id)
