from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.models import ManualBookEntryModel
from app.domain.schemas import ManualBookEntry


def _load_manual_source() -> dict:
    manual_dir = settings.repo_root / "docs" / "manual-book"
    index = json.loads((manual_dir / "manual-index.json").read_text(encoding="utf-8"))
    return index


def sync_manual_entries(db: Session) -> None:
    index = _load_manual_source()
    manual_dir = settings.repo_root / "docs" / "manual-book" / "entries"
    for entry in index["entries"]:
        markdown_path = manual_dir / f"{entry['id']}.md"
        payload = {**entry, "markdown": markdown_path.read_text(encoding="utf-8")}
        row = db.get(ManualBookEntryModel, entry["id"])
        if row is None:
            row = ManualBookEntryModel(
                id=entry["id"],
                title_zh=entry["title"]["zh-CN"],
                title_en=entry["title"]["en-US"],
                summary_zh=entry["summary"]["zh-CN"],
                summary_en=entry["summary"]["en-US"],
                source_path=str(Path("docs/manual-book/entries") / f"{entry['id']}.md"),
                entry_json=payload,
                updated_at=datetime.utcnow(),
            )
            db.add(row)
        else:
            row.title_zh = entry["title"]["zh-CN"]
            row.title_en = entry["title"]["en-US"]
            row.summary_zh = entry["summary"]["zh-CN"]
            row.summary_en = entry["summary"]["en-US"]
            row.source_path = str(Path("docs/manual-book/entries") / f"{entry['id']}.md")
            row.entry_json = payload
            row.updated_at = datetime.utcnow()
    db.commit()


def list_manual_entries(db: Session) -> list[ManualBookEntry]:
    sync_manual_entries(db)
    rows = db.query(ManualBookEntryModel).order_by(ManualBookEntryModel.id.asc()).all()
    return [ManualBookEntry.model_validate(row.entry_json) for row in rows]


def get_manual_entry(db: Session, entry_id: str) -> ManualBookEntry:
    sync_manual_entries(db)
    row = db.get(ManualBookEntryModel, entry_id)
    if row is None:
        raise FileNotFoundError(entry_id)
    return ManualBookEntry.model_validate(row.entry_json)
