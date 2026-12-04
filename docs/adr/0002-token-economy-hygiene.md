# ADR-0002: Гигиена ds_ingestion (README, DEBUG-принты, special-case)

Status: accepted
Дата: 2026-12-04

## Контекст
- Кампания токен-экономии по ds_search/ds_app/ds_words/ds_site/_ds_app_site/deploy
  завершена; в ds_ingestion осталась гигиена:
  - нет `README.md` (структура `src/adapter`, `src/gar_client`, потоки
    ingest/reload);
  - отладочные `print(...)` в `src/adapter/cli.py` (settings) и
    `src/adapter/pipeline.py` (direction/select_mapping, processing, ingest
    payload) — шум в stdout прод-сервиса;
  - special-case `if doc_id == "prosto-zhit-i-lyubit"` в `pipeline.py` —
    печать payload одного документа, не часть контракта.
- Правило ≤400 строк на файл и «тела не переписывать» из кампании.

## Решение
- Добавить `README.md`: дерево `src/adapter` и `src/gar_client`, потоки
  ingest и reload, конфигурация (env), запуск/тесты.
- Удалить DEBUG-`print`:
  - `cli.py` — печать `settings`;
  - `pipeline.py` — `direction`/`select_mapping`, `processing`, `ingest payload`.
- Удалить special-case `prosto-zhit-i-lyubit` (и его DEBUG-печать).
- Guard-тест `tests/test_no_debug_prints.py`: в `src/` нет `DEBUG`-печати и
  упоминаний `prosto-zhit-i-lyubit`.
- Тела функций не переписываются — только удаляются отладочные строки.

## Последствия
- stdout сервиса чист от отладочного шума; поведение ingest/reload не меняется
  (dry-run ветка сохранена).
- Появился README и guard-тест; существующие тесты проходят.
- Функциональность не меняется — пересборка `ds-ingestion` не требуется
  (изменения только в документации/логах/мёртвом коде).

## Альтернативы
- Оставить DEBUG под `logger.debug`: другой уровень/формат, задача — убрать.
- Оставить special-case: мёртвый код, нарушает единый путь обработки.