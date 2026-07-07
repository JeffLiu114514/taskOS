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


def search_manual_entries(db: Session, query: str, limit: int = 20) -> list[ManualBookEntry]:
    entries = list_manual_entries(db)
    needle = query.strip().lower()
    if not needle:
        return entries[:limit]

    scored = [(_score_manual_entry(entry, needle), entry) for entry in entries]
    matches = [(score, entry) for score, entry in scored if score > 0]
    matches.sort(key=lambda item: (-item[0], item[1].id))
    return [entry for _, entry in matches[:limit]]


def get_manual_entry(db: Session, entry_id: str) -> ManualBookEntry:
    sync_manual_entries(db)
    row = db.get(ManualBookEntryModel, entry_id)
    if row is None:
        raise FileNotFoundError(entry_id)
    return ManualBookEntry.model_validate(row.entry_json)


def _score_manual_entry(entry: ManualBookEntry, needle: str) -> int:
    return (
        _score_text(entry.id, needle, exact=240, contains=140)
        + _score_collection([entry.title.get("zh-CN", ""), entry.title.get("en-US", "")], needle, exact=210, contains=120)
        + _score_collection([entry.summary.get("zh-CN", ""), entry.summary.get("en-US", "")], needle, exact=120, contains=90)
        + _score_collection(entry.aliases, needle, exact=180, contains=110)
        + _score_collection(entry.user_intents, needle, exact=260, contains=180)
        + _score_collection(entry.settings_paths, needle, exact=230, contains=160)
        + _score_collection(entry.steps, needle, exact=90, contains=60)
        + _score_collection(entry.caveats, needle, exact=70, contains=40)
        + _score_collection(entry.related_entries, needle, exact=80, contains=40)
    )


def _score_collection(values: list[str], needle: str, *, exact: int, contains: int) -> int:
    return sum(_score_text(value, needle, exact=exact, contains=contains) for value in values)


def _score_text(value: str, needle: str, *, exact: int, contains: int) -> int:
    haystack = value.strip().lower()
    if not haystack:
        return 0
    if haystack == needle:
        return exact
    if needle in haystack:
        return contains
    return 0
