"""Guard: reload.py разбит на resolution/transaction/recovery (ADR-0001).

Проверяет: (1) модули ≤400 строк, (2) фасад `src.adapter.reload` реэкспортирует
публичный API, (3) подмодули не импортируют приватные (underscore) имена из
pipeline.py — приватные импорты устранены.
"""
from __future__ import annotations

import pathlib
import re

import src.adapter.reload as reload

MODULES = ["resolution", "transaction", "recovery"]
PUBLIC = [
    "ReloadError", "ReloadValidationError", "ReloadConflictError",
    "ReloadUpstreamError", "ReloadReport", "resolve_source_doc",
    "resolve_source_doc_from_metadata", "resolve_source_doc_from_sidecar",
    "reload_document", "_local_content",
]


def test_modules_under_400_lines():
    base = pathlib.Path(reload.__file__).parent
    for m in MODULES:
        p = base / f"{m}.py"
        assert p.exists(), f"нет модуля {m}.py"
        n = len(p.read_text(encoding="utf-8").splitlines())
        assert n <= 400, f"{m}.py: {n} строк (>400)"


def test_facade_reexports_public_api():
    for name in PUBLIC:
        assert hasattr(reload, name), f"reload не реэкспортирует {name}"


def test_no_private_pipeline_imports():
    base = pathlib.Path(reload.__file__).parent
    for m in MODULES:
        src = (base / f"{m}.py").read_text(encoding="utf-8")
        for match in re.finditer(r"from \.pipeline import ([^\n]+)", src):
            for nm in match.group(1).replace("(", "").replace(")", "").split(","):
                nm = nm.strip()
                if nm:
                    assert not nm.startswith("_"), f"{m}.py импортирует приватное {nm} из pipeline"