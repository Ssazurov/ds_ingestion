"""Транзакция reload одной статьи из локального источника (issue #8, ADR-0007):
re-classify -> diff со старой записью GAR -> update-in-place по gar_document_id
(metadata PATCH + content PUT, issue #11) с откатом метаданных при сбое."""
from __future__ import annotations

import hashlib
import json
import logging
import threading
import uuid
from dataclasses import dataclass
from pathlib import Path

from ..gar_client.client import GarClient, GarClientError
from .pipeline import (
    METADATA_KEYS, add_reading_time, build_select_mapping, load_state,
    normalize_payload, save_state,
)
from .recovery import _backup_source, _write_manual_recovery
from .resolution import (
    ReloadConflictError, ReloadError, ReloadUpstreamError, ReloadValidationError,
    _local_content,
)

logger = logging.getLogger(__name__)


_RELOAD_LOCKS: dict[str, threading.Lock] = {}
_LOCKS_GUARD = threading.Lock()


def _lock_for(document_id: str) -> threading.Lock:
    with _LOCKS_GUARD:
        return _RELOAD_LOCKS.setdefault(document_id, threading.Lock())


def _merge_metadata(old_gar: dict, old_source: dict, new: dict) -> tuple[dict, dict, list[str]]:
    merged = dict(old_gar)
    changed: dict = {}
    preserved: list[str] = []
    for key, value in old_gar.items():
        if key not in new and value not in (None, ""):
            preserved.append(key)
    for key, value in new.items():
        if value is None:
            continue
        if key in old_gar and key in old_source and old_gar[key] != old_source[key]:
            if key not in preserved:
                preserved.append(key)
            continue
        if old_gar.get(key) != value:
            changed[key] = value
        merged[key] = value
    return merged, changed, preserved


def _create_missing(client, dataset_id, select_mapping, meta, json_path, state, state_path,
                    doc_id, old_gar_id) -> "ReloadReport":
    from .pipeline import apply_publish_permission_default
    content_path = _local_content(meta, json_path)
    payload = normalize_payload(
        {k: meta.get(k) for k in METADATA_KEYS if meta.get(k) is not None}, select_mapping,
    )
    if "publish_permission" in select_mapping:
        apply_publish_permission_default(payload)
    add_reading_time(payload, content_path)
    try:
        result = client.ingest_document(
            dataset_id=dataset_id, file_path=content_path,
            doc_name=meta.get("title") or doc_id, metadata=payload,
        )
    except GarClientError as exc:
        raise ReloadError(f"create missing document failed for {doc_id}: {exc}") from exc
    new_id = result.get("document_id")
    state[doc_id] = new_id
    save_state(state_path, state)
    try:  # best-effort: sidecar принадлежит ds_search
        meta["gar_document_id"] = new_id
        json_path.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    except OSError:
        logger.warning("sidecar %s not updated with new gar_document_id", json_path)
    logger.info("reload %s: GAR doc %s missing -> created %s", doc_id, old_gar_id, new_id)
    return ReloadReport(doc_id=doc_id, gar_document_id=new_id, changed_fields=payload,
                        preserved_fields=[], content_replaced=True)


@dataclass
class ReloadReport:
    doc_id: str
    gar_document_id: str
    changed_fields: dict
    preserved_fields: list[str]
    content_replaced: bool


def reload_document(
    client: GarClient, dataset_id: str, source_dir: Path, state_path: Path, doc_id: str,
    known_gar_document_id: str | None = None,
    recrawl=None,
) -> ReloadReport:
    json_path = source_dir / f"{doc_id}.json"
    if not json_path.is_file():
        raise ReloadError(f"source doc not found: {json_path}")

    state = load_state(state_path)
    backfill_state = False
    if doc_id not in state:
        if not known_gar_document_id:
            raise ReloadError(f"doc_id {doc_id!r} not in state ({state_path.name}); run initial ingest first")
        # issue #338-followup: документы, загруженные напрямую через
        # ds_search/src/gar_ingest (ADR-006), никогда не проходят через
        # ds_ingestion pipeline и не попадают в {source}.ingested.json —
        # известный gar_document_id из карточки материала достаточен,
        # state дозаполняется для последующих reload.
        # Сохраняем только после успешного update (ниже), иначе неудачный
        # reload оставит в state ложную привязку doc_id -> gar_id.
        state[doc_id] = known_gar_document_id
        backfill_state = True
    gar_document_id = state[doc_id] or known_gar_document_id
    if not gar_document_id:
        raise ReloadError(
            f"doc_id {doc_id!r} has no known gar_document_id in state "
            f"({state_path.name}, legacy формат); нужен повторный полный ingest"
        )

    meta = json.loads(json_path.read_text(encoding="utf-8"))
    select_mapping = build_select_mapping(client, dataset_id)
    try:
        existing = client.get_document(gar_document_id)
    except GarClientError as exc:
        if exc.status_code == 404:
            # Документа нет в GAR (удалён/пересоздан) -- создаём заново из локальных файлов.
            return _create_missing(client, dataset_id, select_mapping, meta, json_path,
                                   state, state_path, doc_id, gar_document_id)
        raise ReloadError(f"failed to fetch existing document {gar_document_id}: {exc}") from exc
    old_meta = existing.get("metadata") or {}

    lock = _lock_for(gar_document_id)
    if not lock.acquire(blocking=False):
        raise ReloadConflictError(f"reload already in progress for {gar_document_id}")
    try:
        if recrawl is not None:
            staged = recrawl(meta.get("source_url") or meta.get("canonical_url"), doc_id)
            if not staged:
                raise ReloadUpstreamError("re-crawl rejected")
            canonical_url = staged.get("canonical_url")
            staged_id = staged.get("doc_id")
            metadata_path = Path(staged.get("metadata_path") or "")
            old_canonical_url = meta.get("canonical_url") or meta.get("source_url")
            # ADR-0010 (амендмент ADR-0009 п.2): identity recrawl'а -- canonical_url,
            # не doc_id. Legacy doc_id -- slug, не sha256(canonical_url); staged_id
            # сверяется только с собственным canonical_url (внутренняя консистентность
            # staged-результата), а стабильность источника -- через canonical_url
            # старой записи, не через doc_id.
            if (not canonical_url or not staged_id or
                    staged_id != hashlib.sha256(canonical_url.encode()).hexdigest()[:16] or
                    not old_canonical_url or canonical_url != old_canonical_url or
                    not metadata_path.is_file()):
                raise ReloadValidationError("invalid staged identity or metadata")
            staged_meta = staged.get("metadata") or {}
            content_path = Path(staged.get("content_path") or "")
            if not isinstance(staged_meta, dict) or not content_path.is_file():
                raise ReloadValidationError("staged content or metadata is missing")
            correlation_id = (staged.get("provenance") or {}).get("correlation_id") or str(uuid.uuid4())
            backup_dir = _backup_source(source_dir, json_path, Path(meta.get("content_path") or ""), correlation_id)
            new_payload = normalize_payload(
                {k: staged_meta.get(k) for k in METADATA_KEYS if staged_meta.get(k) is not None},
                select_mapping,
            )
            add_reading_time(new_payload, content_path)
        else:
            new_payload = normalize_payload(
                {k: meta.get(k) for k in METADATA_KEYS if meta.get(k) is not None},
                select_mapping,
            )
            add_reading_time(new_payload, _local_content(meta, json_path))

    # ADR-0007 п.2: поля, которых нет в новом выводе классификатора, но есть
    # в старой записи (потенциально правились вручную), переносятся as is.
        if recrawl is None:
            preserved = [k for k in old_meta if k not in new_payload and old_meta[k] not in (None, "")]
            merged = {**{k: old_meta[k] for k in preserved}, **new_payload}
            changed = {k: v for k, v in new_payload.items() if old_meta.get(k) != v}
        else:
            merged, changed, preserved = _merge_metadata(old_meta, meta, new_payload)

        try:
            client.update_document_metadata(gar_document_id, merged)
        except GarClientError as exc:
            raise ReloadError(f"update failed for {gar_document_id}: {exc}") from exc

        content_path = content_path if recrawl is not None else _local_content(meta, json_path)
        try:
            client.update_document_content(gar_document_id, content_path)
        except GarClientError as exc:
            try:
                client.update_document_metadata(gar_document_id, old_meta)
            except GarClientError as rollback_exc:
                if recrawl is not None:
                    _write_manual_recovery(backup_dir, gar_document_id, rollback_exc)
                raise ReloadError(f"content replace failed; metadata rollback failed for {gar_document_id}") from exc
            raise ReloadError(f"content replace failed for {gar_document_id}: {exc}") from exc

        if backfill_state:
            save_state(state_path, state)

        logger.info(
            "reload %s -> %s: changed=%s preserved=%s content_replaced=True",
            doc_id, gar_document_id, list(changed), preserved,
        )
        return ReloadReport(
            doc_id=doc_id, gar_document_id=gar_document_id,
            changed_fields=changed, preserved_fields=preserved, content_replaced=True,
        )
    finally:
        lock.release()