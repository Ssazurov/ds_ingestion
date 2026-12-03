"""Резервные копии и ручное восстановление при сбое reload (ADR-0007)."""
from __future__ import annotations

import json
import shutil
from pathlib import Path


def _backup_source(source_dir: Path, json_path: Path, content_path: Path, correlation_id: str) -> Path:
    """Save pre-reload source files for operator recovery."""
    backup_dir = source_dir / ".reload-backups" / correlation_id
    backup_dir.mkdir(parents=True, exist_ok=False)
    shutil.copy2(json_path, backup_dir / json_path.name)
    if content_path.is_file():
        shutil.copy2(content_path, backup_dir / content_path.name)
    return backup_dir


def _write_manual_recovery(backup_dir: Path, document_id: str, error: Exception) -> None:
    """Persist recovery instructions when metadata rollback also fails."""
    (backup_dir / "manual_recovery.json").write_text(
        json.dumps({
            "status": "manual_recovery",
            "document_id": document_id,
            "error": str(error),
            "backup_dir": str(backup_dir),
        }, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )