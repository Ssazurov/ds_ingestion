"""Guard (ADR-0002): в src/ нет DEBUG-печати и special-case prosto-zhit-i-lyubit.

Проверяет, что отладочные `print(... DEBUG ...)` и упоминания
`prosto-zhit-i-lyubit` удалены из исходников (шум в stdout прод-сервиса,
мёртвый special-case).
"""
from __future__ import annotations

import pathlib

import src

SRC = pathlib.Path(src.__file__).parent


def _iter_py():
    for p in SRC.rglob("*.py"):
        yield p


def test_no_debug_prints():
    for p in _iter_py():
        text = p.read_text(encoding="utf-8")
        for i, line in enumerate(text.splitlines(), 1):
            if "print(" in line and "DEBUG" in line:
                raise AssertionError(f"{p}:{i}: DEBUG-print остался: {line.strip()}")


def test_no_prosto_zhit_special_case():
    for p in _iter_py():
        text = p.read_text(encoding="utf-8")
        assert "prosto-zhit-i-lyubit" not in text, f"{p}: special-case prosto-zhit-i-lyubit остался"