from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.ai.extract_work_item import analyze_input
from app.db.session import get_db
from app.domain.schemas import WorkItemDraft

router = APIRouter(tags=["analyze"])


@router.post("/inputs/{input_id}/analyze", response_model=WorkItemDraft)
def analyze(input_id: str, db: Session = Depends(get_db)) -> WorkItemDraft:
    return analyze_input(db, input_id)
