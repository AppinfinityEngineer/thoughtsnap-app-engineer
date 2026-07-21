"""Deterministic JSON-compatible YAML and JSON helpers."""

import json
from pathlib import Path
from typing import Any


def dumps(data: Any) -> str:
    """Return deterministic JSON, which is also valid YAML 1.2."""
    return json.dumps(data, indent=2, ensure_ascii=False, sort_keys=True) + "\n"


def loads(text: str, source: str = "document") -> Any:
    try:
        return json.loads(text)
    except json.JSONDecodeError as exc:
        raise ValueError(f"{source}: malformed JSON-compatible YAML at line {exc.lineno}, column {exc.colno}: {exc.msg}") from exc


def read(path: Path) -> Any:
    return loads(path.read_text(encoding="utf-8"), str(path))


def write(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(dumps(data), encoding="utf-8", newline="\n")
