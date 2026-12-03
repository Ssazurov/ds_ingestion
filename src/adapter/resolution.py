"""Обратный поиск локального source/doc_id и локального файла контента
(issue #8, ADR-0007 п.4): кнопка в админке знает только gar_document_id."""
from __future__ import annotations

import json
from pathlib import Path

from .pipeline import load_state


class ReloadError(RuntimeError):
    """Recoverable reload failure (не найден doc/source/gar_document_id)."""

    status_code = 404


class ReloadValidationError(ReloadError):
    status_code = 422


class ReloadConflictError(ReloadError):
    status_code = 409


class ReloadUpstreamError(ReloadError):
    status_code = 502


def resolve_source_doc(data_dir: Path, gar_document_id: str) -> tuple[str, str]:
    """Обратный поиск (source, doc_id) по gar_document_id среди *.ingested.json
    (issue ds_search#23 / ADR-0007 п.4: кнопка в админке знает только
    gar_document_id из карточки материала, не локальный source/doc_id)."""
    for state_path in sorted(data_dir.glob("*.ingested.json")):
        state = load_state(state_path)
        for doc_id, gid in state.items():
            if gid == gar_document_id:
                return state_path.stem.removesuffix(".ingested"), doc_id
    raise ReloadError(f"no local source/doc_id found for gar_document_id={gar_document_id!r}")


def resolve_source_doc_from_metadata(raw_dir: Path, metadata: dict) -> tuple[str, str]:
    """Find local source/doc_id for legacy state files without GAR IDs.

    Older ``*.ingested.json`` files contain only a list of doc IDs.  Match the
    GAR document to its local sidecar by stable source URL (title is a weaker
    fallback for old records without URL metadata).
    """
    source_url = metadata.get("source_url") or metadata.get("canonical_url")
    title = metadata.get("title")
    title_match: tuple[str, str] | None = None
    for json_path in sorted(raw_dir.glob("*/*.json")):
        try:
            local = json.loads(json_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if source_url and local.get("source_url") == source_url:
            return json_path.parent.name, json_path.stem
        if title and title_match is None and local.get("title") == title:
            title_match = (json_path.parent.name, json_path.stem)
    if title_match:
        return title_match
    raise ReloadError("no local source/doc_id matches GAR document metadata")


def resolve_source_doc_from_sidecar(raw_dir: Path, gar_document_id: str) -> tuple[str, str]:
    """Документ удалён из GAR, но id остался в sidecar ds_search: ищем по нему."""
    for json_path in sorted(raw_dir.glob("*/*.json")):
        try:
            local = json.loads(json_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if isinstance(local, dict) and local.get("gar_document_id") == gar_document_id:
            return json_path.parent.name, json_path.stem
    raise ReloadError(f"no local source/doc_id found for gar_document_id={gar_document_id!r}")


def _local_content(meta: dict, json_path: Path) -> Path:
    """content_path в sidecar записан ds-search контейнером (/app/data/...);
    в ds-ingestion тот же файл лежит рядом с .json — берём по имени."""
    raw = meta.get("content_path")
    if not raw:
        raise ReloadError(f"content_path отсутствует в {json_path.name}")
    p = Path(raw)
    local = p if p.is_file() else json_path.parent / p.name
    if not local.is_file():
        raise ReloadError(f"файл контента не найден: {local}")
    return local