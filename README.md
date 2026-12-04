# ds_ingestion

RAG-индексация: загрузка статей из `ds_search` в существующий пайплайн GAR
(Docling intake -> chunker -> Qdrant). Свой RAG не строит — использует
`gar-core-api` через `/ingestion/*` и `/datasets/*/metadata-fields`
(ADR-0001, ADR-0023).

- Репозиторий: `Ssazurov/ds_ingestion` (default `main`), вложен и gitignored в `ds`.
- Сервис `ds-ingestion` (Docker, порт 8200), код запечён в образ.

## Структура

```
src/
├── adapter/
│   ├── api.py            # FastAPI HTTP API (:8200): /reload, /reload_by_gar_id, /resolve_by_gar_id
│   ├── auth.py           # X-Ingestion-Key + rate-limit per doc_id (ADR-0008)
│   ├── cli.py            # CLI: python -m src.adapter.cli <source> [--dry-run]
│   ├── convert.py        # проверка допустимого формата (.pdf/.md/.docx)
│   ├── pipeline.py       # ingest: sidecar-json -> метаданные GAR -> POST /ingestion/documents
│   ├── reload.py         # фасад reload (ADR-0001): реэкспорт публичного API
│   ├── resolution.py     # reverse-поиск (source, doc_id) по gar_document_id, классы ошибок, _local_content
│   ├── transaction.py    # транзакция reload: diff -> PATCH metadata -> PUT content (rollback), per-doc lock
│   └── recovery.py       # backup исходников + manual_recovery при сбое
└── gar_client/
    ├── client.py         # httpx-клиент gar-core-api (/ingestion/*, /datasets/*/metadata-fields)
    ├── config.py         # Settings из переменных окружения (.env)
    └── metadata_fields.py# bootstrap доменной схемы метаданных (ensure_domain_schema)
```

`reload.py` — тонкий фасад; реализация в `resolution.py` / `transaction.py` /
`recovery.py`. Приватные хелперы `pipeline.py` публичны
(`METADATA_KEYS`, `build_select_mapping`, `load_state`, `save_state`,
`normalize_payload`) и переиспользуются reload-модулями.

## Поток ingest (issue #5)

`cli.py` -> `load_settings()` -> `GarClient.ensure_dataset()` ->
`ensure_domain_schema()` -> `pipeline.run_adapter()`.

Для каждого `data/raw/<source>/*.json` (ds_search):

1. пропуск по `license` (`deny`/`pending_manual_review`) и
   `content_status` (`rejected_thin_content`);
2. `ensure_allowed_format()` — только `.pdf/.md/.docx`;
3. `normalize_payload()` — select-поля нормализуются из русских label в value
   GAR; невалидное значение отбрасывается;
4. `publish_permission` -> `not_set` (только первичный ingest, если поле есть в GAR);
5. `reading_time_min` для `doc_type=article` (ADR-0017);
6. `POST /ingestion/documents`.

Идемпотентность: `data/<source>.ingested.json` (`doc_id -> gar_document_id`),
повторный запуск пропускает уже загруженные.

## Поток reload (issue #8, ADR-0007/0009/0010)

`api.py` (`/reload`, `/reload_by_gar_id`) -> `resolution.py` (обратный поиск
`source/doc_id` по `gar_document_id`: state -> metadata -> sidecar) ->
`transaction.reload_document()`:

1. `load_state`, `get_document` (старые метаданные);
2. опциональный staged `recrawl` (callback) с проверкой `canonical_url`;
3. diff/merge с сохранением вручную правленных полей (ADR-0007 п.2);
4. `PATCH` метаданных, затем `PUT .../content` (update-in-place, id сохраняется);
5. при сбое PUT — rollback метаданных; при сбое rollback — `manual_recovery.json`
   в `.reload-backups/<correlation_id>/` (`recovery.py`);
6. per-document lock (`ReloadConflictError` при параллельном reload).

## Конфигурация (env)

| Переменная | По умолчанию | Назначение |
|---|---|---|
| `GAR_CORE_API_URL` | `http://127.0.0.1:8100` | адрес gar-core-api |
| `GAR_TENANT_ID` | — | `X-Tenant-ID` |
| `GAR_USER_ID` | `ds-ingestion-adapter` | `X-User-ID` |
| `GAR_DATASET_NAME` | `sindrom-dauna` | имя датасета |
| `GAR_REQUEST_TIMEOUT_S` | `660` | таймаут запроса (>= 600s Docling) |
| `DS_SEARCH_ROOT` | `../ds_search` | корень ds_search (`data/raw`, `.venv`) |
| `INGESTION_API_KEY` | — | `X-Ingestion-Key`; обязателен при `ENV=prod` |
| `ENV` | `dev` | `prod` включает auth |

## Запуск и тесты

- Сервис: `uvicorn src.adapter.api:app --host 0.0.0.0 --port 8200`
  (Docker `ds-ingestion`, пересборка — `deploy/scripts/rebuild.sh ds-ingestion`).
- CLI: `python -m src.adapter.cli <source> [--dry-run]`.
- Тесты: `.venv/bin/python -m pytest` (pytest-xdist, `-n auto`).