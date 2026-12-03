# ADR-0001: Модуляризация reload.py (токен-экономия)

Status: accepted
Дата: 2026-12-03

## Контекст
- `src/adapter/reload.py` — 325 строк: reverse-поиск source/doc_id, транзакция
  reload (diff -> PATCH метаданных -> PUT контента с откатом), резервные копии и
  ручное восстановление.
- `reload.py` импортировал приватные (underscore) хелперы из `pipeline.py`
  (`_METADATA_KEYS`, `_build_select_mapping`, `_load_state`, `_save_state`,
  `_normalize_payload`) — приватный кросс-модульный импорт.
- Правило ≤400 строк на файл (кампания токен-экономии).

## Решение
- `reload.py` → фасад + модули:
  - `resolution.py` — классы ошибок (`ReloadError*`) и reverse-поиск
    (`resolve_source_doc*`, `_local_content`).
  - `transaction.py` — `ReloadReport`, `_merge_metadata`, `_create_missing`,
    `reload_document`, per-document lock.
  - `recovery.py` — `_backup_source`, `_write_manual_recovery`.
- Приватные хелперы `pipeline.py` переименованы в публичные
  (`METADATA_KEYS`, `build_select_mapping`, `load_state`, `save_state`,
  `normalize_payload`); `reload`-модули импортируют только публичные имена.
- `reload.py` реэкспортирует публичный API — `from src.adapter.reload import …`
  (api.py, tests) работает без изменений.
- Тела функций перенесены дословно.

## Последствия
- Файлы ≤400 строк (transaction 215, resolution 86, facade 47, recovery 28).
- Приватных импортов `pipeline.py↔reload.py` больше нет.
- Guard-тест `tests/test_reload_split.py`: ≤400, реэкспорт, отсутствие приватных
  импортов.
- Существующие тесты (36) проходят без изменений.

## Альтернативы
- Оставить монолит: нарушает ≤400.
- Вынести хелперы в отдельный `common.py`: больше файлов и переносов без выигрыша.
- Ленивые импорты внутри функций: не устраняют приватность имён.