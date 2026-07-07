from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.connectors.service import ensure_connector_instances, list_connector_instances
from app.core.config import settings as app_settings
from app.core.errors import TaskOSError
from app.db.models import (
    ActiveRuleModel,
    CanonicalInputModel,
    ConfirmedWorkItemModel,
    ConnectorInstanceModel,
    LogEventModel,
    PreferenceMessageModel,
    RuleDraftModel,
    ScheduleBlockModel,
    SettingModel,
    WorkItemDraftModel,
)
from app.domain.schemas import (
    ActiveRuleRecord,
    CanonicalInput,
    ConfirmedWorkItem,
    ConnectorInstance,
    DataExportBundle,
    DataImportResult,
    DataSnapshotCounts,
    LocalBackupRecord,
    LocalBackupRestoreResult,
    LogEvent,
    PreferenceMessageRecord,
    RuleDraft,
    ScheduleBlock,
    SettingRecord,
    WorkItemDraft,
)
from app.logs.service import list_logs
from app.settings.service import ensure_default_settings, list_settings

BACKUP_DIR_NAME = "backups"


def export_data_bundle(db: Session) -> DataExportBundle:
    ensure_default_settings(db)
    ensure_connector_instances(db)

    settings_rows = list_settings(db)
    connector_instances = list_connector_instances(db)
    canonical_inputs = [
        CanonicalInput.model_validate(row.payload_json)
        for row in db.query(CanonicalInputModel).order_by(CanonicalInputModel.created_at.asc()).all()
    ]
    work_item_drafts = [
        WorkItemDraft.model_validate(row.payload_json)
        for row in db.query(WorkItemDraftModel).order_by(WorkItemDraftModel.created_at.asc()).all()
    ]
    confirmed_work_items = [
        _serialize_work_item(row)
        for row in db.query(ConfirmedWorkItemModel)
        .order_by(ConfirmedWorkItemModel.created_at.asc())
        .all()
    ]
    schedule_blocks = [
        _serialize_schedule_block(row)
        for row in db.query(ScheduleBlockModel).order_by(ScheduleBlockModel.start_at.asc()).all()
    ]
    preference_messages = [
        PreferenceMessageRecord(
            id=row.id,
            role=row.role,
            text=row.text,
            created_at=row.created_at,
        )
        for row in db.query(PreferenceMessageModel)
        .order_by(PreferenceMessageModel.created_at.asc())
        .all()
    ]
    rule_drafts = [
        RuleDraft(
            id=row.id,
            status=row.status,
            title=row.title,
            rule_kind=row.rule_kind,
            payload=row.payload_json,
        )
        for row in db.query(RuleDraftModel).order_by(RuleDraftModel.created_at.asc()).all()
    ]
    active_rules = [
        ActiveRuleRecord(
            id=row.id,
            title=row.title,
            rule_kind=row.rule_kind,
            payload=row.payload_json,
            created_at=row.created_at,
        )
        for row in db.query(ActiveRuleModel).order_by(ActiveRuleModel.created_at.asc()).all()
    ]
    log_events = list_logs(db)

    counts = DataSnapshotCounts(
        settings=len(settings_rows),
        connector_instances=len(connector_instances),
        canonical_inputs=len(canonical_inputs),
        work_item_drafts=len(work_item_drafts),
        confirmed_work_items=len(confirmed_work_items),
        schedule_blocks=len(schedule_blocks),
        preference_messages=len(preference_messages),
        rule_drafts=len(rule_drafts),
        active_rules=len(active_rules),
        log_events=len(log_events),
    )
    return DataExportBundle(
        exported_at=datetime.utcnow(),
        app_version=app_settings.app_version,
        counts=counts,
        settings=settings_rows,
        connector_instances=connector_instances,
        canonical_inputs=canonical_inputs,
        work_item_drafts=work_item_drafts,
        confirmed_work_items=confirmed_work_items,
        schedule_blocks=schedule_blocks,
        preference_messages=preference_messages,
        rule_drafts=rule_drafts,
        active_rules=active_rules,
        log_events=log_events,
    )


def import_data_bundle(db: Session, bundle: DataExportBundle) -> DataImportResult:
    _clear_snapshot_tables(db)

    for item in bundle.settings:
        db.add(
            SettingModel(
                key=item.key,
                value_json=item.value_json,
                updated_at=item.updated_at,
            )
        )

    for item in bundle.connector_instances:
        db.add(
            ConnectorInstanceModel(
                id=item.id,
                connector_id=item.connector_id,
                account_label=item.account_label,
                enabled=item.enabled,
                polling_interval_min=item.polling_interval_min,
                last_sync_at=item.last_sync_at,
                last_error=item.last_error,
                updated_at=datetime.utcnow(),
            )
        )

    for item in bundle.canonical_inputs:
        db.add(CanonicalInputModel(id=item.input_id, payload_json=item.model_dump(mode="json")))

    for item in bundle.work_item_drafts:
        db.add(
            WorkItemDraftModel(
                id=item.draft_id,
                status=item.status,
                candidate_kind=item.candidate_kind,
                title=str(item.title.value),
                created_at=datetime.utcnow(),
                updated_at=datetime.utcnow(),
                payload_json=item.model_dump(mode="json"),
            )
        )

    for item in bundle.confirmed_work_items:
        db.add(
            ConfirmedWorkItemModel(
                id=item.id,
                kind=item.kind,
                status=item.status,
                title=item.title,
                description=item.description,
                project=item.project,
                priority_score=item.priority_score,
                deadline_at=item.deadline_at,
                start_at=item.start_at,
                end_at=item.end_at,
                estimated_duration_min=item.estimated_duration_min,
                locked=item.locked,
                created_at=datetime.utcnow(),
                updated_at=datetime.utcnow(),
                provenance_json=item.provenance,
                traceability_json=item.traceability,
                payload_json=item.payload,
            )
        )

    for item in bundle.schedule_blocks:
        db.add(
            ScheduleBlockModel(
                id=item.id,
                work_item_id=item.work_item_id,
                title=item.title,
                start_at=item.start_at,
                end_at=item.end_at,
                status=item.status,
                reason_codes_json=item.reason_codes,
                created_at=datetime.utcnow(),
                updated_at=datetime.utcnow(),
                payload_json=item.payload,
            )
        )

    for item in bundle.preference_messages:
        db.add(
            PreferenceMessageModel(
                id=item.id,
                role=item.role,
                text=item.text,
                created_at=item.created_at,
            )
        )

    for item in bundle.rule_drafts:
        db.add(
            RuleDraftModel(
                id=item.id,
                status=item.status,
                title=item.title,
                rule_kind=item.rule_kind,
                payload_json=item.payload,
                created_at=datetime.utcnow(),
                updated_at=datetime.utcnow(),
            )
        )

    for item in bundle.active_rules:
        db.add(
            ActiveRuleModel(
                id=item.id,
                title=item.title,
                rule_kind=item.rule_kind,
                payload_json=item.payload,
                created_at=item.created_at,
            )
        )

    for item in bundle.log_events:
        db.add(
            LogEventModel(
                id=item.id,
                timestamp=item.timestamp,
                severity=item.severity,
                stage=item.stage,
                message=item.message,
                related_ids_json=item.related_ids,
                details_json=item.details_json,
            )
        )

    db.commit()
    ensure_default_settings(db)
    ensure_connector_instances(db)
    db.commit()
    return DataImportResult(imported_at=datetime.utcnow(), counts=bundle.counts)


def create_local_backup(db: Session) -> LocalBackupRecord:
    bundle = export_data_bundle(db)
    backup_dir = _backup_dir()
    backup_dir.mkdir(parents=True, exist_ok=True)
    timestamp = bundle.exported_at.strftime("%Y%m%dT%H%M%S%fZ")
    file_name = f"taskos-backup-{timestamp}.json"
    file_path = backup_dir / file_name
    file_path.write_text(
        json.dumps(bundle.model_dump(mode="json"), ensure_ascii=True, indent=2) + "\n",
        encoding="utf-8",
    )
    return _build_backup_record(file_path, bundle)


def list_local_backups() -> list[LocalBackupRecord]:
    backup_dir = _backup_dir()
    if not backup_dir.exists():
        return []
    records: list[LocalBackupRecord] = []
    for file_path in sorted(backup_dir.glob("taskos-backup-*.json"), reverse=True):
        try:
            bundle = DataExportBundle.model_validate(
                json.loads(file_path.read_text(encoding="utf-8"))
            )
        except (OSError, ValueError, TypeError, ValidationError):
            continue
        records.append(_build_backup_record(file_path, bundle))
    return records


def restore_local_backup(db: Session, backup_id: str) -> LocalBackupRestoreResult:
    file_path = _resolve_backup_path(backup_id)
    if not file_path.exists():
        raise TaskOSError(f"Backup not found: {backup_id}", 404, "backup_not_found")
    try:
        bundle = DataExportBundle.model_validate(
            json.loads(file_path.read_text(encoding="utf-8"))
        )
    except (OSError, ValueError, TypeError, ValidationError) as exc:
        raise TaskOSError(
            f"Backup is not a valid TaskOS export: {backup_id}",
            400,
            "invalid_backup_file",
        ) from exc
    import_result = import_data_bundle(db, bundle)
    return LocalBackupRestoreResult(
        backup=_build_backup_record(file_path, bundle),
        import_result=import_result,
    )


def _clear_snapshot_tables(db: Session) -> None:
    for model in (
        ScheduleBlockModel,
        ConfirmedWorkItemModel,
        WorkItemDraftModel,
        CanonicalInputModel,
        LogEventModel,
        PreferenceMessageModel,
        RuleDraftModel,
        ActiveRuleModel,
        ConnectorInstanceModel,
        SettingModel,
    ):
        db.query(model).delete()
    db.commit()


def _serialize_work_item(row: ConfirmedWorkItemModel) -> ConfirmedWorkItem:
    return ConfirmedWorkItem(
        id=row.id,
        kind=row.kind,
        status=row.status,
        title=row.title,
        description=row.description,
        project=row.project,
        priority_score=row.priority_score,
        deadline_at=row.deadline_at,
        start_at=row.start_at,
        end_at=row.end_at,
        estimated_duration_min=row.estimated_duration_min,
        provenance=row.provenance_json,
        traceability=row.traceability_json,
        locked=row.locked,
        payload=row.payload_json,
    )


def _serialize_schedule_block(row: ScheduleBlockModel) -> ScheduleBlock:
    return ScheduleBlock(
        id=row.id,
        work_item_id=row.work_item_id,
        title=row.title,
        start_at=row.start_at,
        end_at=row.end_at,
        status=row.status,
        reason_codes=row.reason_codes_json,
        payload=row.payload_json,
    )


def _backup_dir() -> Path:
    return app_settings.vault_dir / BACKUP_DIR_NAME


def _resolve_backup_path(backup_id: str) -> Path:
    if not backup_id or backup_id in {".", ".."}:
        raise TaskOSError("Invalid backup identifier", 400, "invalid_backup_id")
    backup_dir = _backup_dir().resolve()
    candidate = (backup_dir / backup_id).resolve()
    if candidate.parent != backup_dir:
        raise TaskOSError("Invalid backup identifier", 400, "invalid_backup_id")
    return candidate


def _build_backup_record(file_path: Path, bundle: DataExportBundle) -> LocalBackupRecord:
    return LocalBackupRecord(
        backup_id=file_path.name,
        file_name=file_path.name,
        file_path=str(file_path),
        exported_at=bundle.exported_at,
        size_bytes=file_path.stat().st_size,
        counts=bundle.counts,
    )
