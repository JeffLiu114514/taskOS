from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.data_sync.service import (
    create_local_backup,
    export_data_bundle,
    import_data_bundle,
    list_local_backups,
    restore_local_backup,
)
from app.db.session import get_db
from app.domain.schemas import (
    DataExportBundle,
    DataImportResult,
    LocalBackupRecord,
    LocalBackupRestoreResult,
)

router = APIRouter(prefix="/data", tags=["data-sync"])


@router.get("/export", response_model=DataExportBundle)
def get_data_export(db: Session = Depends(get_db)) -> DataExportBundle:
    return export_data_bundle(db)


@router.post("/import", response_model=DataImportResult)
def post_data_import(
    body: DataExportBundle,
    db: Session = Depends(get_db),
) -> DataImportResult:
    return import_data_bundle(db, body)


@router.get("/backups", response_model=list[LocalBackupRecord])
def get_backups() -> list[LocalBackupRecord]:
    return list_local_backups()


@router.post("/backups", response_model=LocalBackupRecord)
def post_backup(db: Session = Depends(get_db)) -> LocalBackupRecord:
    return create_local_backup(db)


@router.post("/backups/{backup_id}/restore", response_model=LocalBackupRestoreResult)
def post_backup_restore(
    backup_id: str,
    db: Session = Depends(get_db),
) -> LocalBackupRestoreResult:
    return restore_local_backup(db, backup_id)
