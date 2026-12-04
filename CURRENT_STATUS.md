## 2026-12-03 -- P1b: reload.py → resolution/transaction/recovery (ADR-0001)
- `src/adapter/reload.py` (325) разбит на фасад + `resolution.py` (86) / `transaction.py` (215) / `recovery.py` (28); тела функций перенесены дословно.
- Приватные хелперы `pipeline.py` переименованы в публичные (`METADATA_KEYS`, `build_select_mapping`, `load_state`, `save_state`, `normalize_payload`); приватных импортов `pipeline.py↔reload.py` больше нет.
- Guard: `tests/test_reload_split.py` (≤400, реэкспорт, без приватных импортов). Тесты: 36 passed.
- ADR: docs/adr/0001-reload-modularization.md.

## 2026-12-04 -- гигиена токен-экономии: README, DEBUG-принты, special-case (ADR-0002)
- Добавлен `README.md`: дерево `src/adapter` (api/auth/cli/convert/pipeline + reload-фасад resolution/transaction/recovery) и `src/gar_client` (client/config/metadata_fields), потоки ingest и reload, env-конфиг, запуск/тесты.
- Удалены DEBUG-`print`: `cli.py` (settings), `pipeline.py` (direction/select_mapping, processing, ingest payload).
- Удалён special-case `if doc_id == "prosto-zhit-i-lyubit"` (мёртвый код); dry-run ветка сохранена.
- Guard-тест `tests/test_no_debug_prints.py` (нет DEBUG-print и упоминаний special-case). ADR-0002, decisions.md.
- Проверки: `.venv/bin/python -m pytest` — 41 passed; `py_compile`; `git diff --check`. Функциональность не менялась — rebuild не нужен.

## 2026-09-20 -- issue #35: publish_permission в метаданных (ADR-0018)
- `metadata_fields.py`: `PUBLISH_PERMISSIONS` (not_set/not_required/granted/denied), select-поле `publish_permission` (optional) в `ensure_domain_schema`. Для существующего датасета один раз запустить bootstrap схемы.
- `pipeline.py`: ключ в `_METADATA_KEYS`/`_NORMALIZE_SELECT_KEYS` (наследуется из sidecar-json источника); `apply_publish_permission_default` -> `not_set` только в `run_adapter` и только если поле есть в GAR. Невалидное значение -> отбрасывается -> `not_set`.
- reload: дефолт НЕ ставится; ручной override на статье в GAR сохраняется существующим `_merge_metadata` (GAR != sidecar). Тесты: tests/test_publish_permission.py, pytest 32 passed.
- Заполнение значения в sidecar по реестру источников — задача ds_search (Epic ds_site#91).

## 2026-09-15 -- release 0.1.21 closed; next 0.1.22

- All Project #1 items targeted to 0.1.21 are Done/closed. Release notes published; next release target is 0.1.22.

## 2026-09-15 -- verify: reload 0ff5048e (Папа солнечного ребёнка) успешен

- Сервис `src.adapter.api` перезапущен (подхватить фикс #26), вызван штатный
  `POST /reload_by_gar_id` для `0ff5048e-2c5c-450f-b619-90d6449d8ca6` —
  200, `content_replaced=true`. Legacy slug `doc_id` подтверждён рабочим.
- `«Мам, я хочу как Саид»` (`c844974c-f437-4f1a-98d7-03293b202a99`) — тот же
  класс проблемы, не перезагружен в этой сессии, кандидат на повтор той же
  проверки при необходимости.

## 2026-09-15 -- fix: identity recrawl по canonical_url, не doc_id (PR #27, Closes #26)

- ADR-0010 (`ds/docs/adr/0010-recrawl-identity-canonical-url.md`, амендмент
  ADR-0009 п.2): `doc_id` — локальный ключ state/файлов, не identity.
  Identity recrawl'а — `canonical_url`.
- `reload_document`: убрана проверка `staged_id != doc_id`; добавлена
  проверка `canonical_url` (staged) == `canonical_url` старой записи.
  `staged_id == sha256(canonical_url)[:16]` (внутренняя консистентность
  staged-результата) осталась без изменений.
- Legacy slug `doc_id` (`papa-solnechnogo-rebenka-...`) больше не блокирует
  reload; concретный doc `0ff5048e-2c5c-450f-b619-90d6449d8ca6` разблокирован.
- Тесты: +2 (`test_recrawl_allows_legacy_slug_doc_id`,
  `test_recrawl_rejects_canonical_url_drift`), 13/13 passed.

## 2026-09-15 -- fix: recrawl subprocess venv (PR #25, Closes #24) + найден identity-баг (#26)

- Воспроизведён 404 для reload gar_document_id `0ff5048e-2c5c-450f-b619-90d6449d8ca6`
  (`papa-solnechnogo-...`). По цепочке найдено два разных бага:
  1. `sys.executable` в `recrawl()` — это интерпретатор **ds_ingestion**, у
     него нет `crawl4ai`/зависимостей краулера -> subprocess падает
     `ModuleNotFoundError`, `_do_reload` тихо отдаёт 502 "re-crawl rejected".
     Исправлено: берём `python` из `<ds_search_root>/.venv/bin/python`
     (fallback `sys.executable`). PR #25 (merged), Closes #24.
  2. После фикса (1) вскрылся системный баг: `reload_document`
     (ADR-0009 п.2) требует `staged_id(sha256 canonical_url) == doc_id`,
     но legacy-документы имеют slug `doc_id` (не hash) -> 422 "invalid
     staged identity or metadata" **для всех** таких документов, не
     только для этого. Не чинил вслепую — меняет identity-контракт
     ADR-0009, нужен ADR. Заведён issue #26.
- Итог: конкретный doc из запроса пока НЕ перезагружается (падает на #26).

## 2026-09-15 -- fix: reload FileNotFoundError (python vs python3)

- Баг: `recrawl()` в `src/adapter/api.py` запускал краулер через
  `subprocess.run(["python", ...])`, в окружении нет `python`, только
  `python3` -> `FileNotFoundError` -> кнопка reload в ds_search/ui падала
  404/500. Исправлено на `sys.executable` (PR #23, Closes #21).
- Найден отдельный баг (не исправлен, issue #22): fallback-резолв
  `resolve_source_doc_from_metadata` для legacy-документов без записи в
  `.ingested.json` возвращает raw-категорию (`family_support`) вместо
  реального ключа `SOURCES` из `ds_search/src/crawler/config.py`
  (`downsideup`). Краулер падает `KeyError`, `_do_reload` тихо превращает
  это в "re-crawl rejected" (502). Воспроизведено на
  gar_document_id=c844974c-f437-4f1a-98d7-03293b202a99.

## 2026-09-14 -- ADR-0009: staged recrawl orchestration реализован

- Root ADR: `ds/docs/adr/0009-real-source-recrawl-reload.md`.
- Requirements: `ds/docs/requirements/real-source-recrawl-reload.md`.
- `reload_document` принимает staged crawler callback, проверяет canonical URL,
  стабильный `doc_id`, metadata/content paths до GAR update, сохраняет manual
  metadata и игнорирует `null`; PATCH выполняется до PUT, при ошибке PUT делается
  rollback metadata snapshot, lock действует per GAR document.
- API сохраняет `/reload` и `/reload_by_gar_id`, очищает staging и маппит
  validation/upstream/conflict ошибки в 422/502/409; legacy state резолвится по
  metadata.
- Проверки: `tests/test_reload.py tests/test_auth.py` — 13 passed; `py_compile`;
  `git diff --check`. Остались отдельные live smoke и backup/manual_recovery
  acceptance-сценарии.

## 2026-09-14 -- backup/manual_recovery acceptance slice

- При staged reload перед GAR PATCH сохраняется backup исходных sidecar/content
  в `<source>/.reload-backups/<correlation_id>/`.
- Если PUT content и последующий metadata rollback неуспешны, backup получает
  `manual_recovery.json` с GAR ID, ошибкой и путём восстановления; state не меняется.
- Добавлены тесты backup preservation и manual-recovery marker.
- Live smoke: GAR `/health` — `200`, staged recrawl реального URL
  `alisa-i-chudesa` — exit `0`, стабильный `doc_id=957d4192c8455c1d`, staged
  `.md`/`.json` созданы. Полный API reload не выполнен: текущий `ds_search`
  crawler config содержит только source key `downsideup`, а локальный документ
  находится в `family_support`; это отдельный integration blocker.
- Проверки: focused `pytest` — 15 passed; `py_compile`; `git diff --check`.

## 2026-09-14 -- issue #11: PUT content в reload_document (снят блокер #8)

- gar-core-api PR #317 добавил `PUT /ingestion/documents/{document_id}/content`
  (update-in-place, id сохраняется) -- блокер, описанный ниже в записи по #8,
  снят.
- `GarClient.update_document_content(document_id, file_path)` — вызывает
  новый эндпоинт. `reload_document()` теперь всегда вызывает его после
  успешного PATCH metadata (полный re-index Docling/chunker/Qdrant).
  `ReloadReport.content_replaced: bool` добавлен.
- Условный skip по content-хешу не добавлен: reload -- намеренное ручное
  действие "перезалить статью", GAR-схема не хранит content_hash.
- **Live-проверка выполнена** (локальный gar-core-api, 127.0.0.1:8100,
  пришлось перезапустить процесс -- старый воркер был поднят до мержа PR
  #317/#316 в gar-core-api и не видел новый роут, 404): ingest + reload
  реальной статьи `family_support/alisa-i-chudesa` во временном source_dir/
  state (`/tmp/reload_live_test`, не влияет на прод state) —
  `content_replaced=True`, `status=indexed`, `updated_at` обновился,
  `document_id` стабилен между ingest и reload.
- Тесты: `tests/test_reload.py` — 6/6 passed.
- PR: Ssazurov/ds_ingestion#12, Closes #11.


> Записи до 2026-09-14: [docs/archive/current-status/CURRENT_STATUS-2026-09-13_2026-09-20.md](docs/archive/current-status/CURRENT_STATUS-2026-09-13_2026-09-20.md)
