from __future__ import annotations

from sqlalchemy.orm import Session

from app.ai.model_router import run_work_item_extraction
from app.core.errors import TaskOSError
from app.db.models import CanonicalInputModel, WorkItemDraftModel
from app.domain.schemas import WorkItemDraft
from app.logs.service import write_log
from app.settings.service import get_settings_map


def analyze_input(db: Session, input_id: str) -> WorkItemDraft:
    input_row = db.get(CanonicalInputModel, input_id)
    if input_row is None:
        raise TaskOSError(f"Input not found: {input_id}", 404, "input_not_found")

    payload = input_row.payload_json
    content = payload["content"]
    source_label = str(payload["traceability"].get("source_label") or "Unknown Source")
    try:
        result = run_work_item_extraction(
            input_id=input_id,
            input_text=content["normalized_text"],
            language_hint=content["language"],
            source_label=source_label,
            settings_map=get_settings_map(db, prefix="models."),
        )
    except TaskOSError as exc:
        write_log(
            db,
            severity="error",
            stage="analyze_failed",
            message=exc.code,
            related_ids={"input_id": input_id},
            details={"source_label": source_label, "error": exc.message},
        )
        raise
    write_log(
        db,
        severity="info",
        stage="analyze",
        message="Model extraction completed",
        related_ids={"input_id": input_id},
        details={"model_id": result.model_id, "latency_ms": result.latency_ms},
    )
    if not result.parsed_json:
        raise TaskOSError("No draft could be derived from the input.", 422, "no_draft_generated")

    draft = WorkItemDraft.model_validate(result.parsed_json)
    row = WorkItemDraftModel(
        id=draft.draft_id,
        status=draft.status,
        candidate_kind=draft.candidate_kind,
        title=str(draft.title.value),
        payload_json=draft.model_dump(mode="json"),
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    write_log(
        db,
        severity="info",
        stage="draft_created",
        message="Draft persisted",
        related_ids={"input_id": input_id, "draft_id": draft.draft_id},
        details={"candidate_kind": draft.candidate_kind},
    )
    return draft
