"""Reload одной статьи из существующего локального источника (issue #8,
ADR-0007): re-classify -> diff со старой записью GAR -> update-in-place по
gar_document_id (metadata PATCH + content PUT, issue #11).

gar-core-api PR #317 добавил PUT /ingestion/documents/{document_id}/content
(update-in-place, id сохраняется). reload_document теперь всегда вызывает
update_document_content() после успешного PATCH метаданных (полный
re-index Docling/chunker/Qdrant локального content_path) -- reload есть
намеренное ручное действие "перезалить статью", условный skip по хешу не
нужен и не добавлен: GAR-схема не хранит content_hash (GAR -- источник
истины метаданных, заводить новое поле только под этот диф избыточно).

Re-crawl исходника передаётся через callback ``recrawl`` и проверяется до
изменения GAR; обычный вызов без callback сохраняет legacy-поведение.

Фасад (ADR-0009): реализация в resolution.py / transaction.py / recovery.py.
"""
from __future__ import annotations

from .recovery import _backup_source, _write_manual_recovery
from .resolution import (
    ReloadConflictError,
    ReloadError,
    ReloadUpstreamError,
    ReloadValidationError,
    _local_content,
    resolve_source_doc,
    resolve_source_doc_from_metadata,
    resolve_source_doc_from_sidecar,
)
from .transaction import ReloadReport, _lock_for, _merge_metadata, reload_document

__all__ = [
    "ReloadError",
    "ReloadValidationError",
    "ReloadConflictError",
    "ReloadUpstreamError",
    "ReloadReport",
    "resolve_source_doc",
    "resolve_source_doc_from_metadata",
    "resolve_source_doc_from_sidecar",
    "reload_document",
    "_local_content",
    "_merge_metadata",
    "_lock_for",
    "_backup_source",
    "_write_manual_recovery",
]