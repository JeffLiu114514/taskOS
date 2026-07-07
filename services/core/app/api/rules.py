from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.db.models import ActiveRuleModel, RuleDraftModel
from app.db.session import get_db
from app.domain.schemas import RuleDraft

router = APIRouter(prefix="/rules", tags=["rules"])


@router.get("/drafts", response_model=list[RuleDraft])
def list_rule_drafts(db: Session = Depends(get_db)) -> list[RuleDraft]:
    rows = db.query(RuleDraftModel).order_by(RuleDraftModel.created_at.desc()).all()
    return [
        RuleDraft(
            id=row.id,
            status=row.status,
            title=row.title,
            rule_kind=row.rule_kind,
            payload=row.payload_json,
        )
        for row in rows
    ]


@router.get("", response_model=list[RuleDraft])
def list_active_rules(db: Session = Depends(get_db)) -> list[RuleDraft]:
    rows = db.query(ActiveRuleModel).order_by(ActiveRuleModel.created_at.desc()).all()
    return [
        RuleDraft(
            id=row.id,
            status="active",
            title=row.title,
            rule_kind=row.rule_kind,
            payload=row.payload_json,
        )
        for row in rows
    ]


@router.post("/{rule_id}/confirm", response_model=RuleDraft)
def confirm_rule(rule_id: str, db: Session = Depends(get_db)) -> RuleDraft:
    row = db.get(RuleDraftModel, rule_id)
    if row is None:
        raise ValueError(f"Rule draft not found: {rule_id}")
    row.status = "confirmed"
    active = ActiveRuleModel(
        id=row.id,
        title=row.title,
        rule_kind=row.rule_kind,
        payload_json=row.payload_json,
    )
    db.add(active)
    db.commit()
    return RuleDraft(
        id=row.id,
        status="active",
        title=row.title,
        rule_kind=row.rule_kind,
        payload=row.payload_json,
    )
